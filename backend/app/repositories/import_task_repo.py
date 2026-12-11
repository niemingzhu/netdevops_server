from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.models.audit import ImportTask


class ImportTaskRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, task: ImportTask) -> ImportTask:
        self.db.add(task)
        self.db.flush()
        return task

    def get_by_task_no(self, task_no: str) -> ImportTask | None:
        return self.db.scalar(select(ImportTask).where(ImportTask.task_no == task_no))

    def claim_for_processing(
        self, task_no: str, import_mode: str, now: datetime | None = None
    ) -> int:
        """
        原子状态抢占：
        UPDATE import_tasks SET status='processing'
        WHERE task_no=:task_no AND status='previewed' AND (expires_at IS NULL OR expires_at > :now)
        同时防并发重复执行与过期竞态窗口执行。
        """
        current_time = now or datetime.now(timezone.utc)
        stmt = (
            update(ImportTask)
            .where(
                ImportTask.task_no == task_no,
                ImportTask.status == "previewed",
                or_(ImportTask.expires_at.is_(None), ImportTask.expires_at > current_time),
            )
            .values(
                status="processing",
                import_mode=import_mode,
                started_at=current_time,
                updated_at=current_time,
            )
            .execution_options(synchronize_session=False)
        )
        result = self.db.execute(stmt)
        return int(result.rowcount or 0)

    def mark_expired_tasks(self, now: datetime | None = None) -> int:
        """将已超过 expires_at 的预检任务标记为 expired 并清空数据库暂存内容"""
        cutoff = now or datetime.now(timezone.utc)
        stmt = (
            update(ImportTask)
            .where(
                ImportTask.status == "previewed",
                ImportTask.expires_at.is_not(None),
                ImportTask.expires_at <= cutoff,
            )
            .values(status="expired", staging_data=None, finished_at=cutoff, updated_at=cutoff)
            .execution_options(synchronize_session=False)
        )
        result = self.db.execute(stmt)
        return int(result.rowcount or 0)

    def list_tasks(
        self,
        *,
        status: str | None = None,
        operator_id: int | None = None,
        operator_name: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[ImportTask], int]:
        stmt = select(ImportTask)
        if status and status.strip():
            stmt = stmt.where(ImportTask.status == status.strip())
        if operator_id is not None:
            stmt = stmt.where(ImportTask.operator_id == operator_id)
        if operator_name and operator_name.strip():
            stmt = stmt.where(ImportTask.operator_name.ilike(f"%{operator_name.strip()}%"))

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = list(
            self.db.scalars(
                stmt.order_by(ImportTask.created_at.desc(), ImportTask.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return items, total
