from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.collection_job import DeviceCollectionJob, DeviceCollectionJobItem
from app.models.collection_schedule import DeviceCollectionSchedule


class CollectionJobRepository:
    """采集任务、设备明细与定时策略仓储"""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ---- Jobs ----
    def create_job(self, job: DeviceCollectionJob) -> DeviceCollectionJob:
        self.db.add(job)
        self.db.flush()
        return job

    def add_job_items(self, items: list[DeviceCollectionJobItem]) -> None:
        self.db.add_all(items)
        self.db.flush()

    def get_job_by_id(self, job_id: int) -> DeviceCollectionJob | None:
        return self.db.scalar(select(DeviceCollectionJob).where(DeviceCollectionJob.id == job_id))

    def get_job_by_task_id(self, task_id: str) -> DeviceCollectionJob | None:
        return self.db.scalar(
            select(DeviceCollectionJob).where(DeviceCollectionJob.task_id == task_id)
        )

    def get_job_item(self, job_id: int, device_id: int) -> DeviceCollectionJobItem | None:
        return self.db.scalar(
            select(DeviceCollectionJobItem).where(
                DeviceCollectionJobItem.job_id == job_id,
                DeviceCollectionJobItem.device_id == device_id,
            )
        )

    def has_active_job_for_schedule(self, schedule_id: int) -> bool:
        cnt = self.db.scalar(
            select(func.count(DeviceCollectionJob.id)).where(
                DeviceCollectionJob.schedule_id == schedule_id,
                DeviceCollectionJob.status.in_(["pending", "running"]),
            )
        )
        return bool(cnt and cnt > 0)

    def has_active_single_job_for_device(self, device_id: int) -> bool:
        cnt = self.db.scalar(
            select(func.count(DeviceCollectionJobItem.id))
            .join(DeviceCollectionJob, DeviceCollectionJobItem.job_id == DeviceCollectionJob.id)
            .where(
                DeviceCollectionJobItem.device_id == device_id,
                DeviceCollectionJob.status.in_(["pending", "running"]),
                DeviceCollectionJobItem.status.in_(["pending", "running"]),
            )
        )
        return bool(cnt and cnt > 0)

    def list_jobs(
        self,
        *,
        status: str | None = None,
        task_type: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[DeviceCollectionJob], int]:
        stmt = select(DeviceCollectionJob)
        if status and status.strip():
            stmt = stmt.where(DeviceCollectionJob.status == status.strip())
        if task_type and task_type.strip():
            stmt = stmt.where(DeviceCollectionJob.task_type == task_type.strip())

        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(DeviceCollectionJob.created_at.desc(), DeviceCollectionJob.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return items, total

    def list_job_items(
        self,
        job_id: int,
        *,
        status: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[DeviceCollectionJobItem], int]:
        stmt = select(DeviceCollectionJobItem).where(DeviceCollectionJobItem.job_id == job_id)
        if status and status.strip():
            stmt = stmt.where(DeviceCollectionJobItem.status == status.strip())

        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(DeviceCollectionJobItem.id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return items, total

    def recompute_job_progress(self, job_id: int) -> DeviceCollectionJob | None:
        """从 device_collection_job_items 聚合计算最新进度并刷新任务总状态"""
        job = self.get_job_by_id(job_id)
        if not job:
            return None

        rows = self.db.execute(
            select(DeviceCollectionJobItem.status, func.count(DeviceCollectionJobItem.id))
            .where(DeviceCollectionJobItem.job_id == job_id)
            .group_by(DeviceCollectionJobItem.status)
        ).all()
        counts = {str(st): int(cnt) for st, cnt in rows}

        total = sum(counts.values()) or job.total_count
        pending = counts.get("pending", 0)
        running = counts.get("running", 0)
        success = counts.get("success", 0) + counts.get("partial", 0)
        failed = counts.get("failed", 0) + counts.get("skipped", 0)
        cancelled = counts.get("cancelled", 0)
        finished = success + failed + cancelled

        job.total_count = total
        job.pending_count = pending
        job.running_count = running
        job.success_count = success
        job.failed_count = failed
        job.progress = round((finished / total) * 100.0, 2) if total > 0 else 100.0

        now = datetime.now(timezone.utc)
        if job.status == "cancelled":
            if pending == 0 and running == 0 and not job.finished_at:
                job.finished_at = now
            return job

        if pending == 0 and running == 0:
            if total == 0:
                job.status = "success"
            elif failed == 0 and cancelled == 0:
                job.status = "success"
            elif success == 0:
                job.status = "failed"
            else:
                job.status = "partial"
            job.finished_at = now
        elif running > 0 or finished > 0:
            job.status = "running"
            if not job.started_at:
                job.started_at = now

        return job

    def mark_job_cancelled(self, job_id: int) -> DeviceCollectionJob | None:
        now = datetime.now(timezone.utc)
        self.db.execute(
            update(DeviceCollectionJobItem)
            .where(
                DeviceCollectionJobItem.job_id == job_id,
                DeviceCollectionJobItem.status == "pending",
            )
            .values(status="cancelled", error_type="cancelled", error_message="任务已被用户取消")
            .execution_options(synchronize_session=False)
        )
        job = self.get_job_by_id(job_id)
        if job:
            job.status = "cancelled"
            job.finished_at = now
            self.recompute_job_progress(job_id)
        return job

    # ---- Schedules ----
    def create_schedule(self, schedule: DeviceCollectionSchedule) -> DeviceCollectionSchedule:
        self.db.add(schedule)
        self.db.flush()
        return schedule

    def get_schedule_by_id(self, schedule_id: int) -> DeviceCollectionSchedule | None:
        return self.db.scalar(
            select(DeviceCollectionSchedule).where(DeviceCollectionSchedule.id == schedule_id)
        )

    def get_schedule_by_name(self, name: str) -> DeviceCollectionSchedule | None:
        return self.db.scalar(
            select(DeviceCollectionSchedule).where(DeviceCollectionSchedule.name == name)
        )

    def list_schedules(
        self,
        *,
        enabled: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[DeviceCollectionSchedule], int]:
        stmt = select(DeviceCollectionSchedule)
        if enabled is not None:
            stmt = stmt.where(DeviceCollectionSchedule.enabled.is_(enabled))
        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(DeviceCollectionSchedule.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return items, total

    def list_due_schedules(self, now: datetime) -> list[DeviceCollectionSchedule]:
        stmt = select(DeviceCollectionSchedule).where(
            DeviceCollectionSchedule.enabled.is_(True),
            DeviceCollectionSchedule.next_run_at.is_not(None),
            DeviceCollectionSchedule.next_run_at <= now,
        )
        return list(self.db.scalars(stmt.order_by(DeviceCollectionSchedule.next_run_at.asc())).all())

    def delete_schedule(self, schedule: DeviceCollectionSchedule) -> None:
        self.db.delete(schedule)
        self.db.flush()
