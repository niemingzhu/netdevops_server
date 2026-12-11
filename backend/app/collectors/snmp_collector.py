from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from pysnmp.hlapi.v3arch.asyncio import (
    CommunityData,
    ContextData,
    ObjectIdentity,
    ObjectType,
    SnmpEngine,
    UdpTransportTarget,
    UsmUserData,
    get_cmd,
    next_cmd,
    usmAesCfb128Protocol,
    usmDESPrivProtocol,
    usmHMACMD5AuthProtocol,
    usmHMACSHAAuthProtocol,
    usmNoAuthProtocol,
    usmNoPrivProtocol,
)

from app.collectors.base import (
    BaseCollector,
    CollectionAuthError,
    CollectionConfigError,
    CollectionConnectionError,
    CollectionResult,
    CollectionTimeoutError,
    CollectorTarget,
    compute_memory_usage,
    normalize_percentage,
)
from app.collectors.oids import (
    STANDARD_SYS_DESCR_OID,
    STANDARD_SYS_NAME_OID,
    STANDARD_SYS_OBJECT_ID_OID,
    oid_registry,
)

logger = logging.getLogger("netops.collectors.snmp")

AUTH_PROTO_MAP = {
    "MD5": usmHMACMD5AuthProtocol,
    "SHA": usmHMACSHAAuthProtocol,
    "NONE": usmNoAuthProtocol,
}

PRIV_PROTO_MAP = {
    "DES": usmDESPrivProtocol,
    "AES": usmAesCfb128Protocol,
    "AES128": usmAesCfb128Protocol,
    "NONE": usmNoPrivProtocol,
}


