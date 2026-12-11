from __future__ import annotations

import logging
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exception_handlers import AppException, ConflictException, NotFoundException
from app.models.collection_job import DeviceCollectionJob, DeviceCollectionJobItem
from app.models.collection_schedule import DeviceCollectionSchedule
from app.models.device import NetworkDevice
from app.models.rbac import User
from app.repositories.collection_job_repo import CollectionJobRepository
from app.repositories.device_collection_repo import DeviceCollectionRepository
from app.schemas.device_collection import (
    AllCollectionRequest,
    BatchCollectionRequest,
    SingleDeviceCollectionRequest,
)
from app.services.audit_service import AuditService

logger = logging.getLogger("netops.services.collection_job")


class CollectionJobService:
    """采集任务编排、投递、状态查询与取消服务"""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.job_repo = CollectionJobRepository(db)
        self.dev_repo = DeviceCollectionRepository(db)
        self.audit = AuditService(db)

    @staticmethod
    def _new_task_id() -> str:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        return f"COL-{ts}-{uuid4().hex[:6].upper()}"

    def _dispatch_job_to_celery(
        self,
        job_id: int,
        *,
        max_concurrency: int,
        timeout_seconds: int,
        retry_times: int,
    ) -> str | None:
        """
        将采集任务异步投递至 Celery Worker（消息中仅携带 job_id 与控制参数，绝不包含明文凭据）。
        若当前环境未运行 Redis Broker 且开启了 eager 模式，则直接同步执行；若 Broker 不可用，记录失败状态。
        """
        from app.tasks.device_collection_tasks import execute_collection_job_task

        try:
            async_res = execute_collection_job_task.apply_async(
                kwargs={
                    "job_id": job_id,
                    "max_concurrency": max_concurrency,
                    "timeout_seconds": timeout_seconds,
                    "retry_times": retry_times,
                }
            )
            return str(async_res.id) if async_res and async_res.id else None
        except Exception as exc:
            logger.error("投递 Celery 采集任务失败 (job_id=%s): %s", job_id, exc)
            job = self.job_repo.get_job_by_id(job_id)
            if job and job.status == "pending":
                job.status = "failed"
                job.error_message = f"任务队列投递失败，请检查 Redis/Celery 服务状态: {type(exc).__name__}"
                job.finished_at = datetime.now(timezone.utc)
                self.db.commit()
            raise AppException(
                "异步采集任务投递失败，请确认 Redis 与 Celery Worker 运行正常",
                code=50310,
                status_code=503,
            ) from exc

    def _create_and_dispatch(
        self,
        *,
        devices: list[NetworkDevice],
        task_name: str,
        task_type: str,
        collection_method: str,
        scope_summary: str,
        max_concurrency: int,
        timeout_seconds: int,
        retry_times: int,
        operator: User | None,
        schedule_id: int | None = None,
        client_ip: str | None = None,
        request_path: str = "/api/v1/device-collection",
    ) -> DeviceCollectionJob:
        if not devices:
            raise AppException("所选采集范围内没有可用的活跃网络设备", code=40060)
        if len(devices) > settings.COLLECTION_MAX_BATCH_DEVICES:
            raise AppException(
                f"单次采集设备数 ({len(devices)}) 超过系统限制 ({settings.COLLECTION_MAX_BATCH_DEVICES})",
                code=40061,
            )

        capped_concurrency = min(max_concurrency, settings.COLLECTION_MAX_CONCURRENCY)
        task_id = self._new_task_id()

        job = DeviceCollectionJob(
            task_id=task_id,
            task_name=task_name,
            task_type=task_type,
            collection_method=collection_method,
            scope_summary=scope_summary,
            status="pending",
            total_count=len(devices),
            pending_count=len(devices),
            running_count=0,
            success_count=0,
            failed_count=0,
            progress=0.0,
            schedule_id=schedule_id,
            created_by=operator.id if operator else None,
            created_by_name=operator.real_name if operator else "定时巡检调度",
            extra_params={
                "max_concurrency": capped_concurrency,
                "timeout_seconds": timeout_seconds,
                "retry_times": retry_times,
            },
        )
        self.job_repo.create_job(job)

        items = [
            DeviceCollectionJobItem(
                job_id=job.id,
                device_id=dev.id,
                hostname=dev.hostname,
                management_ip=dev.management_ip,
                collection_method=(
                    collection_method
                    if collection_method != "auto"
                    else (dev.collection_method or "auto")
                ),
                status="pending",
            )
            for dev in devices
        ]
        self.job_repo.add_job_items(items)

        if operator is not None:
            self.audit.record(
                module="设备采集",
                action=f"创建采集任务: {task_name} ({task_id}, 共 {len(devices)} 台)",
                http_method="POST",
                request_path=request_path,
                user_id=operator.id,
                username=operator.username,
                client_ip=client_ip,
                request_params={
                    "task_id": task_id,
                    "task_type": task_type,
                    "collection_method": collection_method,
                    "device_count": len(devices),
                },
            )
        self.db.commit()

        celery_id = self._dispatch_job_to_celery(
            job.id,
            max_concurrency=capped_concurrency,
            timeout_seconds=timeout_seconds,
            retry_times=retry_times,
        )
        if celery_id:
            # 重新查询（eager 模式下任务可能已同步完成，避免覆盖最新状态）
            refreshed = self.job_repo.get_job_by_id(job.id)
            if refreshed:
                refreshed.celery_task_id = celery_id
                self.db.commit()
                return refreshed

        self.db.refresh(job)
        return job

    def trigger_single(
        self,
        device_id: int,
        payload: SingleDeviceCollectionRequest,
        operator: User,
        client_ip: str | None = None,
    ) -> DeviceCollectionJob:
        device = self.dev_repo.get_active_device(device_id)
        if not device:
            raise NotFoundException(f"网络设备不存在 (id={device_id})")
        if self.job_repo.has_active_single_job_for_device(device_id):
            raise ConflictException(f"设备 '{device.hostname}' 已有正在执行或排队中的采集任务，请勿重复提交")

        return self._create_and_dispatch(
            devices=[device],
            task_name=f"单台采集: {device.hostname}",
            task_type="single",
            collection_method=payload.collection_method,
            scope_summary=f"{device.hostname} ({device.management_ip})",
            max_concurrency=1,
            timeout_seconds=payload.timeout_seconds,
            retry_times=payload.retry_times,
            operator=operator,
            client_ip=client_ip,
            request_path=f"/api/v1/device-collection/devices/{device_id}/run",
        )

    def trigger_batch(
        self,
        payload: BatchCollectionRequest,
        operator: User,
        client_ip: str | None = None,
    ) -> DeviceCollectionJob:
        unique_ids = list(dict.fromkeys(payload.device_ids))
        devices = self.dev_repo.list_target_devices(
            device_ids=unique_ids, limit=settings.COLLECTION_MAX_BATCH_DEVICES
        )
        if not devices:
            raise NotFoundException("未找到任何有效的待采集设备")

        task_name = payload.task_name or f"批量采集 ({len(devices)} 台设备)"
        return self._create_and_dispatch(
            devices=devices,
            task_name=task_name,
            task_type="batch",
            collection_method=payload.collection_method,
            scope_summary=f"指定 {len(devices)} 台设备",
            max_concurrency=payload.max_concurrency,
            timeout_seconds=payload.timeout_seconds,
            retry_times=payload.retry_times,
            operator=operator,
            client_ip=client_ip,
            request_path="/api/v1/device-collection/batch",
        )

    def trigger_all(
        self,
        payload: AllCollectionRequest,
        operator: User,
        client_ip: str | None = None,
    ) -> DeviceCollectionJob:
        devices = self.dev_repo.list_target_devices(
            vendor=payload.vendor,
            device_type=payload.device_type,
            site_id=payload.site_id,
            limit=settings.COLLECTION_MAX_BATCH_DEVICES,
        )
        scope_parts = []
        if payload.vendor:
            scope_parts.append(f"厂商={payload.vendor}")
        if payload.device_type:
            scope_parts.append(f"类型={payload.device_type}")
        if payload.site_id:
            scope_parts.append(f"站点ID={payload.site_id}")
        scope_summary = ", ".join(scope_parts) if scope_parts else "全部活跃设备"
        task_name = payload.task_name or f"全量采集 ({scope_summary})"

        return self._create_and_dispatch(
            devices=devices,
            task_name=task_name,
            task_type="all",
            collection_method=payload.collection_method,
            scope_summary=scope_summary,
            max_concurrency=payload.max_concurrency,
            timeout_seconds=payload.timeout_seconds,
            retry_times=payload.retry_times,
            operator=operator,
            client_ip=client_ip,
            request_path="/api/v1/device-collection/all/run",
        )

    def trigger_from_schedule(
        self,
        schedule: DeviceCollectionSchedule,
        *,
        operator: User | None = None,
        client_ip: str | None = None,
    ) -> DeviceCollectionJob | None:
        # 执行重叠控制：若该计划尚有未完成的任务，跳过本次触发
        if self.job_repo.has_active_job_for_schedule(schedule.id):
            logger.warning("定时策略 '%s' (id=%s) 上一轮任务尚未完成，已跳过重叠触发", schedule.name, schedule.id)
            return None

        scope = schedule.device_scope or {}
        scope_type = scope.get("scope_type", "all")
        devices = self.dev_repo.list_target_devices(
            device_ids=scope.get("device_ids") if scope_type == "device_ids" else None,
            vendor=scope.get("vendor") if scope_type == "vendor" else None,
            device_type=scope.get("device_type") if scope_type == "device_type" else None,
            site_id=scope.get("site_id") if scope_type == "site" else None,
            limit=settings.COLLECTION_MAX_BATCH_DEVICES,
        )
        if not devices:
            logger.info("定时策略 '%s' (id=%s) 范围内无活跃设备，跳过本轮", schedule.name, schedule.id)
            return None

        job = self._create_and_dispatch(
            devices=devices,
            task_name=f"定时巡检: {schedule.name}",
            task_type="scheduled",
            collection_method=schedule.collection_method,
            scope_summary=f"策略[{schedule.name}] / {scope_type} ({len(devices)} 台)",
            max_concurrency=schedule.max_concurrency,
            timeout_seconds=schedule.timeout_seconds,
            retry_times=schedule.retry_times,
            operator=operator,
            schedule_id=schedule.id,
            client_ip=client_ip,
            request_path=f"/api/v1/device-collection/schedules/{schedule.id}/run",
        )
        schedule.last_job_id = job.id
        self.db.commit()
        return job

    def list_jobs(
        self,
        *,
        status: str | None = None,
        task_type: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[DeviceCollectionJob], int]:
        return self.job_repo.list_jobs(
            status=status, task_type=task_type, page=page, page_size=page_size
        )

    def get_job(self, job_id: int) -> DeviceCollectionJob:
        job = self.job_repo.get_job_by_id(job_id)
        if not job:
            raise NotFoundException(f"采集任务不存在 (id={job_id})")
        return job

    def list_job_items(
        self,
        job_id: int,
        *,
        status: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[DeviceCollectionJobItem], int]:
        self.get_job(job_id)
        return self.job_repo.list_job_items(job_id, status=status, page=page, page_size=page_size)

    def cancel_job(
        self,
        job_id: int,
        operator: User,
        client_ip: str | None = None,
    ) -> DeviceCollectionJob:
        job = self.get_job(job_id)
        if job.status not in ("pending", "running"):
            raise AppException(f"任务当前状态为 '{job.status}'，无法取消", code=40062)

        updated = self.job_repo.mark_job_cancelled(job_id)
        if job.celery_task_id:
            try:
                from app.tasks.celery_app import celery_app

                celery_app.control.revoke(job.celery_task_id, terminate=False)
            except Exception as exc:
                logger.warning("尝试撤销 Celery 任务 %s 失败: %s", job.celery_task_id, exc)

        self.audit.record(
            module="设备采集",
            action=f"取消采集任务: {job.task_id}",
            http_method="POST",
            request_path=f"/api/v1/device-collection/jobs/{job_id}/cancel",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params={"job_id": job_id, "task_id": job.task_id},
        )
        self.db.commit()
        assert updated is not None
        return updated
