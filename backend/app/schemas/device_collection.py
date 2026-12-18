from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo

from croniter import croniter
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CollectionMethodLiteral = Literal["auto", "netmiko_textfsm", "snmp_v2c", "snmp_v3"]
ScheduleTypeLiteral = Literal["interval", "daily", "cron"]


class SingleDeviceCollectionRequest(BaseModel):
    collection_method: CollectionMethodLiteral = Field(default="auto", description="采集协议")
    timeout_seconds: int = Field(default=60, ge=10, le=300, description="单台设备采集超时(秒)")
    retry_times: int = Field(default=1, ge=0, le=5, description="失败重试次数")


class BatchCollectionRequest(BaseModel):
    device_ids: list[int] = Field(..., min_length=1, max_length=500, description="待采集设备 ID 列表")
    collection_method: CollectionMethodLiteral = Field(default="auto")
    max_concurrency: int = Field(default=10, ge=1, le=50)
    timeout_seconds: int = Field(default=60, ge=10, le=300)
    retry_times: int = Field(default=1, ge=0, le=5)
    task_name: str | None = Field(default=None, max_length=128)


class AllCollectionRequest(BaseModel):
    collection_method: CollectionMethodLiteral = Field(default="auto")
    vendor: str | None = Field(default=None, max_length=32)
    device_type: str | None = Field(default=None, max_length=32)
    site_id: int | None = Field(default=None, ge=1)
    max_concurrency: int = Field(default=10, ge=1, le=50)
    timeout_seconds: int = Field(default=60, ge=10, le=300)
    retry_times: int = Field(default=1, ge=0, le=5)
    task_name: str | None = Field(default=None, max_length=128)


class CollectionJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: str
    task_name: str
    task_type: str
    collection_method: str
    scope_summary: str | None = None
    status: str
    total_count: int
    pending_count: int
    running_count: int
    success_count: int
    failed_count: int
    timeout_count: int = 0
    progress: float
    schedule_id: int | None = None
    created_by: int | None = None
    created_by_name: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    cancel_requested_at: datetime | None = None
    error_message: str | None = None
    created_at: datetime


class CollectionJobItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int
    device_id: int
    hostname: str
    management_ip: str
    collection_method: str
    status: str
    cpu_usage: float | None = None
    memory_usage: float | None = None
    cpu_metric_status: str | None = None
    memory_metric_status: str | None = None
    metric_scope: str | None = None
    online_status: str | None = None
    duration_ms: int
    error_type: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    heartbeat_at: datetime | None = None
    lease_expires_at: datetime | None = None
    attempt_count: int = 0
    max_attempts: int = 2
    worker_id: str | None = None
    collected_at: datetime | None = None


class DeviceMetricPoint(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: int
    cpu_usage: float | None = None
    memory_usage: float | None = None
    cpu_metric_status: str | None = None
    memory_metric_status: str | None = None
    metric_scope: str | None = None
    online_status: str
    collected_at: datetime
    collection_method: str
    collection_status: str


class CollectionOverviewResponse(BaseModel):
    total_devices: int
    online_devices: int
    offline_devices: int
    unknown_devices: int
    last_success_devices: int
    last_failed_devices: int
    never_collected_devices: int
    high_cpu_devices: int
    high_memory_devices: int
    running_jobs: int
    enabled_schedules: int
    cpu_warn_threshold: float
    cpu_critical_threshold: float
    mem_warn_threshold: float
    mem_critical_threshold: float


class DeviceScopeConfig(BaseModel):
    scope_type: Literal["all", "vendor", "device_type", "site", "device_ids"] = "all"
    vendor: str | None = None
    device_type: str | None = None
    site_id: int | None = None
    device_ids: list[int] | None = None

    @model_validator(mode="after")
    def validate_scope_fields(self) -> DeviceScopeConfig:
        if self.scope_type == "vendor" and not self.vendor:
            raise ValueError("按厂商范围采集时必须指定 vendor")
        if self.scope_type == "device_type" and not self.device_type:
            raise ValueError("按设备类型范围采集时必须指定 device_type")
        if self.scope_type == "site" and not self.site_id:
            raise ValueError("按站点范围采集时必须指定 site_id")
        if self.scope_type == "device_ids" and not self.device_ids:
            raise ValueError("按设备列表范围采集时必须提供至少一个 device_id")
        return self


class ScheduleCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="定时任务名称")
    description: str | None = Field(default=None, max_length=500)
    enabled: bool = Field(default=True)
    schedule_type: ScheduleTypeLiteral = Field(default="interval")
    cron_expression: str | None = Field(default=None, max_length=100)
    interval_seconds: int | None = Field(default=None, ge=60, le=604800)
    timezone: str = Field(default="Asia/Shanghai", max_length=64)
    collection_method: CollectionMethodLiteral = Field(default="auto")
    device_scope: DeviceScopeConfig = Field(default_factory=DeviceScopeConfig)
    max_concurrency: int = Field(default=10, ge=1, le=50)
    timeout_seconds: int = Field(default=60, ge=10, le=300)
    retry_times: int = Field(default=1, ge=0, le=5)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except Exception as exc:
            raise ValueError(f"无效的时区标识: {value}") from exc
        return value

    @model_validator(mode="after")
    def validate_schedule_expression(self) -> ScheduleCreateRequest:
        if self.schedule_type == "interval":
            if not self.interval_seconds or self.interval_seconds < 60:
                raise ValueError("周期调度 (interval) 必须提供 >= 60 秒的 interval_seconds")
        else:
            if not self.cron_expression or not croniter.is_valid(self.cron_expression.strip()):
                raise ValueError(f"无效的 Cron 表达式: {self.cron_expression}")
            self.cron_expression = self.cron_expression.strip()
        return self


class ScheduleUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    enabled: bool | None = None
    schedule_type: ScheduleTypeLiteral | None = None
    cron_expression: str | None = Field(default=None, max_length=100)
    interval_seconds: int | None = Field(default=None, ge=60, le=604800)
    timezone: str | None = Field(default=None, max_length=64)
    collection_method: CollectionMethodLiteral | None = None
    device_scope: DeviceScopeConfig | None = None
    max_concurrency: int | None = Field(default=None, ge=1, le=50)
    timeout_seconds: int | None = Field(default=None, ge=10, le=300)
    retry_times: int | None = Field(default=None, ge=0, le=5)

    @field_validator("timezone")
    @classmethod
    def validate_optional_tz(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            ZoneInfo(value)
        except Exception as exc:
            raise ValueError(f"无效的时区标识: {value}") from exc
        return value

    @field_validator("cron_expression")
    @classmethod
    def validate_optional_cron(cls, value: str | None) -> str | None:
        if value is None or value.strip() == "":
            return None
        cleaned = value.strip()
        if not croniter.is_valid(cleaned):
            raise ValueError(f"无效的 Cron 表达式: {value}")
        return cleaned


class ScheduleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None = None
    enabled: bool
    schedule_type: str
    cron_expression: str | None = None
    interval_seconds: int | None = None
    timezone: str
    collection_method: str
    device_scope: dict[str, Any]
    max_concurrency: int
    timeout_seconds: int
    retry_times: int
    last_run_at: datetime | None = None
    next_run_at: datetime | None = None
    last_job_id: int | None = None
    created_by: int | None = None
    created_by_name: str
    created_at: datetime
    updated_at: datetime
