from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exception_handlers import ForbiddenException, UnauthorizedException
from app.core.permissions import user_has_permissions
from app.core.security import JWTError, decode_token
from app.db.session import get_db
from app.models.rbac import User
from app.repositories.rbac_repo import RbacRepository

bearer_scheme = HTTPBearer(auto_error=False)


def get_client_ip(request: Request) -> str | None:
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else None


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedException("缺少有效的 Bearer 认证令牌")

    try:
        payload = decode_token(credentials.credentials)
    except JWTError as exc:
        raise UnauthorizedException("认证令牌无效或已过期") from exc

    if payload.get("type") != "access":
        raise UnauthorizedException("请使用 Access Token 访问接口")

    sub = payload.get("sub")
    if not sub or not str(sub).isdigit():
        raise UnauthorizedException("认证令牌主体无效")

    user = RbacRepository(db).get_user_by_id(int(sub))
    if not user:
        raise UnauthorizedException("用户不存在或已被移除")
    if not user.is_active:
        raise ForbiddenException("该账号已被禁用")
    return user


def require_permissions(*perm_codes: str, require_all: bool = True) -> Callable[..., User]:
    """RBAC 接口权限校验依赖工厂"""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if not user_has_permissions(current_user, perm_codes, require_all=require_all):
            raise ForbiddenException(f"缺少必要权限: {', '.join(perm_codes)}")
        return current_user

    return _checker
