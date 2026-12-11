from __future__ import annotations

import logging
import tempfile
import os
from datetime import datetime, timezone
from typing import Any

from netmiko import ConnectHandler
from netmiko.exceptions import (
    NetmikoAuthenticationException,
    NetmikoTimeoutException,
    ReadTimeout,
)

from app.collectors.base import (
    BaseCollector,
    CollectionAuthError,
    CollectionConfigError,
    CollectionConnectionError,
    CollectionResult,
    CollectionTimeoutError,
    CollectorTarget,
)
from app.collectors.parsers import get_vendor_parser
from app.collectors.parsers.base_parser import is_cli_command_error
from app.collectors.registry import get_vendor_driver

logger = logging.getLogger("netops.collectors.netmiko")


class NetmikoCollector(BaseCollector):
    """基于 Netmiko + TextFSM (ntc-templates + 自定义模板) 的 SSH 设备采集器"""

    method_name = "netmiko_textfsm"

    def _build_conn_params(self, target: CollectorTarget) -> tuple[dict[str, Any], str | None]:
        creds = target.credentials
        if not creds:
            raise CollectionConfigError("设备未绑定可用的 SSH 加密凭据模板")
        if not creds.username:
            raise CollectionConfigError("SSH 凭据模板缺少登录用户名")

        driver = get_vendor_driver(target.vendor, target.automation_platform)
        params: dict[str, Any] = {
            "device_type": driver.netmiko_device_type,
            "host": target.management_ip,
            "port": target.management_port or 22,
            "username": creds.username,
            "conn_timeout": target.connect_timeout,
            "banner_timeout": max(target.connect_timeout, 15),
            "auth_timeout": max(target.connect_timeout, 15),
            "read_timeout_override": target.read_timeout,
            "session_timeout": target.device_timeout,
            "fast_cli": False,
        }

        temp_key_path: str | None = None
        if creds.auth_type == "ssh_key" and creds.ssh_private_key:
            fd, temp_key_path = tempfile.mkstemp(prefix="netops_key_", suffix=".pem")
            try:
                os.chmod(temp_key_path, 0o600)
            except OSError:
                pass
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(creds.ssh_private_key)
            params["use_keys"] = True
            params["key_file"] = temp_key_path
            if creds.password:
                params["passphrase"] = creds.password
        else:
            if not creds.password:
                raise CollectionConfigError("SSH 凭据模板缺少登录密码")
            params["password"] = creds.password

        if creds.enable_secret:
            params["secret"] = creds.enable_secret

        return params, temp_key_path

    def _exec_commands_first_valid(
        self,
        conn: Any,
        commands: tuple[str, ...],
        read_timeout: int,
    ) -> tuple[str | None, str | None]:
        """依次执行候选命令，返回第一条非错误输出及其命令名"""
        for cmd in commands:
            try:
                output = conn.send_command(cmd, read_timeout=read_timeout)
                if output and output.strip() and not is_cli_command_error(output):
                    return cmd, output
            except ReadTimeout:
                logger.warning("命令 '%s' 执行读取超时", cmd)
            except Exception as exc:
                logger.debug("命令 '%s' 执行失败: %s", cmd, type(exc).__name__)
        return None, None

    def collect(self, target: CollectorTarget) -> CollectionResult:
        driver = get_vendor_driver(target.vendor, target.automation_platform)
        parser = get_vendor_parser(target.vendor)
        params, temp_key_path = self._build_conn_params(target)

        conn: Any = None
        warnings: list[str] = []
        try:
            conn = ConnectHandler(**params)
            if params.get("secret"):
                try:
                    conn.enable()
                except Exception:
                    warnings.append("进入特权模式失败，继续以当前权限采集")

            # 已成功建立 SSH 会话 -> 确认设备在线
            model: str | None = None
            software_version: str | None = None
            serial_number: str | None = None
            hardware_version: str | None = None
            cpu_usage: float | None = None
            memory_usage: float | None = None

            ver_cmd, ver_out = self._exec_commands_first_valid(
                conn, driver.version_commands, target.read_timeout
            )
            if ver_out and ver_cmd:
                parsed_ver = parser.parse_version(ver_out, command=ver_cmd)
                model = parsed_ver.get("model")
                software_version = parsed_ver.get("software_version")
                serial_number = parsed_ver.get("serial_number")
                hardware_version = parsed_ver.get("hardware_version")
            else:
                warnings.append("版本信息命令未返回有效输出")

            if not serial_number and driver.serial_commands:
                sn_cmd, sn_out = self._exec_commands_first_valid(
                    conn, driver.serial_commands, target.read_timeout
                )
                if sn_out and sn_cmd:
                    serial_number = parser.parse_serial(sn_out, command=sn_cmd)

            cpu_cmd, cpu_out = self._exec_commands_first_valid(
                conn, driver.cpu_commands, target.read_timeout
            )
            if cpu_out and cpu_cmd:
                cpu_usage = parser.parse_cpu(cpu_out, command=cpu_cmd)
                if cpu_usage is None:
                    warnings.append("CPU 输出解析失败或超出 0~100 范围")
            else:
                warnings.append("CPU 采集命令不支持或无输出")

            mem_cmd, mem_out = self._exec_commands_first_valid(
                conn, driver.memory_commands, target.read_timeout
            )
            if mem_out and mem_cmd:
                memory_usage = parser.parse_memory(mem_out, command=mem_cmd)
                if memory_usage is None:
                    warnings.append("内存输出解析失败或总内存为 0")
            else:
                warnings.append("内存采集命令不支持或无输出")

            has_metrics = cpu_usage is not None or memory_usage is not None
            has_asset = any((model, software_version, serial_number, hardware_version))
            if cpu_usage is not None and memory_usage is not None:
                c_status = "success"
            elif has_metrics or has_asset:
                c_status = "partial"
            else:
                c_status = "failed"

            return CollectionResult(
                online_status="online",
                collection_status=c_status,
                collection_method=self.method_name,
                model=model,
                software_version=software_version,
                serial_number=serial_number,
                hardware_version=hardware_version,
                cpu_usage=cpu_usage,
                memory_usage=memory_usage,
                collected_at=datetime.now(timezone.utc),
                error_type="parse_failed" if c_status == "failed" else None,
                error_message="; ".join(warnings) if warnings and c_status != "success" else None,
                warnings=warnings,
            )

        except NetmikoAuthenticationException as exc:
            # 认证失败不能直接认定设备离线，设为 unknown
            raise CollectionAuthError(f"SSH 认证失败（请检查凭据模板）: {target.management_ip}") from exc
        except (NetmikoTimeoutException, TimeoutError) as exc:
            raise CollectionTimeoutError(f"SSH 连接超时 ({target.connect_timeout}s): {target.management_ip}") from exc
        except (CollectionConfigError, CollectionAuthError, CollectionTimeoutError):
            raise
        except Exception as exc:
            raise CollectionConnectionError(
                f"SSH 连接异常 ({type(exc).__name__}): {target.management_ip}"
            ) from exc
        finally:
            if conn is not None:
                try:
                    conn.disconnect()
                except Exception:
                    pass
            if temp_key_path and os.path.exists(temp_key_path):
                try:
                    os.unlink(temp_key_path)
                except OSError:
                    pass
