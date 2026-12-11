from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.rbac import Permission, Role, User


class RbacRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # ---- User ----
    def get_user_by_id(self, user_id: int) -> User | None:
        return self.db.scalar(select(User).where(User.id == user_id))

    def get_user_by_username(self, username: str) -> User | None:
        return self.db.scalar(select(User).where(User.username == username))

    def list_users(
        self,
        *,
        keyword: str | None = None,
        is_active: bool | None = None,
        role_code: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[User], int]:
        stmt = select(User)
        if keyword:
            pattern = f"%{keyword.strip()}%"
            stmt = stmt.where(
                or_(
                    User.username.ilike(pattern),
                    User.real_name.ilike(pattern),
                    User.email.ilike(pattern),
                )
            )
        if is_active is not None:
            stmt = stmt.where(User.is_active.is_(is_active))
        if role_code:
            stmt = stmt.join(User.roles).where(Role.code == role_code)

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = self.db.scalar(count_stmt) or 0

        items = list(
            self.db.scalars(
                stmt.order_by(User.id.asc()).offset((page - 1) * page_size).limit(page_size)
            ).unique()
        )
        return items, total

    def create_user(self, user: User) -> User:
        self.db.add(user)
        self.db.flush()
        return user

    # ---- Role ----
    def get_role_by_id(self, role_id: int) -> Role | None:
        return self.db.scalar(select(Role).where(Role.id == role_id))

    def get_role_by_code(self, code: str) -> Role | None:
        return self.db.scalar(select(Role).where(Role.code == code))

    def get_role_by_name(self, name: str) -> Role | None:
        return self.db.scalar(select(Role).where(Role.name == name))

    def get_roles_by_ids(self, role_ids: list[int]) -> list[Role]:
        if not role_ids:
            return []
        return list(self.db.scalars(select(Role).where(Role.id.in_(role_ids))).all())

    def list_roles(
        self,
        *,
        keyword: str | None = None,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Role], int]:
        stmt = select(Role)
        if keyword:
            pattern = f"%{keyword.strip()}%"
            stmt = stmt.where(or_(Role.code.ilike(pattern), Role.name.ilike(pattern)))
        if is_active is not None:
            stmt = stmt.where(Role.is_active.is_(is_active))

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = list(
            self.db.scalars(
                stmt.order_by(Role.id.asc()).offset((page - 1) * page_size).limit(page_size)
            ).unique()
        )
        return items, total

    def create_role(self, role: Role) -> Role:
        self.db.add(role)
        self.db.flush()
        return role

    def delete_role(self, role: Role) -> None:
        self.db.delete(role)
        self.db.flush()

    # ---- Permission ----
    def list_permissions(self) -> list[Permission]:
        return list(
            self.db.scalars(select(Permission).order_by(Permission.sort_order.asc(), Permission.id.asc())).all()
        )

    def get_permissions_by_ids(self, perm_ids: list[int]) -> list[Permission]:
        if not perm_ids:
            return []
        return list(self.db.scalars(select(Permission).where(Permission.id.in_(perm_ids))).all())
