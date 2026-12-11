from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class VendorDriverSpec:
    vendor: str
    netmiko_device_type: str
    ntc_platform: str
    version_commands: tuple[str, ...]
    cpu_commands: tuple[str, ...]
    memory_commands: tuple[str, ...]
    serial_commands: tuple[str, ...] = ()


# 默认多厂商驱动与候选采集命令映射（支持通过 register_vendor_driver 动态扩展）
_VENDOR_DRIVERS: dict[str, VendorDriverSpec] = {
    "huawei": VendorDriverSpec(
        vendor="Huawei",
        netmiko_device_type="huawei",
        ntc_platform="huawei_vrp",
        version_commands=("display version",),
        cpu_commands=("display cpu-usage",),
        memory_commands=("display memory-usage",),
        serial_commands=("display esn", "display device manuinfo"),
    ),
    "h3c": VendorDriverSpec(
        vendor="H3C",
        netmiko_device_type="hp_comware",
        ntc_platform="hp_comware",
        version_commands=("display version",),
        cpu_commands=("display cpu-usage",),
        memory_commands=("display memory",),
        serial_commands=("display device manuinfo",),
    ),
    "cisco": VendorDriverSpec(
        vendor="Cisco",
        netmiko_device_type="cisco_ios",
        ntc_platform="cisco_ios",
        version_commands=("show version",),
        cpu_commands=("show processes cpu",),
        memory_commands=("show processes memory", "show memory statistics"),
        serial_commands=(),
    ),
    "ruijie": VendorDriverSpec(
        vendor="Ruijie",
        netmiko_device_type="ruijie_os",
        ntc_platform="ruijie_os",
        version_commands=("show version",),
        cpu_commands=("show cpu",),
        memory_commands=("show memory",),
        serial_commands=(),
    ),
}

# automation_platform 别名到标准 Netmiko device_type 映射
PLATFORM_DEVICE_TYPE_MAP: dict[str, str] = {
    "huawei": "huawei",
    "huawei_vrp": "huawei",
    "huawei_vrpv8": "huawei_vrpv8",
    "h3c": "hp_comware",
    "hp_comware": "hp_comware",
    "cisco": "cisco_ios",
    "cisco_ios": "cisco_ios",
    "cisco_xe": "cisco_xe",
    "cisco_nxos": "cisco_nxos",
    "ruijie": "ruijie_os",
    "ruijie_os": "ruijie_os",
}


def register_vendor_driver(key: str, spec: VendorDriverSpec) -> None:
    _VENDOR_DRIVERS[key.strip().lower()] = spec


def get_vendor_driver(vendor: str | None, automation_platform: str | None = None) -> VendorDriverSpec:
    vendor_key = (vendor or "").strip().lower()
    spec = _VENDOR_DRIVERS.get(vendor_key)
    if spec:
        if automation_platform:
            mapped_dt = PLATFORM_DEVICE_TYPE_MAP.get(automation_platform.strip().lower())
            if mapped_dt and mapped_dt != spec.netmiko_device_type:
                return VendorDriverSpec(
                    vendor=spec.vendor,
                    netmiko_device_type=mapped_dt,
                    ntc_platform=spec.ntc_platform,
                    version_commands=spec.version_commands,
                    cpu_commands=spec.cpu_commands,
                    memory_commands=spec.memory_commands,
                    serial_commands=spec.serial_commands,
                )
        return spec

    # 回退：尝试通过 automation_platform 匹配
    if automation_platform:
        p_key = automation_platform.strip().lower()
        for prefix, drv in _VENDOR_DRIVERS.items():
            if p_key.startswith(prefix) or drv.netmiko_device_type == p_key:
                return drv

    # 未知厂商默认回退 Cisco IOS 风格命令集
    return VendorDriverSpec(
        vendor=vendor or "Other",
        netmiko_device_type=PLATFORM_DEVICE_TYPE_MAP.get(
            (automation_platform or "").strip().lower(), "cisco_ios"
        ),
        ntc_platform="cisco_ios",
        version_commands=("show version",),
        cpu_commands=("show processes cpu",),
        memory_commands=("show processes memory",),
        serial_commands=(),
    )
