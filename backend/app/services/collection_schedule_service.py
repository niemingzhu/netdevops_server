from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from croniter import croniter
from sqlalchemy.orm import Session

from app.core.exception_handlers import AppException, ConflictException, NotFoundException
from app.models.collection_job import DeviceCollectionJob
from app.models.collection_schedule import DeviceCollectionSchedule
from app.models.rbac import User
from app.repositories.collection_job_repo import CollectionJobRepository
from app.schemas.device_collection import ScheduleCreateRequest, ScheduleUpdateRequest
from app.services.audit_service import AuditService
from app.services.collection_job_service import CollectionJobService

logger = logging.getLogger("netops.services.collection_schedule")


def compute_next_run_at(
    *,
    schedule_type: str,
    interval_seconds: int | None,
    cron_expression: str | None,
    tz_name: str = "Asia/Shanghai",
    base_time: datetime | None = None,
) -> datetime:
    """根据周期或 Cron 表达式与时区计算下一次 UTC 执行时间"""
    now_utc = base_time or datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)

    if schedule_type == "interval":
        seconds = max(60, int(interval_seconds or 300))
        return now_utc + timedelta(seconds=seconds)

    if not cron_expression or not croniter.is_valid(cron_expression):
        raise AppException(f"无效的 Cron 表达式: {cron_expression}", code=40065)

    tz = ZoneInfo(tz_name or "Asia/Shanghai")
    local_base = now_utc.astimezone(tz)
    itr = croniter(cron_expression, local_base)
    next_local: datetime = itr.get_next(datetime)
    if next_local.tzinfo is None:
        next_local = next_local.replace(tzinfo=tz)
    return next_local.astimezone(timezone.utc)


