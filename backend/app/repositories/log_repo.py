from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit import AssetChangeLog, OperationLog


class LogRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create_operation_log(self, log: OperationLog) -> OperationLog:
        self.db.add(log)
        self.db.flush()
        return log

    def list_operation_logs(
        self,
        *,
        username: str | None = None,
        module: str | None = None,
        action: str | None = None,
        is_success: bool | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[OperationLog], int]:
        stmt = select(OperationLog)
        if username:
            stmt = stmt.where(OperationLog.username.ilike(f"%{username.strip()}%"))
        if module:
            stmt = stmt.where(OperationLog.module == module.strip())
        if action:
            stmt = stmt.where(OperationLog.action.ilike(f"%{action.strip()}%"))
        if is_success is not None:
            stmt = stmt.where(OperationLog.is_success.is_(is_success))
        if start_time:
            stmt = stmt.where(OperationLog.created_at >= start_time)
        if end_time:
            stmt = stmt.where(OperationLog.created_at <= end_time)

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = list(
            self.db.scalars(
                stmt.order_by(OperationLog.created_at.desc(), OperationLog.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return items, total

    def list_asset_change_logs(
        self,
        *,
        device_id: int | None = None,
        hostname: str | None = None,
        change_type: str | None = None,
        operator_name: str | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AssetChangeLog], int]:
        stmt = select(AssetChangeLog)
        if device_id is not None:
            stmt = stmt.where(AssetChangeLog.device_id == device_id)
        if hostname:
            stmt = stmt.where(AssetChangeLog.device_hostname.ilike(f"%{hostname.strip()}%"))
        if change_type:
            stmt = stmt.where(AssetChangeLog.change_type == change_type.strip())
        if operator_name:
            stmt = stmt.where(AssetChangeLog.operator_name.ilike(f"%{operator_name.strip()}%"))
        if start_time:
            stmt = stmt.where(AssetChangeLog.created_at >= start_time)
        if end_time:
            stmt = stmt.where(AssetChangeLog.created_at <= end_time)

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = list(
            self.db.scalars(
                stmt.order_by(AssetChangeLog.created_at.desc(), AssetChangeLog.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return items, total
