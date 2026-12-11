from __future__ import annotations

import ipaddress
from collections.abc import Callable

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exception_handlers import ForbiddenException, UnauthorizedException
from app.core.permissions import user_has_permissions
from app.core.security import JWTError, decode_token
from app.db.session import get_db
from app.models.rbac import User
from app.repositories.rbac_repo import RbacRepository

bearer_scheme = HTTPBearer(auto_error=False)


def _is_trusted_proxy(peer: str | None, trusted_entries: list[str]) -> bool:
    """判断直连来源是否命中可信代理白名单（支持精确主机名或 IP/CIDR 网段）"""
    if not peer:
        return False
    peer_clean = peer.strip()
    if not peer_clean:
        return False

    try:
        peer_ip = ipaddress.ip_address(peer_clean)
    except ValueError:
        # 兼容测试客户端或内网精确主机名匹配（如 testclient）
        return any(entry.strip() == peer_clean for entry in trusted_entries)

    for entry in trusted_entries:
        raw = entry.strip()
        if not raw:
            continue
        try:
            net = ipaddress.ip_network(raw, strict=False)
            if peer_ip in net:
                return True
        except ValueError:
            if raw == peer_clean:
                return True
    return False


def _parse_valid_ip(raw: str) -> str | None:
    cleaned = raw.strip()
    if not cleaned:
        return None
    try:
        return str(ipaddress.ip_address(cleaned))
    except ValueError:
        return None


def get_client_ip(request: Request) -> str | None:
    """
    安全解析客户端真实 IP：
    - 仅当直连对端属于 settings.TRUSTED_PROXIES 时，才解析 X-Forwarded-For / X-Real-IP。
    - 解析 X-Forwarded-For 时按代理链从右向左遍历，跳过可信代理跳点，取最右侧首个非可信代理合法 IP。
    - 非可信直连请求一律忽略客户端伪造的转发头，直接返回 request.client.host。
    """
    peer_ip = request.client.host if request.client else None
    trusted = settings.TRUSTED_PROXIES

    if not _is_trusted_proxy(peer_ip, trusted):
        return peer_ip

    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        parts = [p.strip() for p in forwarded_for.split(",") if p.strip()]
        # 从右向左跳过已知可信代理跳点，找到最贴近代理边界的真实客户端 IP
        for raw_ip in reversed(parts):
            valid_ip = _parse_valid_ip(raw_ip)
            if not valid_ip:
                continue
            if not _is_trusted_proxy(valid_ip, trusted):
                return valid_ip
        # 若整条链路均为可信内网地址，则返回最左侧合法 IP
        for raw_ip in parts:
            valid_ip = _parse_valid_ip(raw_ip)
            if valid_ip:
                return valid_ip

    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        valid_real = _parse_valid_ip(real_ip)
        if valid_real:
            return valid_real

    return peer_ip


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