class CollectionScheduleService:
    """数据库持久化定时巡检策略管理与到期扫描派发服务"""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = CollectionJobRepository(db)
        self.job_service = CollectionJobService(db)
        self.audit = AuditService(db)

    def list_schedules(
        self,
        *,
        enabled: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[DeviceCollectionSchedule], int]:
        return self.repo.list_schedules(enabled=enabled, page=page, page_size=page_size)

    def get_schedule(self, schedule_id: int) -> DeviceCollectionSchedule:
        schedule = self.repo.get_schedule_by_id(schedule_id)
        if not schedule:
            raise NotFoundException(f"定时巡检策略不存在 (id={schedule_id})")
        return schedule

    def create_schedule(
        self,
        payload: ScheduleCreateRequest,
        operator: User,
        client_ip: str | None = None,
    ) -> DeviceCollectionSchedule:
        name = payload.name.strip()
        if self.repo.get_schedule_by_name(name):
            raise ConflictException(f"定时巡检策略名称 '{name}' 已存在")

        next_run = (
            compute_next_run_at(
                schedule_type=payload.schedule_type,
                interval_seconds=payload.interval_seconds,
                cron_expression=payload.cron_expression,
                tz_name=payload.timezone,
            )
            if payload.enabled
            else None
        )

        schedule = DeviceCollectionSchedule(
            name=name,
            description=payload.description,
            enabled=payload.enabled,
            schedule_type=payload.schedule_type,
            cron_expression=payload.cron_expression,
            interval_seconds=payload.interval_seconds,
            timezone=payload.timezone,
            collection_method=payload.collection_method,
            device_scope=payload.device_scope.model_dump(exclude_none=True),
            max_concurrency=payload.max_concurrency,
            timeout_seconds=payload.timeout_seconds,
            retry_times=payload.retry_times,
            next_run_at=next_run,
            created_by=operator.id,
            created_by_name=operator.real_name,
        )
        self.repo.create_schedule(schedule)
        self.audit.record(
            module="定时巡检",
            action=f"新增定时采集策略: {schedule.name}",
            http_method="POST",
            request_path="/api/v1/device-collection/schedules",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=payload.model_dump(mode="json"),
        )
        self.db.commit()
        self.db.refresh(schedule)
        return schedule

    def update_schedule(
        self,
        schedule_id: int,
        payload: ScheduleUpdateRequest,
        operator: User,
        client_ip: str | None = None,
    ) -> DeviceCollectionSchedule:
        schedule = self.get_schedule(schedule_id)
        data = payload.model_dump(exclude_unset=True)

        if "name" in data and data["name"]:
            new_name = data["name"].strip()
            existing = self.repo.get_schedule_by_name(new_name)
            if existing and existing.id != schedule.id:
                raise ConflictException(f"定时巡检策略名称 '{new_name}' 已存在")
            data["name"] = new_name

        if "device_scope" in data and data["device_scope"] is not None:
            data["device_scope"] = payload.device_scope.model_dump(exclude_none=True)  # type: ignore[union-attr]

        for field, val in data.items():
            setattr(schedule, field, val)

        # 校验合并后的调度表达式完整性
        if schedule.schedule_type == "interval":
            if not schedule.interval_seconds or schedule.interval_seconds < 60:
                raise AppException("周期调度必须配置 >= 60 秒的 interval_seconds", code=40065)
        else:
            if not schedule.cron_expression or not croniter.is_valid(schedule.cron_expression):
                raise AppException(f"无效的 Cron 表达式: {schedule.cron_expression}", code=40065)

        schedule.next_run_at = (
            compute_next_run_at(
                schedule_type=schedule.schedule_type,
                interval_seconds=schedule.interval_seconds,
                cron_expression=schedule.cron_expression,
                tz_name=schedule.timezone,
            )
            if schedule.enabled
            else None
        )

        self.audit.record(
            module="定时巡检",
            action=f"修改定时采集策略: {schedule.name}",
            http_method="PUT",
            request_path=f"/api/v1/device-collection/schedules/{schedule_id}",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=payload.model_dump(mode="json", exclude_unset=True),
        )
        self.db.commit()
        self.db.refresh(schedule)
        return schedule

    def set_enabled(
        self,
        schedule_id: int,
        enabled: bool,
        operator: User,
        client_ip: str | None = None,
    ) -> DeviceCollectionSchedule:
        schedule = self.get_schedule(schedule_id)
        schedule.enabled = enabled
        schedule.next_run_at = (
            compute_next_run_at(
                schedule_type=schedule.schedule_type,
                interval_seconds=schedule.interval_seconds,
                cron_expression=schedule.cron_expression,
                tz_name=schedule.timezone,
            )
            if enabled
            else None
        )
        self.audit.record(
            module="定时巡检",
            action=f"{'启用' if enabled else '停用'}定时采集策略: {schedule.name}",
            http_method="POST",
            request_path=f"/api/v1/device-collection/schedules/{schedule_id}/{'enable' if enabled else 'disable'}",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
        )
        self.db.commit()
        self.db.refresh(schedule)
        return schedule

    def delete_schedule(
        self,
        schedule_id: int,
        operator: User,
        client_ip: str | None = None,
    ) -> None:
        schedule = self.get_schedule(schedule_id)
        name = schedule.name
        self.repo.delete_schedule(schedule)
        self.audit.record(
            module="定时巡检",
            action=f"删除定时采集策略: {name}",
            http_method="DELETE",
            request_path=f"/api/v1/device-collection/schedules/{schedule_id}",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
        )
        self.db.commit()

    def run_now(
        self,
        schedule_id: int,
        operator: User,
        client_ip: str | None = None,
    ) -> DeviceCollectionJob:
        schedule = self.get_schedule(schedule_id)
        job = self.job_service.trigger_from_schedule(schedule, operator=operator, client_ip=client_ip)
        if not job:
            raise ConflictException("该定时策略当前已有正在执行的任务，或目标范围内无活跃设备")
        schedule.last_run_at = datetime.now(timezone.utc)
        self.db.commit()
        return job

    def dispatch_due_schedules(self, now: datetime | None = None) -> list[int]:
        """由 Celery Beat 周期调用：扫描到期定时策略、推进下次执行时间并防重叠投递采集任务"""
        current = now or datetime.now(timezone.utc)
        due_list = self.repo.list_due_schedules(current)
        triggered_job_ids: list[int] = []

        for schedule in due_list:
            # 无论是否因重叠跳过，都推进 next_run_at 防止 Worker 停机恢复后雪崩补偿重复触发
            schedule.next_run_at = compute_next_run_at(
                schedule_type=schedule.schedule_type,
                interval_seconds=schedule.interval_seconds,
                cron_expression=schedule.cron_expression,
                tz_name=schedule.timezone,
                base_time=current,
            )
            schedule.last_run_at = current
            self.db.commit()

            try:
                job = self.job_service.trigger_from_schedule(schedule)
                if job:
                    triggered_job_ids.append(job.id)
            except Exception as exc:
                logger.error("定时策略 '%s' (id=%s) 触发失败: %s", schedule.name, schedule.id, exc)
                self.db.rollback()

        return triggered_job_ids
