from __future__ import annotations

from app.collectors.oids.base import VendorOIDProfile, oid_registry

# Ruijie RGOS (RUIJIE-CPU-MIB / RUIJIE-MEMORY-MIB: 1.3.6.1.4.1.4881.1.1.10.2.36 / .35)
RUIJIE_DEFAULT_PROFILE = VendorOIDProfile(
    name="ruijie_rgos_default",
    vendor="Ruijie",
    cpu_oids=(
        "1.3.6.1.4.1.4881.1.1.10.2.36.1.1.2",  # ruijieCPUUtilization5Min
        "1.3.6.1.4.1.4881.1.1.10.2.36.1.1.1",  # ruijieCPUUtilization1Min
    ),
    memory_usage_oids=(
        "1.3.6.1.4.1.4881.1.1.10.2.35.1.1.1.3",  # ruijieMemoryPoolCurrentUtilization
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
    notes="Ruijie RGOS 10/11/12 通用 OID Profile；不同系列交换机/无线控制器需按实机 MIB 验证",
)

oid_registry.register(RUIJIE_DEFAULT_PROFILE)
