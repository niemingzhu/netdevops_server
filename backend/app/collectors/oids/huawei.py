from __future__ import annotations

from app.collectors.oids.base import VendorOIDProfile, oid_registry

# Huawei VRP (HUAWEI-ENTITY-EXTENT-MIB: 1.3.6.1.4.1.2011.5.25.31.1.1.1.1)
# 注：不同槽位/框式设备可能使用不同 entPhysicalIndex，建议在具体现网型号验证后按 model_pattern 精细化注册
HUAWEI_DEFAULT_PROFILE = VendorOIDProfile(
    name="huawei_vrp_default",
    vendor="Huawei",
    cpu_oids=(
        "1.3.6.1.4.1.2011.5.25.31.1.1.1.1.5",  # hwEntityCpuUsage (表格前缀)
    ),
    memory_usage_oids=(
        "1.3.6.1.4.1.2011.5.25.31.1.1.1.1.7",  # hwEntityMemUsage (表格前缀, 百分比)
    ),
    serial_oids=(
        "1.3.6.1.2.1.47.1.1.1.1.11",  # entPhysicalSerialNum
    ),
    model_oids=(
        "1.3.6.1.2.1.47.1.1.1.1.13",  # entPhysicalModelName
    ),
    software_oids=(
        "1.3.6.1.2.1.47.1.1.1.1.10",  # entPhysicalSoftwareRev
    ),
    hardware_oids=(
        "1.3.6.1.2.1.47.1.1.1.1.8",  # entPhysicalHardwareRev
    ),
    priority=100,
    notes="Huawei VRP 通用 HUAWEI-ENTITY-EXTENT-MIB + ENTITY-MIB，框式设备多主控板需结合实机索引验证",
)

oid_registry.register(HUAWEI_DEFAULT_PROFILE)
