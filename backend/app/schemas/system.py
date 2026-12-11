from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# ---------------- Dictionary ----------------
class DictionaryCreate(BaseModel):
    dict_type: str = Field(..., min_length=1, max_length=64, description="字典分类编码")
    dict_code: str = Field(..., min_length=1, max_length=64, description="字典项编码")
    dict_label: str = Field(..., min_length=1, max_length=100, description="字典项显示名称")
    tag_color: str | None = Field(default=None, max_length=32)
    extra_meta: dict[str, Any] | None = None
    sort_order: int = Field(default=0, ge=0)
    is_default: bool = False
    is_active: bool = True
    description: str | None = Field(default=None, max_length=255)


class DictionaryUpdate(BaseModel):
    dict_label: str | None = Field(default=None, min_length=1, max_length=100)
    tag_color: str | None = Field(default=None, max_length=32)
    extra_meta: dict[str, Any] | None = None
    sort_order: int | None = Field(default=None, ge=0)
    is_default: bool | None = None
    is_active: bool | None = None
    description: str | None = Field(default=None, max_length=255)


class DictionaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    dict_type: str
    dict_code: str
    dict_label: str
    tag_color: str | None = None
    extra_meta: dict[str, Any] | None = None
    sort_order: int
    is_default: bool
    is_active: bool
    description: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- Site ----------------
class SiteCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=64, description="站点编码")
    name: str = Field(..., min_length=1, max_length=64, description="站点名称")
    region: str | None = Field(default=None, max_length=64, description="所属区域")
    address: str | None = Field(default=None, max_length=255, description="详细地址")
    contact_person: str | None = Field(default=None, max_length=64)
    contact_phone: str | None = Field(default=None, max_length=32)
    is_active: bool = True
    description: str | None = None


class SiteUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    region: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=255)
    contact_person: str | None = Field(default=None, max_length=64)
    contact_phone: str | None = Field(default=None, max_length=32)
    is_active: bool | None = None
    description: str | None = None


class SiteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    region: str | None = None
    address: str | None = None
    contact_person: str | None = None
    contact_phone: str | None = None
    is_active: bool
    description: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------- Department ----------------
class DepartmentCreate(BaseModel):
    parent_id: int | None = Field(default=None, description="上级部门 ID")
    code: str = Field(..., min_length=1, max_length=64, description="部门编码")
    name: str = Field(..., min_length=1, max_length=64, description="部门名称")
    leader: str | None = Field(default=None, max_length=64, description="部门负责人")
    sort_order: int = Field(default=0, ge=0)
    is_active: bool = True


class DepartmentUpdate(BaseModel):
    parent_id: int | None = None
    name: str | None = Field(default=None, min_length=1, max_length=64)
    leader: str | None = Field(default=None, max_length=64)
    sort_order: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


class DepartmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    parent_id: int | None = None
    code: str
    name: str
    leader: str | None = None
    sort_order: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
