from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.core.exception_handlers import ConflictException, NotFoundException
from app.models.audit import AssetChangeLog
from app.models.device import NetworkDevice
from app.models.rbac import User
from app.repositories.device_repo import DeviceRepository
from app.schemas.device import (
    BatchDeleteRequest,
    BatchDeleteResponse,
    DashboardChartsResponse,
    DashboardOverviewResponse,
    DeviceStatisticsResponse,
    NetworkDeviceCreate,
    NetworkDeviceUpdate,
    StatBucket,
    TrendPoint,
)
from app.services.audit_service import AuditService

# 纳入资产变更快照对比的业务字段清单（严禁纳入敏感凭据密文）
TRACKED_DEVICE_FIELDS: tuple[str, ...] = (
    "hostname",
    "management_ip",
    "vendor",
    "model",
    "device_type",
    "device_role",
    "site_id",
    "site",
    "region",
    "building",
    "room",
    "rack",
    "rack_position",
    "serial_number",
    "software_version",
    "hardware_version",
    "management_protocol",
    "management_port",
    "automation_platform",
    "credential_id",
    "status",
    "online_status",
    "purchase_date",
    "warranty_expiry_date",
    "responsible_person",
    "department_id",
    "department",
    "description",
    "extra_data",
)


def _to_json_safe(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _snapshot_device(device: NetworkDevice) -> dict[str, Any]:
    return {field: _to_json_safe(getattr(device, field)) for field in TRACKED_DEVICE_FIELDS}


class DeviceService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = DeviceRepository(db)
        self.audit = AuditService(db)

    def _sync_org_names(self, data: dict[str, Any]) -> None:
        """若传入了 site_id / department_id 且未显式提供名称，则自动同步主数据名称"""
        if data.get("site_id") and not data.get("site"):
            site_obj = self.repo.get_site_by_id(data["site_id"])
            if site_obj:
                data["site"] = site_obj.name
                if not data.get("region") and site_obj.region:
                    data["region"] = site_obj.region
        if data.get("department_id") and not data.get("department"):
            dept_obj = self.repo.get_department_by_id(data["department_id"])
            if dept_obj:
                data["department"] = dept_obj.name

    def _check_uniqueness(
        self,
        *,
        hostname: str | None = None,
        management_ip: str | None = None,
        serial_number: str | None = None,
        exclude_id: int | None = None,
    ) -> None:
        if hostname and self.repo.get_active_by_hostname(hostname, exclude_id=exclude_id):
            raise ConflictException(f"设备名称 '{hostname}' 已存在")
        if management_ip and self.repo.get_active_by_ip(management_ip, exclude_id=exclude_id):
            raise ConflictException(f"管理 IP '{management_ip}' 已被其他设备占用")
        if serial_number and self.repo.get_active_by_sn(serial_number, exclude_id=exclude_id):
            raise ConflictException(f"设备序列号 '{serial_number}' 已存在")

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
        return self.repo.list_devices(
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
            sort_by=sort_by,
            sort_order=sort_order,
            page=page,
            page_size=page_size,
        )

    def get_device(self, device_id: int) -> NetworkDevice:
        device = self.repo.get_by_id(device_id)
        if not device:
            raise NotFoundException(f"网络设备不存在 (id={device_id})")
        return device

    def create_device(
        self,
        payload: NetworkDeviceCreate,
        operator: User,
        client_ip: str | None = None,
    ) -> NetworkDevice:
        data = payload.model_dump(exclude={"change_reason"})
        self._sync_org_names(data)
        self._check_uniqueness(
            hostname=data["hostname"],
            management_ip=data["management_ip"],
            serial_number=data.get("serial_number"),
        )

        device = NetworkDevice(**data)
        self.repo.create(device)

        after_snapshot = _snapshot_device(device)
        self.repo.add_change_log(
            AssetChangeLog(
                device_id=device.id,
                device_hostname=device.hostname,
                device_ip=device.management_ip,
                change_type="CREATE",
                changed_fields=[k for k, v in after_snapshot.items() if v is not None],
                before_data=None,
                after_data=after_snapshot,
                change_reason=payload.change_reason or "手动新增设备入库",
                operator_id=operator.id,
                operator_name=operator.real_name,
            )
        )
        self.audit.record(
            module="设备资产",
            action=f"新增网络设备: {device.hostname} ({device.management_ip})",
            http_method="POST",
            request_path="/api/v1/devices",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=payload.model_dump(mode="json"),
        )
        self.db.commit()
        self.db.refresh(device)
        return device

    def update_device(
        self,
        device_id: int,
        payload: NetworkDeviceUpdate,
        operator: User,
        client_ip: str | None = None,
    ) -> NetworkDevice:
        device = self.get_device(device_id)

        # 乐观锁并发更新校验
        if payload.version is not None and payload.version != device.version:
            raise ConflictException(
                f"并发更新冲突：当前设备版本为 v{device.version}，提交版本为 v{payload.version}，请刷新后重试"
            )

        update_data = payload.model_dump(exclude_unset=True, exclude={"version", "change_reason"})
        if not update_data:
            return device

        self._sync_org_names(update_data)
        self._check_uniqueness(
            hostname=update_data.get("hostname"),
            management_ip=update_data.get("management_ip"),
            serial_number=update_data.get("serial_number"),
            exclude_id=device.id,
        )

        before_snapshot = _snapshot_device(device)
        changed_fields: list[str] = []
        before_diff: dict[str, Any] = {}
        after_diff: dict[str, Any] = {}

        for field, new_val in update_data.items():
            old_val = getattr(device, field)
            if old_val != new_val:
                setattr(device, field, new_val)
                if field in TRACKED_DEVICE_FIELDS:
                    changed_fields.append(field)
                    before_diff[field] = before_snapshot[field]
                    after_diff[field] = _to_json_safe(new_val)

        if not changed_fields:
            return device

        device.version += 1
        change_type = "STATUS" if set(changed_fields).issubset({"status", "online_status"}) else "UPDATE"

        self.repo.add_change_log(
            AssetChangeLog(
                device_id=device.id,
                device_hostname=device.hostname,
                device_ip=device.management_ip,
                change_type=change_type,
                changed_fields=changed_fields,
                before_data=before_diff,
                after_data=after_diff,
                change_reason=payload.change_reason or "更新设备资产信息",
                operator_id=operator.id,
                operator_name=operator.real_name,
            )
        )
        self.audit.record(
            module="设备资产",
            action=f"修改网络设备: {device.hostname} (变更字段: {', '.join(changed_fields)})",
            http_method="PUT",
            request_path=f"/api/v1/devices/{device_id}",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params=payload.model_dump(mode="json", exclude_unset=True),
        )
        self.db.commit()
        self.db.refresh(device)
        return device

    def delete_device(
        self,
        device_id: int,
        operator: User,
        reason: str | None = None,
        client_ip: str | None = None,
    ) -> None:
        device = self.get_device(device_id)
        before_snapshot = _snapshot_device(device)

        device.is_deleted = True
        device.deleted_at = datetime.now(timezone.utc)
        device.version += 1

        self.repo.add_change_log(
            AssetChangeLog(
                device_id=device.id,
                device_hostname=device.hostname,
                device_ip=device.management_ip,
                change_type="DELETE",
                changed_fields=["is_deleted"],
                before_data=before_snapshot,
                after_data={"is_deleted": True},
                change_reason=reason or "软删除设备资产",
                operator_id=operator.id,
                operator_name=operator.real_name,
            )
        )
        self.audit.record(
            module="设备资产",
            action=f"删除网络设备: {device.hostname} ({device.management_ip})",
            http_method="DELETE",
            request_path=f"/api/v1/devices/{device_id}",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params={"device_id": device_id, "reason": reason},
        )
        self.db.commit()

    def batch_delete_devices(
        self,
        payload: BatchDeleteRequest,
        operator: User,
        client_ip: str | None = None,
    ) -> BatchDeleteResponse:
        unique_ids = list(dict.fromkeys(payload.device_ids))
        devices = self.repo.get_by_ids(unique_ids)
        found_map = {d.id: d for d in devices}
        not_found_ids = [did for did in unique_ids if did not in found_map]

        now = datetime.now(timezone.utc)
        deleted_ids: list[int] = []
        for device in devices:
            before_snapshot = _snapshot_device(device)
            device.is_deleted = True
            device.deleted_at = now
            device.version += 1
            deleted_ids.append(device.id)
            self.repo.add_change_log(
                AssetChangeLog(
                    device_id=device.id,
                    device_hostname=device.hostname,
                    device_ip=device.management_ip,
                    change_type="DELETE",
                    changed_fields=["is_deleted"],
                    before_data=before_snapshot,
                    after_data={"is_deleted": True},
                    change_reason=payload.reason or "批量软删除设备资产",
                    operator_id=operator.id,
                    operator_name=operator.real_name,
                )
            )

        self.audit.record(
            module="设备资产",
            action=f"批量删除网络设备 (成功 {len(deleted_ids)} 台)",
            http_method="POST",
            request_path="/api/v1/devices/batch-delete",
            user_id=operator.id,
            username=operator.username,
            client_ip=client_ip,
            request_params={
                "requested_ids": unique_ids,
                "deleted_ids": deleted_ids,
                "not_found_ids": not_found_ids,
                "reason": payload.reason,
            },
        )
        self.db.commit()
        return BatchDeleteResponse(
            deleted_count=len(deleted_ids),
            deleted_ids=deleted_ids,
            not_found_ids=not_found_ids,
        )

    # ---- Statistics & Dashboard ----
    def get_statistics(self) -> DeviceStatisticsResponse:
        total = self.repo.count_active()
        online_buckets = dict(self.repo.group_count_by(NetworkDevice.online_status, "unknown"))
        online_count = online_buckets.get("online", 0)
        offline_count = online_buckets.get("offline", 0)
        unknown_count = total - online_count - offline_count
        online_rate = round((online_count / total) * 100, 2) if total > 0 else 0.0

        return DeviceStatisticsResponse(
            total=total,
            online_count=online_count,
            offline_count=offline_count,
            unknown_count=max(unknown_count, 0),
            online_rate=online_rate,
            warranty_expiring_30d=self.repo.count_warranty_expiring(30),
            by_vendor=[StatBucket(name=k, count=v) for k, v in self.repo.group_count_by(NetworkDevice.vendor)],
            by_device_type=[StatBucket(name=k, count=v) for k, v in self.repo.group_count_by(NetworkDevice.device_type)],
            by_device_role=[StatBucket(name=k, count=v) for k, v in self.repo.group_count_by(NetworkDevice.device_role)],
            by_status=[StatBucket(name=k, count=v) for k, v in self.repo.group_count_by(NetworkDevice.status)],
            by_online_status=[StatBucket(name=k, count=v) for k, v in self.repo.group_count_by(NetworkDevice.online_status)],
            by_site=[StatBucket(name=k, count=v) for k, v in self.repo.group_count_by(NetworkDevice.site)],
            by_region=[StatBucket(name=k, count=v) for k, v in self.repo.group_count_by(NetworkDevice.region)],
        )

    def get_dashboard_overview(self) -> DashboardOverviewResponse:
        total = self.repo.count_active()
        online_map = dict(self.repo.group_count_by(NetworkDevice.online_status, "unknown"))
        status_map = dict(self.repo.group_count_by(NetworkDevice.status, "unknown"))

        online_count = online_map.get("online", 0)
        offline_count = online_map.get("offline", 0)
        unknown_count = max(total - online_count - offline_count, 0)
        online_rate = round((online_count / total) * 100, 2) if total > 0 else 0.0

        return DashboardOverviewResponse(
            total_devices=total,
            online_devices=online_count,
            offline_devices=offline_count,
            unknown_devices=unknown_count,
            online_rate=online_rate,
            in_use_devices=status_map.get("in_use", 0),
            maintenance_devices=status_map.get("maintenance", 0),
            warranty_expiring_30d=self.repo.count_warranty_expiring(30),
            recent_changes_7d=self.repo.count_recent_changes(7),
        )

    def get_dashboard_charts(self) -> DashboardChartsResponse:
        return DashboardChartsResponse(
            by_vendor=[StatBucket(name=k, count=v) for k, v in self.repo.group_count_by(NetworkDevice.vendor)],
            by_device_type=[StatBucket(name=k, count=v) for k, v in self.repo.group_count_by(NetworkDevice.device_type)],
            by_status=[StatBucket(name=k, count=v) for k, v in self.repo.group_count_by(NetworkDevice.status)],
            by_online_status=[StatBucket(name=k, count=v) for k, v in self.repo.group_count_by(NetworkDevice.online_status)],
            by_site=[StatBucket(name=k, count=v) for k, v in self.repo.group_count_by(NetworkDevice.site)],
            by_region=[StatBucket(name=k, count=v) for k, v in self.repo.group_count_by(NetworkDevice.region)],
            change_trend_7d=[TrendPoint(date=d, count=c) for d, c in self.repo.get_change_trend(7)],
        )
