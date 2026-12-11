from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, BigIntPK, JSONType, SoftDeleteMixin, TimestampMixin

if TYPE_CHECKING:
    from app.models.credential import DeviceCredential
    from app.models.organization import Department, Site


class NetworkDevice(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "network_devices"
    __table_args__ = (
        CheckConstraint("management_port >= 1 AND management_port <= 65535", name="mgmt_port_range"),
        CheckConstraint("cpu_usage IS NULL OR (cpu_usage >= 0 AND cpu_usage <= 100)", name="cpu_usage_range"),
        CheckConstraint("memory_usage IS NULL OR (memory_usage >= 0 AND memory_usage <= 100)", name="memory_usage_range"),
        Index(
            "uq_network_devices_hostname_active",
            "hostname",
            unique=True,
            postgresql_where=text("is_deleted = false"),
            sqlite_where=text("is_deleted = 0"),
        ),
        Index(
            "uq_network_devices_mgmt_ip_active",
            "management_ip",
            unique=True,
            postgresql_where=text("is_deleted = false"),
            sqlite_where=text("is_deleted = 0"),
        ),
        Index(
            "uq_network_devices_sn_active",
            "serial_number",
            unique=True,
            postgresql_where=text("serial_number IS NOT NULL AND is_deleted = false"),
            sqlite_where=text("serial_number IS NOT NULL AND is_deleted = 0"),
        ),
        Index("ix_network_devices_filter_main", "is_deleted", "vendor", "device_type", "status"),
        Index("ix_network_devices_location", "is_deleted", "site_id", "building", "room"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    hostname: Mapped[str] = mapped_column(String(128), nullable=False, comment="设备名称")
    management_ip: Mapped[str] = mapped_column(String(45), nullable=False, comment="管理 IP")

    vendor: Mapped[str] = mapped_column(String(32), nullable=False, index=True, comment="设备厂商")
    model: Mapped[str] = mapped_column(String(100), nullable=False, index=True, comment="设备型号")
    device_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True, comment="设备类型")
    device_role: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True, comment="设备角色")

    site_id: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("sites.id", ondelete="SET NULL"), nullable=True, index=True
    )
    site: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    region: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    building: Mapped[str | None] = mapped_column(String(64), nullable=True)
    room: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rack: Mapped[str | None] = mapped_column(String(32), nullable=True)
    rack_position: Mapped[str | None] = mapped_column(String(32), nullable=True)

    serial_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    software_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    hardware_version: Mapped[str | None] = mapped_column(String(128), nullable=True)

    management_protocol: Mapped[str] = mapped_column(
        String(32), nullable=False, default="SSH", server_default="SSH"
    )
    management_port: Mapped[int] = mapped_column(
        Integer, nullable=False, default=22, server_default="22"
    )
    automation_platform: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    credential_id: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("device_credentials.id", ondelete="SET NULL"), nullable=True, index=True
    )

    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="in_use", server_default="in_use", index=True
    )
    online_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unknown", server_default="unknown", index=True
    )
    cpu_usage: Mapped[float | None] = mapped_column(Float, nullable=True, comment="CPU 使用率百分比 (0-100)")
    memory_usage: Mapped[float | None] = mapped_column(Float, nullable=True, comment="内存使用率百分比 (0-100)")
    last_collection_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True, comment="最近一次成功采集时间"
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="最近一次确认在线时间"
    )
    collection_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="never",
        server_default="never",
        index=True,
        comment="最近采集状态: success/failed/partial/never",
    )
    collection_error: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="最近采集失败原因"
    )
    collection_method: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="auto",
        server_default="auto",
        comment="采集协议偏好: auto/netmiko_textfsm/snmp_v2c/snmp_v3",
    )
    field_sources: Mapped[dict[str, str]] = mapped_column(
        JSONType,
        nullable=False,
        default=dict,
        server_default="{}",
        comment="资产字段来源标识 (manual/auto)",
    )
    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    warranty_expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)

    responsible_person: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    department_id: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    department: Mapped[str | None] = mapped_column(String(64), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    extra_data: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict, server_default="{}"
    )

    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)

    site_ref: Mapped[Site | None] = relationship("Site", lazy="joined")
    department_ref: Mapped[Department | None] = relationship("Department", lazy="joined")
    credential_ref: Mapped[DeviceCredential | None] = relationship("DeviceCredential", lazy="select")
