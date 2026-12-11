from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permissions
from app.core.permissions import PermCode
from app.db.session import get_db
from app.models.rbac import User
from app.schemas.common import ApiResponse, PageResult, ok
from app.schemas.credential import (
    DeviceCredentialCreate,
    DeviceCredentialResponse,
    DeviceCredentialUpdate,
)
from app.services.system_service import SystemService

router = APIRouter(prefix="/credentials", tags=["Device Credentials"])


@router.get(
    "",
    response_model=ApiResponse[PageResult[DeviceCredentialResponse]],
    summary="分页查询加密凭据模板（脱敏展示）",
)
def list_credentials(
    keyword: str | None = Query(default=None),
    auth_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    _: User = Depends(require_permissions(PermCode.CREDENTIAL_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[PageResult[DeviceCredentialResponse]]:
    items, total = SystemService(db).list_credentials(
        keyword=keyword,
        auth_type=auth_type,
        page=page,
        page_size=page_size,
    )
    return ok(
        PageResult(
            items=[DeviceCredentialResponse.from_orm_masked(c) for c in items],
            total=total,
            page=page,
            page_size=page_size,
        )
    )


@router.get(
    "/{cred_id}",
    response_model=ApiResponse[DeviceCredentialResponse],
    summary="获取加密凭据详情（脱敏展示）",
)
def get_credential(
    cred_id: int,
    _: User = Depends(require_permissions(PermCode.CREDENTIAL_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[DeviceCredentialResponse]:
    cred = SystemService(db).get_credential(cred_id)
    return ok(DeviceCredentialResponse.from_orm_masked(cred))


@router.post(
    "",
    response_model=ApiResponse[DeviceCredentialResponse],
    summary="新增设备加密凭据模板",
)
def create_credential(
    payload: DeviceCredentialCreate,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.CREDENTIAL_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[DeviceCredentialResponse]:
    cred = SystemService(db).create_credential(
        payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(DeviceCredentialResponse.from_orm_masked(cred), message="加密凭据创建成功")


@router.put(
    "/{cred_id}",
    response_model=ApiResponse[DeviceCredentialResponse],
    summary="更新设备加密凭据模板",
)
def update_credential(
    cred_id: int,
    payload: DeviceCredentialUpdate,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.CREDENTIAL_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[DeviceCredentialResponse]:
    cred = SystemService(db).update_credential(
        cred_id, payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(DeviceCredentialResponse.from_orm_masked(cred), message="加密凭据更新成功")


@router.delete("/{cred_id}", response_model=ApiResponse[None], summary="软删除设备加密凭据模板")
def delete_credential(
    cred_id: int,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.CREDENTIAL_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    SystemService(db).delete_credential(
        cred_id, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(None, message="加密凭据已删除")
