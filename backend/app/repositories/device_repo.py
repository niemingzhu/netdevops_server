from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import asc, desc, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.exception_handlers import AppException
from app.models.audit import AssetChangeLog
from app.models.credential import DeviceCredential
from app.models.device import NetworkDevice
from app.models.organization import Department, Dictionary, Site

# 严格排序字段白名单，杜绝直接拼接用户输入到 SQL
ALLOWED_SORT_FIELDS: dict[str, Any] = {
    "id": NetworkDevice.id,
    "hostname": NetworkDevice.hostname,
    "management_ip": NetworkDevice.management_ip,
    "vendor": NetworkDevice.vendor,
    "model": NetworkDevice.model,
    "device_type": NetworkDevice.device_type,
    "device_role": NetworkDevice.device_role,
    "site": NetworkDevice.site,
    "region": NetworkDevice.region,
    "status": NetworkDevice.status,
    "online_status": NetworkDevice.online_status,
    "cpu_usage": NetworkDevice.cpu_usage,
    "memory_usage": NetworkDevice.memory_usage,
    "last_collection_at": NetworkDevice.last_collection_at,
    "collection_status": NetworkDevice.collection_status,
    "responsible_person": NetworkDevice.responsible_person,
    "purchase_date": NetworkDevice.purchase_date,
    "warranty_expiry_date": NetworkDevice.warranty_expiry_date,
    "created_at": NetworkDevice.created_at,
    "updated_at": NetworkDevice.updated_at,
}


class DeviceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, device_id: int, include_deleted: bool = False) -> NetworkDevice | None:
        stmt = select(NetworkDevice).where(NetworkDevice.id == device_id)
        if not include_deleted:
            stmt = stmt.where(NetworkDevice.is_deleted.is_(False))
        return self.db.scalar(stmt)

    def get_by_ids(self, device_ids: list[int], include_deleted: bool = False) -> list[NetworkDevice]:
        if not device_ids:
            return []
        stmt = select(NetworkDevice).where(NetworkDevice.id.in_(device_ids))
        if not include_deleted:
            stmt = stmt.where(NetworkDevice.is_deleted.is_(False))
        return list(self.db.scalars(stmt).all())

    def get_active_by_hostname(
        self, hostname: str, exclude_id: int | None = None
    ) -> NetworkDevice | None:
        stmt = select(NetworkDevice).where(
            NetworkDevice.hostname == hostname,
            NetworkDevice.is_deleted.is_(False),
        )
        if exclude_id is not None:
            stmt = stmt.where(NetworkDevice.id != exclude_id)
        return self.db.scalar(stmt)

    def get_active_by_ip(
        self, management_ip: str, exclude_id: int | None = None
    ) -> NetworkDevice | None:
        stmt = select(NetworkDevice).where(
            NetworkDevice.management_ip == management_ip,
            NetworkDevice.is_deleted.is_(False),
        )
        if exclude_id is not None:
            stmt = stmt.where(NetworkDevice.id != exclude_id)
        return self.db.scalar(stmt)

    def get_active_by_sn(
        self, serial_number: str, exclude_id: int | None = None
    ) -> NetworkDevice | None:
        stmt = select(NetworkDevice).where(
            NetworkDevice.serial_number == serial_number,
            NetworkDevice.is_deleted.is_(False),
        )
        if exclude_id is not None:
            stmt = stmt.where(NetworkDevice.id != exclude_id)
        return self.db.scalar(stmt)

    def get_site_by_id(self, site_id: int) -> Site | None:
        return self.db.scalar(select(Site).where(Site.id == site_id))

    def get_department_by_id(self, department_id: int) -> Department | None:
        return self.db.scalar(select(Department).where(Department.id == department_id))

    def get_credential_by_id(self, credential_id: int) -> DeviceCredential | None:
        return self.db.scalar(select(DeviceCredential).where(DeviceCredential.id == credential_id))

    def get_active_dict_codes(self, dict_type: str) -> set[str]:
        rows = self.db.scalars(
            select(Dictionary.dict_code).where(
                Dictionary.dict_type == dict_type,
                Dictionary.is_active.is_(True),
            )
        ).all()
        return set(rows)

    def atomic_update_with_version(
        self,
        device_id: int,
        expected_version: int,
        values: dict[str, Any],
    ) -> int:
        """数据库级原子乐观锁更新：WHERE id=:id AND is_deleted=false AND version=:expected_version"""
        update_values = dict(values)
        update_values["version"] = NetworkDevice.version + 1
        update_values["updated_at"] = datetime.now(timezone.utc)
        stmt = (
            update(NetworkDevice)
            .where(
                NetworkDevice.id == device_id,
                NetworkDevice.is_deleted.is_(False),
                NetworkDevice.version == expected_version,
            )
            .values(**update_values)
        )
        result = self.db.execute(stmt)
        return int(result.rowcount or 0)

    def count_by_stmt(self, base_stmt: Any) -> int:
        return int(self.db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0)

    def iter_devices_by_cursor(
        self, base_stmt: Any, batch_size: int = 500
    ) -> Iterator[NetworkDevice]:
        """基于主键 ID 倒序游标分批读取设备，避免一次性将全表对象加载至内存"""
        last_id: int | None = None
        while True:
            page_stmt = base_stmt
            if last_id is not None:
                page_stmt = page_stmt.where(NetworkDevice.id < last_id)
            batch = list(
                self.db.scalars(
                    page_stmt.order_by(NetworkDevice.id.desc()).limit(batch_size)
                ).all()
            )
            if not batch:
                break
            for device in batch:
                yield device
            last_id = batch[-1].id
            # 释放已处理批次的 ORM 对象缓存，控制内存占用
            for device in batch:
                self.db.expunge(device)
            if len(batch) < batch_size:
                break

    def build_filter_stmt(
        self,
        *,
        keyword: str | None = None,
        hostname: str | None = None,
        management_ip: str | None = None,
        vendor: str | None = None,
        model: str | None = None,
        device_type: str | None = None,
        device_role: str | None = None,
        site: str | None = None,
        site_id: int | None = None,
        region: str | None = None,
        department: str | None = None,
        department_id: int | None = None,
        status: str | None = None,
        online_status: str | None = None,
        responsible_person: str | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
    ):
        stmt = select(NetworkDevice).where(NetworkDevice.is_deleted.is_(False))

        if keyword and keyword.strip():
            kw = f"%{keyword.strip()}%"
            stmt = stmt.where(
                or_(
                    NetworkDevice.hostname.ilike(kw),
                    NetworkDevice.management_ip.ilike(kw),
                    NetworkDevice.model.ilike(kw),
                    NetworkDevice.serial_number.ilike(kw),
                )
            )
        if hostname and hostname.strip():
            stmt = stmt.where(NetworkDevice.hostname.ilike(f"%{hostname.strip()}%"))
        if management_ip and management_ip.strip():
            stmt = stmt.where(NetworkDevice.management_ip.ilike(f"%{management_ip.strip()}%"))
        if vendor and vendor.strip():
            stmt = stmt.where(NetworkDevice.vendor == vendor.strip())
        if model and model.strip():
            stmt = stmt.where(NetworkDevice.model.ilike(f"%{model.strip()}%"))
        if device_type and device_type.strip():
            stmt = stmt.where(NetworkDevice.device_type == device_type.strip())
        if device_role and device_role.strip():
            stmt = stmt.where(NetworkDevice.device_role == device_role.strip())
        if site_id is not None:
            stmt = stmt.where(NetworkDevice.site_id == site_id)
        if site and site.strip():
            stmt = stmt.where(NetworkDevice.site.ilike(f"%{site.strip()}%"))
        if region and region.strip():
            stmt = stmt.where(NetworkDevice.region.ilike(f"%{region.strip()}%"))
        if department_id is not None:
            stmt = stmt.where(NetworkDevice.department_id == department_id)
        if department and department.strip():
            stmt = stmt.where(NetworkDevice.department.ilike(f"%{department.strip()}%"))
        if status and status.strip():
            stmt = stmt.where(NetworkDevice.status == status.strip())
        if online_status and online_status.strip():
            stmt = stmt.where(NetworkDevice.online_status == online_status.strip())
        if responsible_person and responsible_person.strip():
            stmt = stmt.where(
                NetworkDevice.responsible_person.ilike(f"%{responsible_person.strip()}%")
            )
        if created_from is not None:
            stmt = stmt.where(NetworkDevice.created_at >= created_from)
        if created_to is not None:
            stmt = stmt.where(NetworkDevice.created_at <= created_to)

        return stmt

    def list_devices(
        self,
        *,
        keyword: str | None = None,
        hostname: str | None = None,
        management_ip: str | None = None,
        vendor: str | None = None,
        model: str | None = None,
        device_type: str | None = None,
        device_role: str | None = None,
        site: str | None = None,
        site_id: int | None = None,
        region: str | None = None,
        department: str | None = None,
        department_id: int | None = None,
        status: str | None = None,
        online_status: str | None = None,
        responsible_person: str | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
        sort_by: str = "id",
        sort_order: str = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[NetworkDevice], int]:
        sort_col = ALLOWED_SORT_FIELDS.get(sort_by)
        if sort_col is None:
            allowed = ", ".join(sorted(ALLOWED_SORT_FIELDS.keys()))
            raise AppException(f"不支持的排序字段 '{sort_by}'，允许字段: {allowed}", code=40030)

        order_fn = asc if sort_order.lower() == "asc" else desc

        stmt = self.build_filter_stmt(
            keyword=keyword,
            hostname=hostname,
            management_ip=management_ip,
            vendor=vendor,
            model=model,
            device_type=device_type,
            device_role=device_role,
            site=site,
            site_id=site_id,
            region=region,
            department=department,
            department_id=department_id,
            status=status,
            online_status=online_status,
            responsible_person=responsible_person,
            created_from=created_from,
            created_to=created_to,
        )

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = list(
            self.db.scalars(
                stmt.order_by(order_fn(sort_col), desc(NetworkDevice.id))
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return items, total

    def create(self, device: NetworkDevice) -> NetworkDevice:
        self.db.add(device)
        self.db.flush()
        return device

    def add_change_log(self, log: AssetChangeLog) -> AssetChangeLog:
        self.db.add(log)
        self.db.flush()
        return log

    # ---- Statistics & Aggregations ----
    def count_active(self) -> int:
        return (
            self.db.scalar(
                select(func.count(NetworkDevice.id)).where(NetworkDevice.is_deleted.is_(False))
            )
            or 0
        )

    def group_count_by(self, column: Any, default_label: str = "未分配") -> list[tuple[str, int]]:
        rows = self.db.execute(
            select(func.coalesce(column, default_label), func.count(NetworkDevice.id))
            .where(NetworkDevice.is_deleted.is_(False))
            .group_by(column)
            .order_by(desc(func.count(NetworkDevice.id)))
        ).all()
        return [(str(name), int(cnt)) for name, cnt in rows]

    def count_warranty_expiring(self, days: int = 30) -> int:
        today = date.today()
        deadline = today + timedelta(days=days)
        return (
            self.db.scalar(
                select(func.count(NetworkDevice.id)).where(
                    NetworkDevice.is_deleted.is_(False),
                    NetworkDevice.warranty_expiry_date.is_not(None),
                    NetworkDevice.warranty_expiry_date >= today,
                    NetworkDevice.warranty_expiry_date <= deadline,
                )
            )
            or 0
        )

    def count_recent_changes(self, days: int = 7) -> int:
        since = datetime.now(timezone.utc) - timedelta(days=days)
        return (
            self.db.scalar(
                select(func.count(AssetChangeLog.id)).where(AssetChangeLog.created_at >= since)
            )
            or 0
        )

    def get_change_trend(self, days: int = 7) -> list[tuple[str, int]]:
        since = datetime.now(timezone.utc) - timedelta(days=days - 1)
        rows = self.db.scalars(
            select(AssetChangeLog.created_at).where(AssetChangeLog.created_at >= since)
        ).all()

        counts: dict[str, int] = {}
        today = datetime.now(timezone.utc).date()
        for offset in range(days - 1, -1, -1):
            day_str = (today - timedelta(days=offset)).isoformat()
            counts[day_str] = 0

        for ts in rows:
            day_str = ts.date().isoformat()
            if day_str in counts:
                counts[day_str] += 1

        return list(counts.items())
