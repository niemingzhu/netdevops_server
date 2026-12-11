from __future__ import annotations

from app.collectors.oids.base import VendorOIDProfile, oid_registry

# Cisco IOS / IOS-XE (CISCO-PROCESS-MIB + CISCO-MEMORY-POOL-MIB)
CISCO_DEFAULT_PROFILE = VendorOIDProfile(
    name="cisco_ios_default",
    vendor="Cisco",
    cpu_oids=(
        "1.3.6.1.4.1.9.9.109.1.1.1.1.8",  # cpmCPUTotal5minRev (优先)
        "1.3.6.1.4.1.9.9.109.1.1.1.1.7",  # cpmCPUTotal1minRev
    ),
    memory_used_oids=(
        "1.3.6.1.4.1.9.9.48.1.1.1.5",  # ciscoMemoryPoolUsed
    ),
    memory_free_oids=(
        "1.3.6.1.4.1.9.9.48.1.1.1.6",  # ciscoMemoryPoolFree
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
    notes="Cisco IOS/IOS-XE 通用 CISCO-PROCESS-MIB 与 CISCO-MEMORY-POOL-MIB；NX-OS/ASA 需额外注册专用 Profile",
)

oid_registry.register(CISCO_DEFAULT_PROFILE)
