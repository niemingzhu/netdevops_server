from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ImportRowError(BaseModel):
    row: int = Field(..., description="Excel 行号（含表头，从 2 开始）")
    hostname: str | None = Field(default=None, description="设备名称")
    management_ip: str | None = Field(default=None, description="管理 IP")
    field: str = Field(..., description="出错字段")
    error_type: Literal["validation", "file_duplicate", "db_duplicate"] = Field(
        ..., description="错误类型"
    )
    message: str = Field(..., description="具体错误原因")


class ImportPreviewResponse(BaseModel):
    task_no: str = Field(..., description="预检任务编号，用于后续确认导入或下载错误报告")
    file_name: str
    total_rows: int
    valid_rows: int
    duplicate_rows: int = Field(..., description="与数据库已有资产冲突的行数")
    invalid_rows: int = Field(..., description="格式校验失败或文件内部重复的行数")
    can_confirm: bool = Field(..., description="是否允许继续确认导入")
    errors: list[ImportRowError] = Field(default_factory=list)
    preview_items: list[dict[str, Any]] = Field(
        default_factory=list, description="前 20 条合法数据预览"
    )


class ImportConfirmRequest(BaseModel):
    task_no: str = Field(..., min_length=6, max_length=64, description="预检生成的任务编号")
    duplicate_strategy: Literal["skip", "update", "reject"] = Field(
        default="reject",
        description="重复数据处理策略: skip(跳过重复) / update(更新已有) / reject(整批拒绝)",
    )
    change_reason: str | None = Field(default=None, max_length=255, description="导入变更说明")


class ImportConfirmResponse(BaseModel):
    task_no: str
    status: str
    import_mode: str
    total_rows: int
    created_rows: int
    updated_rows: int
    skipped_rows: int
    failed_rows: int
    has_error_report: bool
    errors: list[ImportRowError] = Field(default_factory=list)


class ImportTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_no: str
    file_name: str
    file_size: int
    import_mode: str
    status: str
    total_rows: int
    success_rows: int
    failed_rows: int
    error_details: list[dict[str, Any]] | None = None
    operator_id: int | None = None
    operator_name: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime


class DeviceExportRequest(BaseModel):
    keyword: str | None = None
    hostname: str | None = None
    management_ip: str | None = None
    vendor: str | None = None
    model: str | None = None
    device_type: str | None = None
    device_role: str | None = None
    site: str | None = None
    site_id: int | None = None
    region: str | None = None
    department: str | None = None
    department_id: int | None = None
    status: str | None = None
    online_status: str | None = None
    responsible_person: str | None = None
    created_from: datetime | None = None
    created_to: datetime | None = None
