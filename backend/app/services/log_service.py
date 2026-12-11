from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models.audit import AssetChangeLog, OperationLog
from app.repositories.log_repo import LogRepository


class LogService:
    def __init__(self, db: Session) -> None:
        self.repo = LogRepository(db)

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
        return self.repo.list_operation_logs(
            username=username,
            module=module,
            action=action,
            is_success=is_success,
            start_time=start_time,
            end_time=end_time,
            page=page,
            page_size=page_size,
        )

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
        return self.repo.list_asset_change_logs(
            device_id=device_id,
            hostname=hostname,
            change_type=change_type,
            operator_name=operator_name,
            start_time=start_time,
            end_time=end_time,
            page=page,
            page_size=page_size,
        )
