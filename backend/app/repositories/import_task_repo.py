from __future__ import annotations

from sqlalchemy import func, select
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

    def list_tasks(
        self,
        *,
        status: str | None = None,
        operator_name: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[ImportTask], int]:
        stmt = select(ImportTask)
        if status and status.strip():
            stmt = stmt.where(ImportTask.status == status.strip())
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
