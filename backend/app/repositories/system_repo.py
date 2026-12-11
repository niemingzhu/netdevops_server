from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.credential import DeviceCredential
from app.models.device import NetworkDevice
from app.models.organization import Department, Dictionary, Site


class SystemRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # ---- Dictionary ----
    def get_dict_by_id(self, dict_id: int) -> Dictionary | None:
        return self.db.scalar(select(Dictionary).where(Dictionary.id == dict_id))

    def get_dict_by_type_code(self, dict_type: str, dict_code: str) -> Dictionary | None:
        return self.db.scalar(
            select(Dictionary).where(
                Dictionary.dict_type == dict_type,
                Dictionary.dict_code == dict_code,
            )
        )

    def list_dicts(
        self,
        *,
        dict_type: str | None = None,
        keyword: str | None = None,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[Dictionary], int]:
        stmt = select(Dictionary)
        if dict_type and dict_type.strip():
            stmt = stmt.where(Dictionary.dict_type == dict_type.strip())
        if keyword and keyword.strip():
            kw = f"%{keyword.strip()}%"
            stmt = stmt.where(
                or_(
                    Dictionary.dict_code.ilike(kw),
                    Dictionary.dict_label.ilike(kw),
                )
            )
        if is_active is not None:
            stmt = stmt.where(Dictionary.is_active.is_(is_active))

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = list(
            self.db.scalars(
                stmt.order_by(Dictionary.dict_type.asc(), Dictionary.sort_order.asc(), Dictionary.id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return items, total

    def list_active_dicts_by_type(self, dict_type: str) -> list[Dictionary]:
        return list(
            self.db.scalars(
                select(Dictionary)
                .where(Dictionary.dict_type == dict_type, Dictionary.is_active.is_(True))
                .order_by(Dictionary.sort_order.asc(), Dictionary.id.asc())
            ).all()
        )

    def create_dict(self, item: Dictionary) -> Dictionary:
        self.db.add(item)
        self.db.flush()
        return item

    def delete_dict(self, item: Dictionary) -> None:
        self.db.delete(item)
        self.db.flush()

    # ---- Site ----
    def get_site_by_id(self, site_id: int) -> Site | None:
        return self.db.scalar(select(Site).where(Site.id == site_id))

    def get_site_by_code(self, code: str) -> Site | None:
        return self.db.scalar(select(Site).where(Site.code == code))

    def get_site_by_name(self, name: str) -> Site | None:
        return self.db.scalar(select(Site).where(Site.name == name))

    def count_devices_by_site(self, site_id: int) -> int:
        return (
            self.db.scalar(
                select(func.count(NetworkDevice.id)).where(
                    NetworkDevice.site_id == site_id,
                    NetworkDevice.is_deleted.is_(False),
                )
            )
            or 0
        )

    def list_sites(
        self,
        *,
        keyword: str | None = None,
        region: str | None = None,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Site], int]:
        stmt = select(Site)
        if keyword and keyword.strip():
            kw = f"%{keyword.strip()}%"
            stmt = stmt.where(or_(Site.code.ilike(kw), Site.name.ilike(kw), Site.address.ilike(kw)))
        if region and region.strip():
            stmt = stmt.where(Site.region.ilike(f"%{region.strip()}%"))
        if is_active is not None:
            stmt = stmt.where(Site.is_active.is_(is_active))

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = list(
            self.db.scalars(
                stmt.order_by(Site.id.asc()).offset((page - 1) * page_size).limit(page_size)
            ).all()
        )
        return items, total

    def create_site(self, site: Site) -> Site:
        self.db.add(site)
        self.db.flush()
        return site

    def delete_site(self, site: Site) -> None:
        self.db.delete(site)
        self.db.flush()

    # ---- Department ----
    def get_department_by_id(self, dept_id: int) -> Department | None:
        return self.db.scalar(select(Department).where(Department.id == dept_id))

    def get_department_by_code(self, code: str) -> Department | None:
        return self.db.scalar(select(Department).where(Department.code == code))

    def count_child_departments(self, dept_id: int) -> int:
        return (
            self.db.scalar(select(func.count(Department.id)).where(Department.parent_id == dept_id))
            or 0
        )

    def count_devices_by_department(self, dept_id: int) -> int:
        return (
            self.db.scalar(
                select(func.count(NetworkDevice.id)).where(
                    NetworkDevice.department_id == dept_id,
                    NetworkDevice.is_deleted.is_(False),
                )
            )
            or 0
        )

    def list_departments(
        self,
        *,
        keyword: str | None = None,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[Department], int]:
        stmt = select(Department)
        if keyword and keyword.strip():
            kw = f"%{keyword.strip()}%"
            stmt = stmt.where(or_(Department.code.ilike(kw), Department.name.ilike(kw)))
        if is_active is not None:
            stmt = stmt.where(Department.is_active.is_(is_active))

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = list(
            self.db.scalars(
                stmt.order_by(Department.sort_order.asc(), Department.id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return items, total

    def create_department(self, dept: Department) -> Department:
        self.db.add(dept)
        self.db.flush()
        return dept

    def delete_department(self, dept: Department) -> None:
        self.db.delete(dept)
        self.db.flush()

    # ---- DeviceCredential ----
    def get_credential_by_id(self, cred_id: int) -> DeviceCredential | None:
        return self.db.scalar(
            select(DeviceCredential).where(
                DeviceCredential.id == cred_id,
                DeviceCredential.is_deleted.is_(False),
            )
        )

    def get_credential_by_name(self, name: str, exclude_id: int | None = None) -> DeviceCredential | None:
        stmt = select(DeviceCredential).where(
            DeviceCredential.name == name,
            DeviceCredential.is_deleted.is_(False),
        )
        if exclude_id is not None:
            stmt = stmt.where(DeviceCredential.id != exclude_id)
        return self.db.scalar(stmt)

    def count_devices_by_credential(self, cred_id: int) -> int:
        return (
            self.db.scalar(
                select(func.count(NetworkDevice.id)).where(
                    NetworkDevice.credential_id == cred_id,
                    NetworkDevice.is_deleted.is_(False),
                )
            )
            or 0
        )

    def list_credentials(
        self,
        *,
        keyword: str | None = None,
        auth_type: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[DeviceCredential], int]:
        stmt = select(DeviceCredential).where(DeviceCredential.is_deleted.is_(False))
        if keyword and keyword.strip():
            kw = f"%{keyword.strip()}%"
            stmt = stmt.where(
                or_(
                    DeviceCredential.name.ilike(kw),
                    DeviceCredential.username.ilike(kw),
                )
            )
        if auth_type and auth_type.strip():
            stmt = stmt.where(DeviceCredential.auth_type == auth_type.strip())

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = list(
            self.db.scalars(
                stmt.order_by(DeviceCredential.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return items, total

    def create_credential(self, cred: DeviceCredential) -> DeviceCredential:
        self.db.add(cred)
        self.db.flush()
        return cred
