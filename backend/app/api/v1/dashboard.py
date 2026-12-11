from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_permissions
from app.core.permissions import PermCode
from app.db.session import get_db
from app.models.rbac import User
from app.schemas.common import ApiResponse, ok
from app.schemas.device import DashboardChartsResponse, DashboardOverviewResponse
from app.schemas.log import AssetChangeLogResponse
from app.services.device_service import DeviceService
from app.services.log_service import LogService

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get(
    "/overview",
    response_model=ApiResponse[DashboardOverviewResponse],
    summary="获取仪表盘核心 KPI 概览",
)
def get_dashboard_overview(
    _: User = Depends(require_permissions(PermCode.DASHBOARD_VIEW)),
    db: Session = Depends(get_db),
) -> ApiResponse[DashboardOverviewResponse]:
    return ok(DeviceService(db).get_dashboard_overview())


@router.get(
    "/charts",
    response_model=ApiResponse[DashboardChartsResponse],
    summary="获取仪表盘多维统计图表数据",
)
def get_dashboard_charts(
    _: User = Depends(require_permissions(PermCode.DASHBOARD_VIEW)),
    db: Session = Depends(get_db),
) -> ApiResponse[DashboardChartsResponse]:
    return ok(DeviceService(db).get_dashboard_charts())


@router.get(
    "/recent-changes",
    response_model=ApiResponse[list[AssetChangeLogResponse]],
    summary="获取近期资产变更动态",
)
def get_recent_changes(
    limit: int = Query(default=10, ge=1, le=50),
    _: User = Depends(require_permissions(PermCode.DASHBOARD_VIEW)),
    db: Session = Depends(get_db),
) -> ApiResponse[list[AssetChangeLogResponse]]:
    items, _ = LogService(db).list_asset_change_logs(page=1, page_size=limit)
    return ok([AssetChangeLogResponse.model_validate(x) for x in items])
