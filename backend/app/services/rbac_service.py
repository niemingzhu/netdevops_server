from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.exception_handlers import AppException, ConflictException, NotFoundException
from app.core.security import hash_password
from app.models.rbac import Permission, Role, User
from app.repositories.rbac_repo import RbacRepository
from app.repositories.refresh_token_repo import RefreshTokenRepository
from app.schemas.rbac import (
    AdminResetPasswordRequest,
    RoleAssignPermissionsRequest,
    RoleCreate,
    RoleUpdate,
    UserCreate,
    UserStatusUpdate,
    UserUpdate,
)
from app.services.audit_service import AuditService


class RbacService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = RbacRepository(db)
        self.token_repo = RefreshTokenRepository(db)
        self.audit = AuditService(db)

    # ---------------- Users ----------------
    def list_users(
        self,
        *,
        keyword: str | None = None,
        is_active: bool | None = None,
        role_code: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[User], int]:
        return self.repo.list_users(
            keyword=keyword,
            is_active=is_active,
            role_code=role_code,
            page=page,
            page_size=page_size,
        )

    def get_user(self, user_id: int) -> User:
        user = self.repo.get_user_by_id(user_id)
        if not user:
            raise NotFoundException(f"用户不存在 (id={user_id})")
        return user

    def create_user(
        self,
        payload: UserCreate,
        operator: User,
        client_ip: str | None = None,
    ) -> User:
        if self.repo.get_user_by_username(payload.username):
            raise ConflictException(f"用户名 '{payload.username}' 已存在")

        roles = self.repo.get_roles_by_ids(payload.role_ids)
        if len(roles) != len(set(payload.role_ids)):
            raise AppException("存在无效的角色 ID", code=40010)

        user = User(
            username=payload.username.strip(),
            password_hash=hash_password(payload.password),
            real_name=payload.real_name.strip(),
            email=payload.email,
            phone=payload.phone,
            department_id=payload.department_id,
            is_active=payload.is_active,
            is_superuser=False,
        )
        user.roles = roles
        self.repo.create_user(user)

        self.audit.record(
            module="用户管理",
            action=f"新增用户: {user.username}",
            http_method="POST",
            request_path="/api/v1/users",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=payload.model_dump(),
        )
        self.db.commit()
        self.db.refresh(user)
        return user

    def update_user(
        self,
        user_id: int,
        payload: UserUpdate,
        operator: User,
        client_ip: str | None = None,
    ) -> User:
        user = self.get_user(user_id)
        if user.is_superuser and payload.is_active is False:
            raise AppException("不允许禁用超级管理员账号", code=40011)

        update_data = payload.model_dump(exclude_unset=True)
        role_ids = update_data.pop("role_ids", None)
        for field, value in update_data.items():
            setattr(user, field, value)

        if role_ids is not None:
            roles = self.repo.get_roles_by_ids(role_ids)
            if len(roles) != len(set(role_ids)):
                raise AppException("存在无效的角色 ID", code=40010)
            user.roles = roles

        self.audit.record(
            module="用户管理",
            action=f"更新用户: {user.username}",
            http_method="PUT",
            request_path=f"/api/v1/users/{user_id}",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=payload.model_dump(exclude_unset=True),
        )
        self.db.commit()
        self.db.refresh(user)
        return user

    def set_user_status(
        self,
        user_id: int,
        payload: UserStatusUpdate,
        operator: User,
        client_ip: str | None = None,
    ) -> User:
        user = self.get_user(user_id)
        if user.id == operator.id and not payload.is_active:
            raise AppException("不允许禁用当前登录账号", code=40012)
        if user.is_superuser and not payload.is_active:
            raise AppException("不允许禁用超级管理员账号", code=40011)

        user.is_active = payload.is_active
        if not payload.is_active:
            self.token_repo.revoke_all_for_user(user.id)
        action_text = "启用用户" if payload.is_active else "禁用用户"
        self.audit.record(
            module="用户管理",
            action=f"{action_text}: {user.username}",
            http_method="PATCH",
            request_path=f"/api/v1/users/{user_id}/status",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params={"user_id": user_id, "is_active": payload.is_active},
        )
        self.db.commit()
        self.db.refresh(user)
        return user

    def reset_user_password(
        self,
        user_id: int,
        payload: AdminResetPasswordRequest,
        operator: User,
        client_ip: str | None = None,
    ) -> None:
        user = self.get_user(user_id)
        user.password_hash = hash_password(payload.new_password)
        self.token_repo.revoke_all_for_user(user.id)
        self.audit.record(
            module="用户管理",
            action=f"重置用户密码: {user.username}",
            http_method="PUT",
            request_path=f"/api/v1/users/{user_id}/reset-password",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params={"user_id": user_id, "new_password": payload.new_password},
        )
        self.db.commit()

    # ---------------- Roles & Permissions ----------------
    def list_roles(
        self,
        *,
        keyword: str | None = None,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Role], int]:
        return self.repo.list_roles(
            keyword=keyword,
            is_active=is_active,
            page=page,
            page_size=page_size,
        )

    def get_role(self, role_id: int) -> Role:
        role = self.repo.get_role_by_id(role_id)
        if not role:
            raise NotFoundException(f"角色不存在 (id={role_id})")
        return role

    def create_role(
        self,
        payload: RoleCreate,
        operator: User,
        client_ip: str | None = None,
    ) -> Role:
        if self.repo.get_role_by_code(payload.code):
            raise ConflictException(f"角色编码 '{payload.code}' 已存在")
        if self.repo.get_role_by_name(payload.name):
            raise ConflictException(f"角色名称 '{payload.name}' 已存在")

        perms = self.repo.get_permissions_by_ids(payload.permission_ids)
        if len(perms) != len(set(payload.permission_ids)):
            raise AppException("存在无效的权限 ID", code=40020)

        role = Role(
            code=payload.code.strip(),
            name=payload.name.strip(),
            description=payload.description,
            is_active=payload.is_active,
            is_builtin=False,
        )
        role.permissions = perms
        self.repo.create_role(role)

        self.audit.record(
            module="角色管理",
            action=f"新增角色: {role.code}",
            http_method="POST",
            request_path="/api/v1/roles",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=payload.model_dump(),
        )
        self.db.commit()
        self.db.refresh(role)
        return role

    def update_role(
        self,
        role_id: int,
        payload: RoleUpdate,
        operator: User,
        client_ip: str | None = None,
    ) -> Role:
        role = self.get_role(role_id)
        if role.is_builtin and payload.is_active is False:
            raise AppException("不允许禁用系统内置角色", code=40021)

        update_data = payload.model_dump(exclude_unset=True)
        perm_ids = update_data.pop("permission_ids", None)

        if "name" in update_data and update_data["name"] != role.name:
            if self.repo.get_role_by_name(update_data["name"]):
                raise ConflictException(f"角色名称 '{update_data['name']}' 已存在")

        for field, value in update_data.items():
            setattr(role, field, value)

        if perm_ids is not None:
            perms = self.repo.get_permissions_by_ids(perm_ids)
            if len(perms) != len(set(perm_ids)):
                raise AppException("存在无效的权限 ID", code=40020)
            role.permissions = perms

        self.audit.record(
            module="角色管理",
            action=f"更新角色: {role.code}",
            http_method="PUT",
            request_path=f"/api/v1/roles/{role_id}",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=payload.model_dump(exclude_unset=True),
        )
        self.db.commit()
        self.db.refresh(role)
        return role

    def assign_role_permissions(
        self,
        role_id: int,
        payload: RoleAssignPermissionsRequest,
        operator: User,
        client_ip: str | None = None,
    ) -> Role:
        role = self.get_role(role_id)
        perms = self.repo.get_permissions_by_ids(payload.permission_ids)
        if len(perms) != len(set(payload.permission_ids)):
            raise AppException("存在无效的权限 ID", code=40020)
        role.permissions = perms

        self.audit.record(
            module="角色管理",
            action=f"分配角色权限: {role.code}",
            http_method="PUT",
            request_path=f"/api/v1/roles/{role_id}/permissions",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=payload.model_dump(),
        )
        self.db.commit()
        self.db.refresh(role)
        return role

    def delete_role(self, role_id: int, operator: User, client_ip: str | None = None) -> None:
        role = self.get_role(role_id)
        if role.is_builtin:
            raise AppException("系统内置角色不允许删除", code=40022)
        if role.users:
            raise AppException("该角色仍绑定有用户，请先解绑后再删除", code=40023)

        role_code = role.code
        self.repo.delete_role(role)
        self.audit.record(
            module="角色管理",
            action=f"删除角色: {role_code}",
            http_method="DELETE",
            request_path=f"/api/v1/roles/{role_id}",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params={"role_id": role_id, "role_code": role_code},
        )
        self.db.commit()

    def list_permissions(self) -> list[Permission]:
        return self.repo.list_permissions()