class SnmpCollector(BaseCollector):
    """基于 PySNMP 7.x 的 SNMP v2c / v3 异步采集器（支持可扩展厂商 OID Profile 与部分成功容错）"""

    method_name = "snmp_v2c"

    def _build_auth_data(self, target: CollectorTarget) -> tuple[Any, str]:
        creds = target.credentials
        if not creds:
            raise CollectionConfigError("设备未绑定可用的 SNMP 加密凭据模板")

        use_v3 = target.collection_method == "snmp_v3" or creds.auth_type == "snmp_v3"
        if use_v3:
            v3 = creds.snmp_v3_auth or {}
            username = v3.get("username") or creds.username
            if not username:
                raise CollectionConfigError("SNMPv3 凭据缺少安全用户名 (username)")
            auth_proto = AUTH_PROTO_MAP.get(str(v3.get("auth_protocol", "SHA")).upper(), usmHMACSHAAuthProtocol)
            priv_proto = PRIV_PROTO_MAP.get(str(v3.get("priv_protocol", "AES")).upper(), usmAesCfb128Protocol)
            auth_key = v3.get("auth_key") or None
            priv_key = v3.get("priv_key") or None
            if not auth_key:
                auth_proto = usmNoAuthProtocol
            if not priv_key:
                priv_proto = usmNoPrivProtocol
            return (
                UsmUserData(
                    userName=str(username),
                    authKey=auth_key,
                    privKey=priv_key,
                    authProtocol=auth_proto,
                    privProtocol=priv_proto,
                ),
                "snmp_v3",
            )

        if not creds.snmp_community:
            raise CollectionConfigError("SNMPv2c 凭据模板缺少团体字 (Community)")
        return CommunityData(creds.snmp_community, mpModel=1), "snmp_v2c"

    async def _snmp_get_many(
        self,
        engine: SnmpEngine,
        auth_data: Any,
        transport: UdpTransportTarget,
        oids: list[str],
    ) -> dict[str, str]:
        if not oids:
            return {}
        obj_types = [ObjectType(ObjectIdentity(oid)) for oid in oids]
        error_indication, error_status, _error_index, var_binds = await get_cmd(
            engine, auth_data, transport, ContextData(), *obj_types
        )
        if error_indication:
            err_str = str(error_indication).lower()
            if "timeout" in err_str or "no snmp response" in err_str:
                raise CollectionTimeoutError(f"SNMP 请求超时: {error_indication}")
            if "usm" in err_str or "auth" in err_str or "unknown user" in err_str:
                raise CollectionAuthError(f"SNMP 认证失败: {error_indication}")
            raise CollectionConnectionError(f"SNMP 通信失败: {error_indication}")
        if error_status:
            return {}

        result: dict[str, str] = {}
        for oid_obj, val_obj in var_binds:
            val_str = val_obj.prettyPrint()
            if val_str and "No Such" not in val_str:
                result[str(oid_obj)] = val_str.strip()
        return result

    async def _snmp_walk_first_value(
        self,
        engine: SnmpEngine,
        auth_data: Any,
        transport: UdpTransportTarget,
        oid_prefix: str,
        *,
        numeric_only: bool = False,
        max_rows: int = 16,
    ) -> str | None:
        """沿指定 OID 前缀执行轻量 GETNEXT 遍历，返回第一个非空合法值（支持单值或表列）"""
        current_oid = oid_prefix
        for _ in range(max_rows):
            error_indication, error_status, _error_index, var_binds = await next_cmd(
                engine,
                auth_data,
                transport,
                ContextData(),
                ObjectType(ObjectIdentity(current_oid)),
                lexicographicMode=False,
            )
            if error_indication or error_status or not var_binds:
                break
            oid_obj, val_obj = var_binds[0]
            oid_str = str(oid_obj)
            if not oid_str.startswith(oid_prefix):
                break
            current_oid = oid_str
            val_str = val_obj.prettyPrint().strip()
            if not val_str or "No Such" in val_str:
                continue
            if numeric_only:
                try:
                    num = float(val_str)
                    if num > 0:
                        return val_str
                except ValueError:
                    continue
            else:
                return val_str
        return None

    async def _collect_async(self, target: CollectorTarget) -> CollectionResult:
        auth_data, actual_method = self._build_auth_data(target)
        snmp_port = target.management_port if target.management_protocol.upper() == "SNMP" else 161
        engine = SnmpEngine()
        try:
            transport = await UdpTransportTarget.create(
                (target.management_ip, snmp_port),
                timeout=max(2, target.connect_timeout),
                retries=max(0, target.retry_times),
            )

            # 1. 先探测标准 MIB-2 基础信息，确认设备在线与 SNMP 可达
            sys_info = await self._snmp_get_many(
                engine,
                auth_data,
                transport,
                [STANDARD_SYS_DESCR_OID, STANDARD_SYS_OBJECT_ID_OID, STANDARD_SYS_NAME_OID],
            )
            if not sys_info:
                raise CollectionConnectionError(f"SNMP 未返回有效 sysDescr/sysName: {target.management_ip}")

            # 2. 匹配厂商 OID Profile
            profiles = oid_registry.match(target.vendor, target.model, target.software_version)
            profile = profiles[0] if profiles else None

            cpu_usage: float | None = None
            memory_usage: float | None = None
            serial_number: str | None = None
            model: str | None = None
            software_version: str | None = None
            hardware_version: str | None = None
            warnings: list[str] = []

            if profile:
                # CPU 指标（支持多个候选 OID 容错）
                for oid in profile.cpu_oids:
                    raw = await self._snmp_walk_first_value(engine, auth_data, transport, oid, numeric_only=True)
                    pct = normalize_percentage(raw)
                    if pct is not None:
                        cpu_usage = pct
                        break
                if cpu_usage is None and profile.cpu_oids:
                    warnings.append("SNMP 未采集到有效 CPU OID 指标")

                # 内存指标：优先直接百分比 OID，其次 used/total 或 used/free 计算
                for oid in profile.memory_usage_oids:
                    raw = await self._snmp_walk_first_value(engine, auth_data, transport, oid, numeric_only=True)
                    pct = normalize_percentage(raw)
                    if pct is not None:
                        memory_usage = pct
                        break

                if memory_usage is None and profile.memory_used_oids:
                    used_raw = None
                    total_raw = None
                    free_raw = None
                    for oid in profile.memory_used_oids:
                        used_raw = await self._snmp_walk_first_value(engine, auth_data, transport, oid, numeric_only=True)
                        if used_raw:
                            break
                    for oid in profile.memory_total_oids:
                        total_raw = await self._snmp_walk_first_value(engine, auth_data, transport, oid, numeric_only=True)
                        if total_raw:
                            break
                    if total_raw is None:
                        for oid in profile.memory_free_oids:
                            free_raw = await self._snmp_walk_first_value(engine, auth_data, transport, oid, numeric_only=True)
                            if free_raw:
                                break
                    if used_raw and total_raw:
                        memory_usage = compute_memory_usage(used=used_raw, total=total_raw)
                    elif used_raw and free_raw:
                        try:
                            tot = float(used_raw) + float(free_raw)
                            memory_usage = compute_memory_usage(used=used_raw, total=tot)
                        except ValueError:
                            memory_usage = None
                if memory_usage is None:
                    warnings.append("SNMP 未采集到有效内存 OID 指标")

                # ENTITY-MIB 资产字段（单项不支持不阻塞其他字段）
                for oid in profile.serial_oids:
                    val = await self._snmp_walk_first_value(engine, auth_data, transport, oid)
                    if val:
                        serial_number = val
                        break
                for oid in profile.model_oids:
                    val = await self._snmp_walk_first_value(engine, auth_data, transport, oid)
                    if val:
                        model = val
                        break
                for oid in profile.software_oids:
                    val = await self._snmp_walk_first_value(engine, auth_data, transport, oid)
                    if val:
                        software_version = val
                        break
                for oid in profile.hardware_oids:
                    val = await self._snmp_walk_first_value(engine, auth_data, transport, oid)
                    if val:
                        hardware_version = val
                        break
            else:
                warnings.append(f"未找到厂商 '{target.vendor}' 的 SNMP OID Profile，仅完成在线探测")

            if cpu_usage is not None and memory_usage is not None:
                c_status = "success"
            elif any((cpu_usage is not None, memory_usage is not None, model, serial_number, software_version)):
                c_status = "partial"
            else:
                c_status = "partial"

            return CollectionResult(
                online_status="online",
                collection_status=c_status,
                collection_method=actual_method,
                model=model,
                software_version=software_version,
                serial_number=serial_number,
                hardware_version=hardware_version,
                cpu_usage=cpu_usage,
                memory_usage=memory_usage,
                collected_at=datetime.now(timezone.utc),
                error_message="; ".join(warnings) if warnings and c_status != "success" else None,
                warnings=warnings,
            )
        finally:
            engine.close_dispatcher()

    def collect(self, target: CollectorTarget) -> CollectionResult:
        return asyncio.run(self._collect_async(target))
