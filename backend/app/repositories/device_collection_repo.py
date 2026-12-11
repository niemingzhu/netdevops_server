from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.models.audit import AssetChangeLog
from app.models.credential import DeviceCredential
from app.models.device import NetworkDevice
from app.models.device_metric import DeviceMetric


class DeviceCollectionRepository:
    """设备指标历史与自动采集结果持久化仓储（分离运行指标更新与资产字段变更）"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_active_device(self, device_id: int) -> NetworkDevice | None:
        return self.db.scalar(
            select(NetworkDevice).where(
                NetworkDevice.id == device_id,
                NetworkDevice.is_deleted.is_(False),
            )
        )

    def get_credential(self, credential_id: int) -> DeviceCredential | None:
        return self.db.scalar(
            select(DeviceCredential).where(
                DeviceCredential.id == credential_id,
                DeviceCredential.is_deleted.is_(False),
            )
        )

    def list_target_devices(
        self,
        *,
        device_ids: list[int] | None = None,
        vendor: str | None = None,
        device_type: str | None = None,
        site_id: int | None = None,
        limit: int = 500,
    ) -> list[NetworkDevice]:
        stmt = select(NetworkDevice).where(NetworkDevice.is_deleted.is_(False))
        if device_ids is not None:
            if not device_ids:
                return []
            stmt = stmt.where(NetworkDevice.id.in_(device_ids))
        if vendor and vendor.strip():
            stmt = stmt.where(NetworkDevice.vendor == vendor.strip())
        if device_type and device_type.strip():
            stmt = stmt.where(NetworkDevice.device_type == device_type.strip())
        if site_id is not None:
            stmt = stmt.where(NetworkDevice.site_id == site_id)
        return list(self.db.scalars(stmt.order_by(NetworkDevice.id.asc()).limit(limit)).all())

    def update_runtime_metrics_only(
        self,
        device_id: int,
        values: dict[str, Any],
    ) -> int:
        """
        仅更新设备运行指标（cpu_usage/memory_usage/online_status/last_collection_at/last_seen_at/collection_status/collection_error），
        显式保持 updated_at 不变（防止 SQLAlchemy onupdate=func.now() 触发），不触碰 version。
        """
        if not values:
            return 0
        safe_values = dict(values)
        safe_values["updated_at"] = NetworkDevice.updated_at
        stmt = (
            update(NetworkDevice)
            .where(NetworkDevice.id == device_id, NetworkDevice.is_deleted.is_(False))
            .values(**safe_values)
            .execution_options(synchronize_session=False)
        )
        result = self.db.execute(stmt)
        return int(result.rowcount or 0)

    def update_asset_fields_with_optimistic_lock(
        self,
        device_id: int,
        expected_version: int,
        values: dict[str, Any],
    ) -> int:
        """自动采集更新型号/软件版本/序列号/硬件版本时走数据库级乐观锁并推进 version"""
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
            .execution_options(synchronize_session=False)
        )
        result = self.db.execute(stmt)
        return int(result.rowcount or 0)

    def add_metric(self, metric: DeviceMetric) -> DeviceMetric:
        self.db.add(metric)
        self.db.flush()
        return metric

    def add_change_log(self, log: AssetChangeLog) -> AssetChangeLog:
        self.db.add(log)
        self.db.flush()
        return log

    def list_device_metrics(
        self,
        device_id: int,
        *,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        collection_status: str | None = None,
        page: int = 1,
        page_size: int = 100,
    ) -> tuple[list[DeviceMetric], int]:
        stmt = select(DeviceMetric).where(DeviceMetric.device_id == device_id)
        if start_time is not None:
            stmt = stmt.where(DeviceMetric.collected_at >= start_time)
        if end_time is not None:
            stmt = stmt.where(DeviceMetric.collected_at <= end_time)
        if collection_status and collection_status.strip():
            stmt = stmt.where(DeviceMetric.collection_status == collection_status.strip())

        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(DeviceMetric.collected_at.desc(), DeviceMetric.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return items, total

    def delete_metrics_before(self, cutoff: datetime) -> int:
        stmt = delete(DeviceMetric).where(DeviceMetric.collected_at < cutoff)
        result = self.db.execute(stmt)
        return int(result.rowcount or 0)
