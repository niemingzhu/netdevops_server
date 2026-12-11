from __future__ import annotations

from app.collectors.oids.base import VendorOIDProfile, oid_registry

# H3C Comware (HH3C-ENTITY-EXT-MIB: 1.3.6.1.4.1.25506.2.6.1.1.1.1)
H3C_DEFAULT_PROFILE = VendorOIDProfile(
    name="h3c_comware_default",
    vendor="H3C",
    cpu_oids=(
        "1.3.6.1.4.1.25506.2.6.1.1.1.1.6",  # hh3cEntityExtCpuUsage (百分比)
    ),
    memory_usage_oids=(
        "1.3.6.1.4.1.25506.2.6.1.1.1.1.8",  # hh3cEntityExtMemUsage (百分比)
    ),
    serial_oids=(
        "1.3.6.1.2.1.47.1.1.1.1.11",
    ),
    model_oids=(
        "1.3.6.1.2.1.47.1.1.1.1.13",
    ),
    software_oids=(
        "1.3.6.1.2.1.47.1.1.1.1.10",
    ),
    hardware_oids=(
        "1.3.6.1.2.1.47.1.1.1.1.8",
    ),
    priority=100,
    notes="H3C Comware V5/V7 通用 HH3C-ENTITY-EXT-MIB，IRF 堆叠设备多成员索引需按实机验证",
)

oid_registry.register(H3C_DEFAULT_PROFILE)
