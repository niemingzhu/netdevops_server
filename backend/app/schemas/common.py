from __future__ import annotations

from datetime import datetime, timezone
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

from app.core.logging import request_id_ctx

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    code: int = Field(default=200, description="业务状态码")
    message: str = Field(default="success", description="响应消息")
    data: T | None = Field(default=None, description="业务数据")
    request_id: str = Field(default_factory=lambda: request_id_ctx.get(), description="请求追踪 ID")
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc), description="UTC 时间戳"
    )


class PageResult(BaseModel, Generic[T]):
    items: list[T] = Field(default_factory=list, description="当前页数据")
    total: int = Field(default=0, ge=0, description="总记录数")
    page: int = Field(default=1, ge=1, description="当前页码")
    page_size: int = Field(default=20, ge=1, description="每页条数")


def ok(data: T | None = None, message: str = "success", code: int = 200) -> ApiResponse[T]:
    return ApiResponse(code=code, message=message, data=data)
