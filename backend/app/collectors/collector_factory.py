from __future__ import annotations

from app.collectors.base import BaseCollector, CollectionConfigError, CollectorTarget
from app.collectors.netmiko_collector import NetmikoCollector
from app.collectors.snmp_collector import SnmpCollector


class CollectorFactory:
    """根据采集方式、设备管理协议与加密凭据类型选择最合适的采集驱动"""

    _netmiko = NetmikoCollector()
    _snmp = SnmpCollector()

    @classmethod
    def resolve(cls, target: CollectorTarget) -> tuple[BaseCollector, str]:
        method = (target.collection_method or "auto").strip().lower()
        creds = target.credentials

        if method == "netmiko_textfsm":
            return cls._netmiko, "netmiko_textfsm"
        if method in ("snmp_v2c", "snmp_v3"):
            return cls._snmp, method

        # auto 模式：优先依据关联加密凭据类型，其次依据设备管理协议
        if creds:
            auth_type = (creds.auth_type or "").lower()
            if auth_type in ("ssh_password", "ssh_key", "netconf"):
                return cls._netmiko, "netmiko_textfsm"
            if auth_type == "snmp_v2c":
                return cls._snmp, "snmp_v2c"
            if auth_type == "snmp_v3":
                return cls._snmp, "snmp_v3"

        proto = (target.management_protocol or "SSH").upper()
        if proto == "SNMP":
            return cls._snmp, "snmp_v2c"
        if proto in ("SSH", "NETCONF"):
            return cls._netmiko, "netmiko_textfsm"

        raise CollectionConfigError(f"不支持的采集协议配置: method={method}, protocol={proto}")
