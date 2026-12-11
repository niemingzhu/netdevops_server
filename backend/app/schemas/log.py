from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class OperationLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    request_id: str
    user_id: int | None = None
    username: str | None = None
    module: str
    action: str
    http_method: str
    request_path: str
    client_ip: str | None = None
    request_params: dict[str, Any] | None = None
    status_code: int
    is_success: bool
    error_message: str | None = None
    duration_ms: int
    created_at: datetime


class AssetChangeLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: int
    device_hostname: str
    device_ip: str
    change_type: str
    changed_fields: list[str] | None = None
    before_data: dict[str, Any] | None = None
    after_data: dict[str, Any] | None = None
    change_reason: str | None = None
    operator_id: int | None = None
    operator_name: str
    created_at: datetime
