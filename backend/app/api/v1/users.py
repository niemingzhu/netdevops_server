from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permissions
from app.core.permissions import PermCode
from app.db.session import get_db
from app.models.rbac import User
from app.schemas.common import ApiResponse, PageResult, ok
from app.schemas.rbac import (
    AdminResetPasswordRequest,
    UserCreate,
    UserResponse,
    UserStatusUpdate,
    UserUpdate,
)
from app.services.rbac_service import RbacService

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("", response_model=ApiResponse[PageResult[UserResponse]], summary="分页查询用户列表")
def list_users(
    keyword: str | None = Query(default=None, description="用户名/姓名/邮箱模糊搜索"),
    is_active: bool | None = Query(default=None, description="账号启用状态"),
    role_code: str | None = Query(default=None, description="按角色编码过滤"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    _: User = Depends(require_permissions(PermCode.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[PageResult[UserResponse]]:
    items, total = RbacService(db).list_users(
        keyword=keyword,
        is_active=is_active,
        role_code=role_code,
        page=page,
        page_size=page_size,
    )
    return ok(
        PageResult(
            items=[UserResponse.model_validate(u) for u in items],
            total=total,
            page=page,
            page_size=page_size,
        )
    )


@router.get("/{user_id}", response_model=ApiResponse[UserResponse], summary="获取用户详情")
def get_user(
    user_id: int,
    _: User = Depends(require_permissions(PermCode.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[UserResponse]:
    user = RbacService(db).get_user(user_id)
    return ok(UserResponse.model_validate(user))


@router.post("", response_model=ApiResponse[UserResponse], summary="新增用户")
def create_user(
    payload: UserCreate,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[UserResponse]:
    user = RbacService(db).create_user(payload, operator=operator, client_ip=get_client_ip(request))
    return ok(UserResponse.model_validate(user), message="用户创建成功")


@router.put("/{user_id}", response_model=ApiResponse[UserResponse], summary="更新用户信息及角色")
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[UserResponse]:
    user = RbacService(db).update_user(
        user_id, payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(UserResponse.model_validate(user), message="用户更新成功")


@router.patch("/{user_id}/status", response_model=ApiResponse[UserResponse], summary="启用或禁用用户")
def update_user_status(
    user_id: int,
    payload: UserStatusUpdate,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[UserResponse]:
    user = RbacService(db).set_user_status(
        user_id, payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(UserResponse.model_validate(user), message="用户状态更新成功")


@router.put("/{user_id}/reset-password", response_model=ApiResponse[None], summary="管理员重置用户密码")
def reset_user_password(
    user_id: int,
    payload: AdminResetPasswordRequest,
    request: Request,
    operator: User = Depends(require_permissions(PermCode.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    RbacService(db).reset_user_password(
        user_id, payload, operator=operator, client_ip=get_client_ip(request)
    )
    return ok(None, message="密码已重置")
