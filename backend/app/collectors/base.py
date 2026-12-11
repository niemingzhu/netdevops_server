from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


class CollectionError(Exception):
    """设备采集统一异常基类（严禁在消息中携带任何明文密码或 Community）"""

    error_type: str = "collection_error"

    def __init__(self, message: str, error_type: str | None = None) -> None:
        if error_type:
            self.error_type = error_type
        super().__init__(message)


class CollectionAuthError(CollectionError):
    error_type = "auth_failed"


class CollectionTimeoutError(CollectionError):
    error_type = "timeout"


class CollectionConnectionError(CollectionError):
    error_type = "connection_failed"


class CollectionParseError(CollectionError):
    error_type = "parse_failed"


class CollectionConfigError(CollectionError):
    error_type = "config_invalid"


def normalize_percentage(value: Any) -> float | None:
    """将采集值规范化为 0.0~100.0 之间的两位小数百分比；非法值返回 None"""
    if value is None or value == "":
        return None
    try:
        cleaned = str(value).strip().rstrip("%").strip()
        num = float(cleaned)
    except (TypeError, ValueError):
        return None
    if num < 0.0 or num > 100.0:
        return None
    return round(num, 2)


def compute_memory_usage(
    used: float | int | str | None,
    total: float | int | str | None,
    free: float | int | str | None = None,
) -> float | None:
    """根据已用/空闲与总内存计算内存使用率（处理总量为 0 或字段缺失）"""
    try:
        total_val = float(total) if total is not None and str(total).strip() != "" else None
    except (TypeError, ValueError):
        return None
    if total_val is None or total_val <= 0:
        return None

    used_val: float | None = None
    if used is not None and str(used).strip() != "":
        try:
            used_val = float(used)
        except (TypeError, ValueError):
            used_val = None
    elif free is not None and str(free).strip() != "":
        try:
            free_val = float(free)
            used_val = total_val - free_val
        except (TypeError, ValueError):
            used_val = None

    if used_val is None or used_val < 0:
        return None
    pct = (used_val / total_val) * 100.0
    return normalize_percentage(pct)


@dataclass
class DecryptedCredentials:
    """仅存在于 Worker 内存中的解密后凭据对象，禁止序列化或写入日志"""

    auth_type: str
    username: str | None = None
    password: str | None = None
    enable_secret: str | None = None
    ssh_private_key: str | None = None
    snmp_community: str | None = None
    snmp_v3_auth: dict[str, Any] | None = None

    def __repr__(self) -> str:
        return f"DecryptedCredentials(auth_type={self.auth_type!r}, username={self.username!r}, secrets='***')"


@dataclass
class CollectorTarget:
    device_id: int
    hostname: str
    management_ip: str
    vendor: str
    management_protocol: str
    management_port: int
    automation_platform: str | None
    model: str | None
    software_version: str | None
    collection_method: str
    credentials: DecryptedCredentials | None = None
    connect_timeout: int = 10
    read_timeout: int = 20
    device_timeout: int = 60
    retry_times: int = 1


@dataclass
class CollectionResult:
    """统一标准化采集结果模型"""

    online_status: str = "unknown"  # online / offline / unknown
    collection_status: str = "failed"  # success / partial / failed
    collection_method: str = "auto"
    model: str | None = None
    software_version: str | None = None
    serial_number: str | None = None
    hardware_version: str | None = None
    cpu_usage: float | None = None
    memory_usage: float | None = None
    collected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    error_type: str | None = None
    error_message: str | None = None
    warnings: list[str] = field(default_factory=list)

    def to_standard_dict(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "software_version": self.software_version,
            "serial_number": self.serial_number,
            "hardware_version": self.hardware_version,
            "cpu_usage": self.cpu_usage,
            "memory_usage": self.memory_usage,
            "online_status": self.online_status,
            "collected_at": self.collected_at.isoformat(),
        }


class BaseCollector(ABC):
    method_name: str = "base"

    @abstractmethod
    def collect(self, target: CollectorTarget) -> CollectionResult:
        """执行单台设备采集并返回标准化 CollectionResult"""
        raise NotImplementedError
