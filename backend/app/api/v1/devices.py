from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permissions
from app.core.permissions import PermCode
from app.db.session import get_db
from app.models.rbac import User
from app.schemas.common import ApiResponse, PageResult, ok
from app.schemas.device import (
    BatchDeleteRequest,
    BatchDeleteResponse,
    DeviceStatisticsResponse,
    NetworkDeviceCreate,
    NetworkDeviceResponse,
    NetworkDeviceUpdate,
)
from app.services.device_service import DeviceService

router = APIRouter(prefix="/devices", tags=["Network Devices"])


@router.get(
    "/statistics",
    response_model=ApiResponse[DeviceStatisticsResponse],
    summary="获取网络设备多维统计数据",
)
def get_device_statistics(
    _: User = Depends(require_permissions(PermCode.DEVICE_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[DeviceStatisticsResponse]:
    stats = DeviceService(db).get_statistics()
    return ok(stats)


@router.post(
    "/batch-delete",
    response_model=ApiResponse[BatchDeleteResponse],
    summary="批量软删除网络设备",
)
def batch_delete_devices(
    payload: BatchDeleteRequest,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.DEVICE_DELETE)),
    db: Session = Depends(get_db),
) -> ApiResponse[BatchDeleteResponse]:
    result = DeviceService(db).batch_delete_devices(
        payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(result, message=f"批量删除完成，共删除 {result.deleted_count} 台设备")


@router.get(
    "",
    response_model=ApiResponse[PageResult[NetworkDeviceResponse]],
    summary="分页组合条件查询网络设备列表",
)
def list_devices(
    keyword: str | None = Query(default=None, description="综合模糊搜索(主机名/IP/型号/SN)"),
    hostname: str | None = Query(default=None, description="设备名称(模糊)"),
    management_ip: str | None = Query(default=None, description="管理 IP(模糊)"),
    vendor: str | None = Query(default=None, description="设备厂商(精确)"),
    model: str | None = Query(default=None, description="设备型号(模糊)"),
    device_type: str | None = Query(default=None, description="设备类型(精确)"),
    device_role: str | None = Query(default=None, description="设备角色(精确)"),
    site: str | None = Query(default=None, description="所属站点(模糊)"),
    site_id: int | None = Query(default=None, description="所属站点 ID"),
    region: str | None = Query(default=None, description="所属区域(模糊)"),
    department: str | None = Query(default=None, description="所属部门(模糊)"),
    department_id: int | None = Query(default=None, description="所属部门 ID"),
    status: str | None = Query(default=None, description="资产状态(精确)"),
    online_status: str | None = Query(default=None, description="在线状态(精确)"),
    responsible_person: str | None = Query(default=None, description="责任人(模糊)"),
    created_from: datetime | None = Query(default=None, description="创建时间起始"),
    created_to: datetime | None = Query(default=None, description="创建时间截止"),
    sort_by: str = Query(default="id", description="排序字段(白名单校验)"),
    sort_order: Literal["asc", "desc"] = Query(default="desc", description="排序方向"),
    page: int = Query(default=1, ge=1, description="页码"),
    page_size: int = Query(default=20, ge=1, le=200, description="每页条数"),
    _: User = Depends(require_permissions(PermCode.DEVICE_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[PageResult[NetworkDeviceResponse]]:
    items, total = DeviceService(db).list_devices(
        keyword=keyword,
        hostname=hostname,
        management_ip=management_ip,
        vendor=vendor,
        model=model,
        device_type=device_type,
        device_role=device_role,
        site=site,
        site_id=site_id,
        region=region,
        department=department,
        department_id=department_id,
        status=status,
        online_status=online_status,
        responsible_person=responsible_person,
        created_from=created_from,
        created_to=created_to,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    return ok(
        PageResult(
            items=[NetworkDeviceResponse.model_validate(d) for d in items],
            total=total,
            page=page,
            page_size=page_size,
        )
    )


@router.post(
    "",
    response_model=ApiResponse[NetworkDeviceResponse],
    summary="新增网络设备资产",
)
def create_device(
    payload: NetworkDeviceCreate,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.DEVICE_CREATE)),
    db: Session = Depends(get_db),
) -> ApiResponse[NetworkDeviceResponse]:
    device = DeviceService(db).create_device(
        payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(NetworkDeviceResponse.model_validate(device), message="设备新增成功")


@router.get(
    "/{device_id}",
    response_model=ApiResponse[NetworkDeviceResponse],
    summary="查询单台网络设备详情",
)
def get_device(
    device_id: int,
    _: User = Depends(require_permissions(PermCode.DEVICE_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[NetworkDeviceResponse]:
    device = DeviceService(db).get_device(device_id)
    return ok(NetworkDeviceResponse.model_validate(device))


@router.put(
    "/{device_id}",
    response_model=ApiResponse[NetworkDeviceResponse],
    summary="修改网络设备资产（支持乐观锁 version 校验）",
)
def update_device(
    device_id: int,
    payload: NetworkDeviceUpdate,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.DEVICE_UPDATE)),
    db: Session = Depends(get_db),
) -> ApiResponse[NetworkDeviceResponse]:
    device = DeviceService(db).update_device(
        device_id, payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(NetworkDeviceResponse.model_validate(device), message="设备更新成功")


@router.delete(
    "/{device_id}",
    response_model=ApiResponse[None],
    summary="软删除单台网络设备",
)
def delete_device(
    device_id: int,
    request: Request,
    reason: str | None = Query(default=None, max_length=255, description="删除/报废原因"),
    operator: User = Depends(require_permissions(PermCode.DEVICE_DELETE)),
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    DeviceService(db).delete_device(
        device_id, operator=operator, reason=reason, client_ip=get_client_ip(request)
    )
    return ok(None, message="设备已删除")
