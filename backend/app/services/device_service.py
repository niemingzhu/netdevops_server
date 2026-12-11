from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exception_handlers import AppException, ConflictException, NotFoundException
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

# 需要校验活跃数据字典编码的设备字段 -> 字典类型映射
DICT_FIELD_TYPE_MAP: dict[str, str] = {
    "vendor": "vendor",
    "device_type": "device_type",
    "device_role": "device_role",
    "status": "asset_status",
    "online_status": "online_status",
    "management_protocol": "mgmt_protocol",
}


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

    def _raise_conflict_from_integrity(self, exc: IntegrityError) -> None:
        """统一回滚并将数据库级唯一/外键约束异常转换为明确的 HTTP 409"""
        self.db.rollback()
        err_text = str(exc.orig or exc).lower()
        if "hostname" in err_text:
            raise ConflictException("并发写入冲突：设备名称已存在，请更换后重试") from exc
        if "management_ip" in err_text:
            raise ConflictException("并发写入冲突：管理 IP 已被其他设备占用") from exc
        if "serial_number" in err_text:
            raise ConflictException("并发写入冲突：设备序列号已存在") from exc
        raise ConflictException("数据唯一性或关联约束冲突，请检查设备名称、管理 IP 或序列号后重试") from exc

    def _validate_and_sync_references(self, data: dict[str, Any]) -> None:
        """
        主动校验主数据与字典关联有效性，避免脏外键与非法编码入库：
        - 站点是否存在且已启用（并同步 site/region）
        - 部门是否存在且已启用（并同步 department）
        - 加密凭据模板是否存在
        - 字典编码是否存在于已启用的字典配置中
        """
        site_id = data.get("site_id")
        if site_id is not None:
            site_obj = self.repo.get_site_by_id(site_id)
            if not site_obj:
                raise AppException(f"关联的物理站点不存在 (site_id={site_id})", code=40031)
            if not site_obj.is_active:
                raise AppException(f"关联的物理站点 '{site_obj.name}' 已停用，无法绑定", code=40031)
            if not data.get("site"):
                data["site"] = site_obj.name
            if not data.get("region") and site_obj.region:
                data["region"] = site_obj.region

        department_id = data.get("department_id")
        if department_id is not None:
            dept_obj = self.repo.get_department_by_id(department_id)
            if not dept_obj:
                raise AppException(f"关联的部门不存在 (department_id={department_id})", code=40032)
            if not dept_obj.is_active:
                raise AppException(f"关联的部门 '{dept_obj.name}' 已停用，无法绑定", code=40032)
            if not data.get("department"):
                data["department"] = dept_obj.name

        credential_id = data.get("credential_id")
        if credential_id is not None:
            cred_obj = self.repo.get_credential_by_id(credential_id)
            if not cred_obj:
                raise AppException(f"关联的加密凭据模板不存在或已删除 (credential_id={credential_id})", code=40033)

        for field_name, dict_type in DICT_FIELD_TYPE_MAP.items():
            val = data.get(field_name)
            if val is None or val == "":
                continue
            valid_codes = self.repo.get_active_dict_codes(dict_type)
            if valid_codes and val not in valid_codes:
                raise AppException(
                    f"字段 '{field_name}' 的值 '{val}' 不在有效的 '{dict_type}' 数据字典编码中",
                    code=40034,
                )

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
        self._validate_and_sync_references(data)
        self._check_uniqueness(
            hostname=data["hostname"],
            management_ip=data["management_ip"],
            serial_number=data.get("serial_number"),
        )

        device = NetworkDevice(**data)
        manual_sources = {
            f: "manual"
            for f in ("model", "software_version", "serial_number", "hardware_version")
            if data.get(f)
        }
        device.field_sources = manual_sources
        try:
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
        except IntegrityError as exc:
            self._raise_conflict_from_integrity(exc)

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

        # 快速前置版本提示（真正的并发隔离由下方数据库原子 UPDATE 保证）
        if payload.version != device.version:
            raise ConflictException(
                f"并发更新冲突：当前设备版本为 v{device.version}，提交版本为 v{payload.version}，请刷新后重试"
            )

        update_data = payload.model_dump(exclude_unset=True, exclude={"version", "change_reason"})
        if not update_data:
            return device

        self._validate_and_sync_references(update_data)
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
        atomic_values: dict[str, Any] = {}

        for field, new_val in update_data.items():
            old_val = getattr(device, field)
            if old_val != new_val:
                atomic_values[field] = new_val
                if field in TRACKED_DEVICE_FIELDS:
                    changed_fields.append(field)
                    before_diff[field] = before_snapshot[field]
                    after_diff[field] = _to_json_safe(new_val)

        if not atomic_values:
            return device

        # 人工修改资产核心字段时标记来源为 manual，避免自动采集意外覆盖人工确认值
        manual_tracked = [
            f
            for f in ("model", "software_version", "serial_number", "hardware_version")
            if f in atomic_values
        ]
        if manual_tracked:
            merged_sources = dict(device.field_sources or {})
            for f in manual_tracked:
                if atomic_values[f]:
                    merged_sources[f] = "manual"
                else:
                    merged_sources.pop(f, None)
            atomic_values["field_sources"] = merged_sources

        change_type = "STATUS" if set(changed_fields).issubset({"status", "online_status"}) else "UPDATE"
        new_hostname = atomic_values.get("hostname", device.hostname)
        new_ip = atomic_values.get("management_ip", device.management_ip)

        try:
            # 数据库级原子乐观锁更新：WHERE id=:id AND is_deleted=false AND version=:version
            affected_rows = self.repo.atomic_update_with_version(
                device_id=device.id,
                expected_version=payload.version,
                values=atomic_values,
            )
            if affected_rows == 0:
                self.db.rollback()
                raise ConflictException(
                    "并发更新冲突：设备已被其他用户修改或删除，请刷新获取最新版本后重试"
                )

            self.repo.add_change_log(
                AssetChangeLog(
                    device_id=device.id,
                    device_hostname=new_hostname,
                    device_ip=new_ip,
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
                action=f"修改网络设备: {new_hostname} (变更字段: {', '.join(changed_fields)})",
                http_method="PUT",
                request_path=f"/api/v1/devices/{device_id}",
                user_id=operator.id,
                username=operator.username,
                client_ip=client_ip,
                request_params=payload.model_dump(mode="json", exclude_unset=True),
            )
            self.db.commit()
        except IntegrityError as exc:
            self._raise_conflict_from_integrity(exc)

        self.db.expire(device)
        updated_device = self.repo.get_by_id(device_id)
        if not updated_device:
            raise NotFoundException(f"网络设备不存在 (id={device_id})")
        return updated_device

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
