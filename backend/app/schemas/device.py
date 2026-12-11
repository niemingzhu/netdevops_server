from __future__ import annotations

import ipaddress
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class NetworkDeviceBase(BaseModel):
    hostname: str = Field(..., min_length=1, max_length=128, description="设备名称")
    management_ip: str = Field(..., max_length=45, description="设备管理 IP (IPv4/IPv6)")
    vendor: str = Field(..., min_length=1, max_length=32, description="设备厂商编码")
    model: str = Field(..., min_length=1, max_length=100, description="设备型号")
    device_type: str = Field(..., min_length=1, max_length=32, description="设备类型编码")
    device_role: str | None = Field(default=None, max_length=32, description="设备角色编码")

    site_id: int | None = Field(default=None, description="所属站点 ID")
    site: str | None = Field(default=None, max_length=64, description="所属站点名称")
    region: str | None = Field(default=None, max_length=64, description="所属区域")
    building: str | None = Field(default=None, max_length=64, description="所属建筑")
    room: str | None = Field(default=None, max_length=64, description="所属机房")
    rack: str | None = Field(default=None, max_length=32, description="所属机柜")
    rack_position: str | None = Field(default=None, max_length=32, description="机柜 U 位")

    serial_number: str | None = Field(default=None, max_length=100, description="设备序列号")
    software_version: str | None = Field(default=None, max_length=128, description="软件版本")
    hardware_version: str | None = Field(default=None, max_length=128, description="硬件版本")

    management_protocol: str = Field(default="SSH", max_length=32, description="管理协议")
    management_port: int = Field(default=22, ge=1, le=65535, description="管理端口")
    automation_platform: str | None = Field(default=None, max_length=32, description="自动化平台驱动")
    collection_method: str = Field(default="auto", max_length=32, description="采集方式: auto/netmiko_textfsm/snmp_v2c/snmp_v3")
    credential_id: int | None = Field(default=None, description="关联加密凭据 ID")

    status: str = Field(default="in_use", max_length=32, description="资产状态")
    online_status: str = Field(default="unknown", max_length=32, description="在线状态")
    purchase_date: date | None = Field(default=None, description="采购日期")
    warranty_expiry_date: date | None = Field(default=None, description="保修到期日期")

    responsible_person: str | None = Field(default=None, max_length=64, description="责任人")
    department_id: int | None = Field(default=None, description="所属部门 ID")
    department: str | None = Field(default=None, max_length=64, description="所属部门名称")
    description: str | None = Field(default=None, description="设备描述")
    extra_data: dict[str, Any] = Field(default_factory=dict, description="扩展属性")

    @field_validator("management_ip")
    @classmethod
    def validate_management_ip(cls, value: str) -> str:
        cleaned = value.strip()
        try:
            ip_obj = ipaddress.ip_address(cleaned)
        except ValueError as exc:
            raise ValueError(f"非法的管理 IP 地址: {value}") from exc
        if ip_obj.is_unspecified or ip_obj.is_multicast:
            raise ValueError(f"管理 IP 不能为未指定地址或组播地址: {value}")
        return str(ip_obj)

    @field_validator("hostname")
    @classmethod
    def validate_hostname(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("设备名称不能为空白字符")
        return cleaned

    @field_validator("serial_number")
    @classmethod
    def normalize_serial_number(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None


class NetworkDeviceCreate(NetworkDeviceBase):
    change_reason: str | None = Field(default=None, max_length=255, description="入库备注/变更原因")


class NetworkDeviceUpdate(BaseModel):
    hostname: str | None = Field(default=None, min_length=1, max_length=128)
    management_ip: str | None = Field(default=None, max_length=45)
    vendor: str | None = Field(default=None, min_length=1, max_length=32)
    model: str | None = Field(default=None, min_length=1, max_length=100)
    device_type: str | None = Field(default=None, min_length=1, max_length=32)
    device_role: str | None = Field(default=None, max_length=32)

    site_id: int | None = None
    site: str | None = Field(default=None, max_length=64)
    region: str | None = Field(default=None, max_length=64)
    building: str | None = Field(default=None, max_length=64)
    room: str | None = Field(default=None, max_length=64)
    rack: str | None = Field(default=None, max_length=32)
    rack_position: str | None = Field(default=None, max_length=32)

    serial_number: str | None = Field(default=None, max_length=100)
    software_version: str | None = Field(default=None, max_length=128)
    hardware_version: str | None = Field(default=None, max_length=128)

    management_protocol: str | None = Field(default=None, max_length=32)
    management_port: int | None = Field(default=None, ge=1, le=65535)
    automation_platform: str | None = Field(default=None, max_length=32)
    collection_method: str | None = Field(default=None, max_length=32)
    credential_id: int | None = None

    status: str | None = Field(default=None, max_length=32)
    online_status: str | None = Field(default=None, max_length=32)
    purchase_date: date | None = None
    warranty_expiry_date: date | None = None

    responsible_person: str | None = Field(default=None, max_length=64)
    department_id: int | None = None
    department: str | None = Field(default=None, max_length=64)
    description: str | None = None
    extra_data: dict[str, Any] | None = None

    version: int = Field(..., ge=1, description="乐观锁版本号（必填，用于数据库级原子并发控制）")
    change_reason: str | None = Field(default=None, max_length=255, description="变更原因")

    @field_validator("management_ip")
    @classmethod
    def validate_optional_ip(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return NetworkDeviceBase.validate_management_ip(value)

    @field_validator("hostname")
    @classmethod
    def validate_optional_hostname(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return NetworkDeviceBase.validate_hostname(value)

    @field_validator("serial_number")
    @classmethod
    def normalize_optional_sn(cls, value: str | None) -> str | None:
        return NetworkDeviceBase.normalize_serial_number(value)


class NetworkDeviceResponse(NetworkDeviceBase):
    """设备响应模型：严禁暴露密码、SSH 私钥或 SNMP 团体字"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    version: int
    cpu_usage: float | None = None
    memory_usage: float | None = None
    last_collection_at: datetime | None = None
    last_seen_at: datetime | None = None
    collection_status: str = "never"
    collection_error: str | None = None
    field_sources: dict[str, str] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class BatchDeleteRequest(BaseModel):
    device_ids: list[int] = Field(..., min_length=1, max_length=500, description="待删除的设备 ID 列表")
    reason: str | None = Field(default=None, max_length=255, description="批量删除/报废原因")


class BatchDeleteResponse(BaseModel):
    deleted_count: int
    deleted_ids: list[int]
    not_found_ids: list[int]


class StatBucket(BaseModel):
    name: str
    count: int


class DeviceStatisticsResponse(BaseModel):
    total: int
    online_count: int
    offline_count: int
    unknown_count: int
    online_rate: float = Field(..., description="在线率（百分比，保留 2 位小数）")
    warranty_expiring_30d: int = Field(..., description="未来 30 天内维保到期设备数")
    by_vendor: list[StatBucket] = Field(default_factory=list)
    by_device_type: list[StatBucket] = Field(default_factory=list)
    by_device_role: list[StatBucket] = Field(default_factory=list)
    by_status: list[StatBucket] = Field(default_factory=list)
    by_online_status: list[StatBucket] = Field(default_factory=list)
    by_site: list[StatBucket] = Field(default_factory=list)
    by_region: list[StatBucket] = Field(default_factory=list)


class DashboardOverviewResponse(BaseModel):
    total_devices: int
    online_devices: int
    offline_devices: int
    unknown_devices: int
    online_rate: float
    in_use_devices: int
    maintenance_devices: int
    warranty_expiring_30d: int
    recent_changes_7d: int


class TrendPoint(BaseModel):
    date: str
    count: int


class DashboardChartsResponse(BaseModel):
    by_vendor: list[StatBucket]
    by_device_type: list[StatBucket]
    by_status: list[StatBucket]
    by_online_status: list[StatBucket]
    by_site: list[StatBucket]
    by_region: list[StatBucket]
    change_trend_7d: list[TrendPoint]
