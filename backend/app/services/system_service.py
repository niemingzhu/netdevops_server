from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.exception_handlers import AppException, ConflictException, NotFoundException
from app.core.security import credential_cipher
from app.models.credential import DeviceCredential
from app.models.organization import Department, Dictionary, Site
from app.models.rbac import User
from app.repositories.system_repo import SystemRepository
from app.schemas.credential import DeviceCredentialCreate, DeviceCredentialUpdate
from app.schemas.system import (
    DepartmentCreate,
    DepartmentUpdate,
    DictionaryCreate,
    DictionaryUpdate,
    SiteCreate,
    SiteUpdate,
)
from app.services.audit_service import AuditService


class SystemService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = SystemRepository(db)
        self.audit = AuditService(db)

    # ---------------- Dictionary ----------------
    def list_dicts(
        self,
        *,
        dict_type: str | None = None,
        keyword: str | None = None,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[Dictionary], int]:
        return self.repo.list_dicts(
            dict_type=dict_type,
            keyword=keyword,
            is_active=is_active,
            page=page,
            page_size=page_size,
        )

    def list_active_dicts_by_type(self, dict_type: str) -> list[Dictionary]:
        return self.repo.list_active_dicts_by_type(dict_type.strip())

    def create_dict(
        self, payload: DictionaryCreate, operator: User, client_ip: str | None = None
    ) -> Dictionary:
        if self.repo.get_dict_by_type_code(payload.dict_type.strip(), payload.dict_code.strip()):
            raise ConflictException(
                f"字典项 '{payload.dict_type}:{payload.dict_code}' 已存在"
            )
        item = Dictionary(
            dict_type=payload.dict_type.strip(),
            dict_code=payload.dict_code.strip(),
            dict_label=payload.dict_label.strip(),
            tag_color=payload.tag_color,
            extra_meta=payload.extra_meta,
            sort_order=payload.sort_order,
            is_default=payload.is_default,
            is_active=payload.is_active,
            description=payload.description,
        )
        self.repo.create_dict(item)
        self.audit.record(
            module="数据字典",
            action=f"新增字典项: {item.dict_type}:{item.dict_code}",
            http_method="POST",
            request_path="/api/v1/dictionaries",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=payload.model_dump(),
        )
        self.db.commit()
        self.db.refresh(item)
        return item

    def update_dict(
        self,
        dict_id: int,
        payload: DictionaryUpdate,
        operator: User,
        client_ip: str | None = None,
    ) -> Dictionary:
        item = self.repo.get_dict_by_id(dict_id)
        if not item:
            raise NotFoundException(f"字典项不存在 (id={dict_id})")

        for field, val in payload.model_dump(exclude_unset=True).items():
            setattr(item, field, val)

        self.audit.record(
            module="数据字典",
            action=f"更新字典项: {item.dict_type}:{item.dict_code}",
            http_method="PUT",
            request_path=f"/api/v1/dictionaries/{dict_id}",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=payload.model_dump(exclude_unset=True),
        )
        self.db.commit()
        self.db.refresh(item)
        return item

    def delete_dict(self, dict_id: int, operator: User, client_ip: str | None = None) -> None:
        item = self.repo.get_dict_by_id(dict_id)
        if not item:
            raise NotFoundException(f"字典项不存在 (id={dict_id})")
        key = f"{item.dict_type}:{item.dict_code}"
        self.repo.delete_dict(item)
        self.audit.record(
            module="数据字典",
            action=f"删除字典项: {key}",
            http_method="DELETE",
            request_path=f"/api/v1/dictionaries/{dict_id}",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params={"dict_id": dict_id, "key": key},
        )
        self.db.commit()

    # ---------------- Site ----------------
    def list_sites(
        self,
        *,
        keyword: str | None = None,
        region: str | None = None,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Site], int]:
        return self.repo.list_sites(
            keyword=keyword,
            region=region,
            is_active=is_active,
            page=page,
            page_size=page_size,
        )

    def create_site(self, payload: SiteCreate, operator: User, client_ip: str | None = None) -> Site:
        if self.repo.get_site_by_code(payload.code.strip()):
            raise ConflictException(f"站点编码 '{payload.code}' 已存在")
        if self.repo.get_site_by_name(payload.name.strip()):
            raise ConflictException(f"站点名称 '{payload.name}' 已存在")

        site = Site(
            code=payload.code.strip(),
            name=payload.name.strip(),
            region=payload.region,
            address=payload.address,
            contact_person=payload.contact_person,
            contact_phone=payload.contact_phone,
            is_active=payload.is_active,
            description=payload.description,
        )
        self.repo.create_site(site)
        self.audit.record(
            module="站点管理",
            action=f"新增站点: {site.name} ({site.code})",
            http_method="POST",
            request_path="/api/v1/sites",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=payload.model_dump(),
        )
        self.db.commit()
        self.db.refresh(site)
        return site

    def update_site(
        self,
        site_id: int,
        payload: SiteUpdate,
        operator: User,
        client_ip: str | None = None,
    ) -> Site:
        site = self.repo.get_site_by_id(site_id)
        if not site:
            raise NotFoundException(f"站点不存在 (id={site_id})")

        data = payload.model_dump(exclude_unset=True)
        if "name" in data and data["name"] != site.name:
            if self.repo.get_site_by_name(data["name"]):
                raise ConflictException(f"站点名称 '{data['name']}' 已存在")

        for field, val in data.items():
            setattr(site, field, val)

        self.audit.record(
            module="站点管理",
            action=f"更新站点: {site.name}",
            http_method="PUT",
            request_path=f"/api/v1/sites/{site_id}",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=data,
        )
        self.db.commit()
        self.db.refresh(site)
        return site

    def delete_site(self, site_id: int, operator: User, client_ip: str | None = None) -> None:
        site = self.repo.get_site_by_id(site_id)
        if not site:
            raise NotFoundException(f"站点不存在 (id={site_id})")
        if self.repo.count_devices_by_site(site_id) > 0:
            raise AppException("该站点下仍有关联的活跃设备，无法删除", code=40060)

        name = site.name
        self.repo.delete_site(site)
        self.audit.record(
            module="站点管理",
            action=f"删除站点: {name}",
            http_method="DELETE",
            request_path=f"/api/v1/sites/{site_id}",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params={"site_id": site_id, "name": name},
        )
        self.db.commit()

    # ---------------- Department ----------------
    def list_departments(
        self,
        *,
        keyword: str | None = None,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[Department], int]:
        return self.repo.list_departments(
            keyword=keyword,
            is_active=is_active,
            page=page,
            page_size=page_size,
        )

    def create_department(
        self, payload: DepartmentCreate, operator: User, client_ip: str | None = None
    ) -> Department:
        if self.repo.get_department_by_code(payload.code.strip()):
            raise ConflictException(f"部门编码 '{payload.code}' 已存在")
        if payload.parent_id is not None and not self.repo.get_department_by_id(payload.parent_id):
            raise NotFoundException(f"上级部门不存在 (id={payload.parent_id})")

        dept = Department(
            parent_id=payload.parent_id,
            code=payload.code.strip(),
            name=payload.name.strip(),
            leader=payload.leader,
            sort_order=payload.sort_order,
            is_active=payload.is_active,
        )
        self.repo.create_department(dept)
        self.audit.record(
            module="部门管理",
            action=f"新增部门: {dept.name} ({dept.code})",
            http_method="POST",
            request_path="/api/v1/departments",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=payload.model_dump(),
        )
        self.db.commit()
        self.db.refresh(dept)
        return dept

    def update_department(
        self,
        dept_id: int,
        payload: DepartmentUpdate,
        operator: User,
        client_ip: str | None = None,
    ) -> Department:
        dept = self.repo.get_department_by_id(dept_id)
        if not dept:
            raise NotFoundException(f"部门不存在 (id={dept_id})")

        data = payload.model_dump(exclude_unset=True)
        if "parent_id" in data and data["parent_id"] is not None:
            if data["parent_id"] == dept_id:
                raise AppException("上级部门不能设置为自身", code=40061)
            if not self.repo.get_department_by_id(data["parent_id"]):
                raise NotFoundException(f"上级部门不存在 (id={data['parent_id']})")

        for field, val in data.items():
            setattr(dept, field, val)

        self.audit.record(
            module="部门管理",
            action=f"更新部门: {dept.name}",
            http_method="PUT",
            request_path=f"/api/v1/departments/{dept_id}",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=data,
        )
        self.db.commit()
        self.db.refresh(dept)
        return dept

    def delete_department(self, dept_id: int, operator: User, client_ip: str | None = None) -> None:
        dept = self.repo.get_department_by_id(dept_id)
        if not dept:
            raise NotFoundException(f"部门不存在 (id={dept_id})")
        if self.repo.count_child_departments(dept_id) > 0:
            raise AppException("该部门下仍存在子部门，无法删除", code=40062)
        if self.repo.count_devices_by_department(dept_id) > 0:
            raise AppException("该部门下仍有关联的活跃设备，无法删除", code=40063)

        name = dept.name
        self.repo.delete_department(dept)
        self.audit.record(
            module="部门管理",
            action=f"删除部门: {name}",
            http_method="DELETE",
            request_path=f"/api/v1/departments/{dept_id}",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params={"dept_id": dept_id, "name": name},
        )
        self.db.commit()

    # ---------------- DeviceCredential (Encrypted) ----------------
    def list_credentials(
        self,
        *,
        keyword: str | None = None,
        auth_type: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[DeviceCredential], int]:
        return self.repo.list_credentials(
            keyword=keyword,
            auth_type=auth_type,
            page=page,
            page_size=page_size,
        )

    def get_credential(self, cred_id: int) -> DeviceCredential:
        cred = self.repo.get_credential_by_id(cred_id)
        if not cred:
            raise NotFoundException(f"设备凭据不存在 (id={cred_id})")
        return cred

    def create_credential(
        self,
        payload: DeviceCredentialCreate,
        operator: User,
        client_ip: str | None = None,
    ) -> DeviceCredential:
        if self.repo.get_credential_by_name(payload.name.strip()):
            raise ConflictException(f"凭据名称 '{payload.name}' 已存在")

        cred = DeviceCredential(
            name=payload.name.strip(),
            auth_type=payload.auth_type,
            username=payload.username,
            password_encrypted=credential_cipher.encrypt(payload.password),
            enable_secret_encrypted=credential_cipher.encrypt(payload.enable_secret),
            ssh_private_key_encrypted=credential_cipher.encrypt(payload.ssh_private_key),
            snmp_community_encrypted=credential_cipher.encrypt(payload.snmp_community),
            snmp_v3_auth_encrypted=credential_cipher.encrypt(payload.snmp_v3_auth),
            key_version="v1",
            description=payload.description,
        )
        self.repo.create_credential(cred)
        self.audit.record(
            module="设备凭据",
            action=f"新增加密凭据模板: {cred.name}",
            http_method="POST",
            request_path="/api/v1/credentials",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=payload.model_dump(),
        )
        self.db.commit()
        self.db.refresh(cred)
        return cred

    def update_credential(
        self,
        cred_id: int,
        payload: DeviceCredentialUpdate,
        operator: User,
        client_ip: str | None = None,
    ) -> DeviceCredential:
        cred = self.get_credential(cred_id)
        data = payload.model_dump(exclude_unset=True)

        if "name" in data and data["name"] != cred.name:
            if self.repo.get_credential_by_name(data["name"], exclude_id=cred_id):
                raise ConflictException(f"凭据名称 '{data['name']}' 已存在")

        secret_map = {
            "password": "password_encrypted",
            "enable_secret": "enable_secret_encrypted",
            "ssh_private_key": "ssh_private_key_encrypted",
            "snmp_community": "snmp_community_encrypted",
            "snmp_v3_auth": "snmp_v3_auth_encrypted",
        }
        for plain_field, cipher_field in secret_map.items():
            if plain_field in data:
                plain_val = data.pop(plain_field)
                if plain_val:
                    setattr(cred, cipher_field, credential_cipher.encrypt(plain_val))

        for field, val in data.items():
            setattr(cred, field, val)

        self.audit.record(
            module="设备凭据",
            action=f"更新加密凭据模板: {cred.name}",
            http_method="PUT",
            request_path=f"/api/v1/credentials/{cred_id}",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=payload.model_dump(exclude_unset=True),
        )
        self.db.commit()
        self.db.refresh(cred)
        return cred

    def delete_credential(self, cred_id: int, operator: User, client_ip: str | None = None) -> None:
        cred = self.get_credential(cred_id)
        if self.repo.count_devices_by_credential(cred_id) > 0:
            raise AppException("该凭据模板仍被活跃设备引用，请先解绑后再删除", code=40064)

        cred.is_deleted = True
        cred.deleted_at = datetime.now(timezone.utc)
        self.audit.record(
            module="设备凭据",
            action=f"删除加密凭据模板: {cred.name}",
            http_method="DELETE",
            request_path=f"/api/v1/credentials/{cred_id}",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params={"cred_id": cred_id, "name": cred.name},
        )
        self.db.commit()
