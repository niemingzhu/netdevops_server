from __future__ import annotations

import re
from dataclasses import dataclass, field


# 标准 RFC1213 MIB-2 & RFC4133 ENTITY-MIB 公共 OID
STANDARD_SYS_DESCR_OID = "1.3.6.1.2.1.1.1.0"
STANDARD_SYS_OBJECT_ID_OID = "1.3.6.1.2.1.1.2.0"
STANDARD_SYS_UPTIME_OID = "1.3.6.1.2.1.1.3.0"
STANDARD_SYS_NAME_OID = "1.3.6.1.2.1.1.5.0"

# ENTITY-MIB (entPhysicalTable) 常见索引 OID 前缀（部分设备需按表遍历首条 chassis 记录）
ENTITY_PHYSICAL_DESCR_PREFIX = "1.3.6.1.2.1.47.1.1.1.1.2"
ENTITY_PHYSICAL_HARDWARE_REV_PREFIX = "1.3.6.1.2.1.47.1.1.1.1.8"
ENTITY_PHYSICAL_SOFTWARE_REV_PREFIX = "1.3.6.1.2.1.47.1.1.1.1.10"
ENTITY_PHYSICAL_SERIAL_NUM_PREFIX = "1.3.6.1.2.1.47.1.1.1.1.11"
ENTITY_PHYSICAL_MODEL_NAME_PREFIX = "1.3.6.1.2.1.47.1.1.1.1.13"


@dataclass(frozen=True)
class VendorOIDProfile:
    """可扩展的多厂商 SNMP OID 配置档案（优先按厂商 + 型号/版本正则匹配）"""

    name: str
    vendor: str
    model_pattern: str | None = None
    software_pattern: str | None = None
    cpu_oids: tuple[str, ...] = ()
    memory_usage_oids: tuple[str, ...] = ()
    memory_used_oids: tuple[str, ...] = ()
    memory_total_oids: tuple[str, ...] = ()
    memory_free_oids: tuple[str, ...] = ()
    serial_oids: tuple[str, ...] = ()
    model_oids: tuple[str, ...] = ()
    software_oids: tuple[str, ...] = ()
    hardware_oids: tuple[str, ...] = ()
    priority: int = 100
    notes: str = field(default="")

    def matches(self, vendor: str | None, model: str | None, software: str | None) -> bool:
        if (vendor or "").strip().lower() != self.vendor.strip().lower():
            return False
        if self.model_pattern and not re.search(self.model_pattern, model or "", re.IGNORECASE):
            return False
        if self.software_pattern and not re.search(
            self.software_pattern, software or "", re.IGNORECASE
        ):
            return False
        return True


class OIDProfileRegistry:
    def __init__(self) -> None:
        self._profiles: list[VendorOIDProfile] = []

    def register(self, profile: VendorOIDProfile) -> None:
        self._profiles.append(profile)
        self._profiles.sort(key=lambda p: p.priority)

    def match(
        self,
        vendor: str | None,
        model: str | None = None,
        software: str | None = None,
    ) -> list[VendorOIDProfile]:
        matched = [p for p in self._profiles if p.matches(vendor, model, software)]
        if matched:
            return matched
        # 若未命中具体型号正则，回退同厂商通用 Profile
        return [
            p
            for p in self._profiles
            if p.vendor.lower() == (vendor or "").strip().lower()
            and p.model_pattern is None
            and p.software_pattern is None
        ]

    def list_all(self) -> list[VendorOIDProfile]:
        return list(self._profiles)


oid_registry = OIDProfileRegistry()
