from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permissions
from app.core.permissions import PermCode
from app.db.session import get_db
from app.models.rbac import User
from app.schemas.common import ApiResponse, PageResult, ok
from app.schemas.rbac import (
    PermissionResponse,
    RoleAssignPermissionsRequest,
    RoleCreate,
    RoleResponse,
    RoleUpdate,
)
from app.services.rbac_service import RbacService

router = APIRouter(prefix="/roles", tags=["Roles & Permissions"])


@router.get("/permissions", response_model=ApiResponse[list[PermissionResponse]], summary="获取全量权限列表")
def list_permissions(
    _: User = Depends(require_permissions(PermCode.ROLE_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[list[PermissionResponse]]:
    perms = RbacService(db).list_permissions()
    return ok([PermissionResponse.model_validate(p) for p in perms])


@router.get("", response_model=ApiResponse[PageResult[RoleResponse]], summary="分页查询角色列表")
def list_roles(
    keyword: str | None = Query(default=None, description="角色编码或名称模糊搜索"),
    is_active: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    _: User = Depends(require_permissions(PermCode.ROLE_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[PageResult[RoleResponse]]:
    items, total = RbacService(db).list_roles(
        keyword=keyword,
        is_active=is_active,
        page=page,
        page_size=page_size,
    )
    return ok(
        PageResult(
            items=[RoleResponse.model_validate(r) for r in items],
            total=total,
            page=page,
            page_size=page_size,
        )
    )


@router.get("/{role_id}", response_model=ApiResponse[RoleResponse], summary="获取角色详情")
def get_role(
    role_id: int,
    _: User = Depends(require_permissions(PermCode.ROLE_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[RoleResponse]:
    role = RbacService(db).get_role(role_id)
    return ok(RoleResponse.model_validate(role))


@router.post("", response_model=ApiResponse[RoleResponse], summary="新增角色")
def create_role(
    payload: RoleCreate,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.ROLE_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[RoleResponse]:
    role = RbacService(db).create_role(payload, operator=operator, client_ip=get_client_ip(request))
    return ok(RoleResponse.model_validate(role), message="角色创建成功")


@router.put("/{role_id}", response_model=ApiResponse[RoleResponse], summary="更新角色信息")
def update_role(
    role_id: int,
    payload: RoleUpdate,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.ROLE_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[RoleResponse]:
    role = RbacService(db).update_role(
        role_id, payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(RoleResponse.model_validate(role), message="角色更新成功")


@router.put("/{role_id}/permissions", response_model=ApiResponse[RoleResponse], summary="为角色分配权限")
def assign_role_permissions(
    role_id: int,
    payload: RoleAssignPermissionsRequest,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.ROLE_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[RoleResponse]:
    role = RbacService(db).assign_role_permissions(
        role_id, payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(RoleResponse.model_validate(role), message="角色权限分配成功")


@router.delete("/{role_id}", response_model=ApiResponse[None], summary="删除角色")
def delete_role(
    role_id: int,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.ROLE_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    RbacService(db).delete_role(role_id, operator=operator, client_ip=get_client_ip(request))
    return ok(None, message="角色已删除")
