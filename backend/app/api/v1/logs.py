from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_permissions
from app.core.permissions import PermCode
from app.db.session import get_db
from app.models.rbac import User
from app.schemas.common import ApiResponse, PageResult, ok
from app.schemas.log import AssetChangeLogResponse, OperationLogResponse
from app.services.log_service import LogService

router = APIRouter(prefix="/logs", tags=["Logs"])


@router.get(
    "/operations",
    response_model=ApiResponse[PageResult[OperationLogResponse]],
    summary="分页查询系统操作审计日志",
)
def list_operation_logs(
    username: str | None = Query(default=None),
    module: str | None = Query(default=None),
    action: str | None = Query(default=None),
    is_success: bool | None = Query(default=None),
    start_time: datetime | None = Query(default=None),
    end_time: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    _: User = Depends(require_permissions(PermCode.LOG_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[PageResult[OperationLogResponse]]:
    items, total = LogService(db).list_operation_logs(
        username=username,
        module=module,
        action=action,
        is_success=is_success,
        start_time=start_time,
        end_time=end_time,
        page=page,
        page_size=page_size,
    )
    return ok(
        PageResult(
            items=[OperationLogResponse.model_validate(x) for x in items],
            total=total,
            page=page,
            page_size=page_size,
        )
    )


@router.get(
    "/asset-changes",
    response_model=ApiResponse[PageResult[AssetChangeLogResponse]],
    summary="分页查询资产变更历史记录",
)
def list_asset_change_logs(
    device_id: int | None = Query(default=None),
    hostname: str | None = Query(default=None),
    change_type: str | None = Query(default=None),
    operator_name: str | None = Query(default=None),
    start_time: datetime | None = Query(default=None),
    end_time: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    _: User = Depends(require_permissions(PermCode.LOG_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[PageResult[AssetChangeLogResponse]]:
    items, total = LogService(db).list_asset_change_logs(
        device_id=device_id,
        hostname=hostname,
        change_type=change_type,
        operator_name=operator_name,
        start_time=start_time,
        end_time=end_time,
        page=page,
        page_size=page_size,
    )
    return ok(
        PageResult(
            items=[AssetChangeLogResponse.model_validate(x) for x in items],
            total=total,
            page=page,
            page_size=page_size,
        )
    )
