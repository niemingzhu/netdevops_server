from __future__ import annotations

from app.models.rbac import User


class PermCode:
    """系统权限编码常量"""

    DASHBOARD_VIEW = "dashboard:view"
    DEVICE_READ = "device:read"
    DEVICE_CREATE = "device:create"
    DEVICE_UPDATE = "device:update"
    DEVICE_DELETE = "device:delete"
    DEVICE_IMPORT = "device:import"
    IMPORT_MANAGE_ALL = "import:manage_all"
    DEVICE_EXPORT = "device:export"
    DEVICE_COLLECTION_READ = "device_collection:read"
    DEVICE_COLLECTION_RUN = "device_collection:run"
    DEVICE_COLLECTION_MANAGE = "device_collection:manage"
    DEVICE_COLLECTION_CANCEL = "device_collection:cancel"
    USER_MANAGE = "user:manage"
    ROLE_MANAGE = "role:manage"
    LOG_READ = "log:read"
    DICT_MANAGE = "dict:manage"
    ORG_MANAGE = "org:manage"
    CREDENTIAL_MANAGE = "credential:manage"


def collect_user_permissions(user: User) -> set[str]:
    """收集用户所有启用角色下的权限编码集合"""
    perms: set[str] = set()
    for role in user.roles:
        if not role.is_active:
            continue
        for perm in role.permissions:
            perms.add(perm.code)
    return perms


def user_has_permissions(user: User, required_codes: tuple[str, ...], require_all: bool = True) -> bool:
    """判断用户是否拥有指定权限集合（超级管理员默认放行）"""
    if user.is_superuser:
        return True
    if not required_codes:
        return True
    owned = collect_user_permissions(user)
    if require_all:
        return all(code in owned for code in required_codes)
    return any(code in owned for code in required_codes)
