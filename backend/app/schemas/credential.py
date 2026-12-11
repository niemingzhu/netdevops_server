from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


AuthType = Literal["ssh_password", "ssh_key", "snmp_v2c", "snmp_v3", "netconf"]


class DeviceCredentialCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="凭据模板名称")
    auth_type: AuthType = Field(default="ssh_password", description="认证方式")
    username: str | None = Field(default=None, max_length=64, description="登录用户名")
    password: str | None = Field(default=None, max_length=256, description="登录密码（入库自动加密）")
    enable_secret: str | None = Field(default=None, max_length=256, description="Enable 特权密码（入库自动加密）")
    ssh_private_key: str | None = Field(default=None, description="SSH 私钥（入库自动加密）")
    snmp_community: str | None = Field(default=None, max_length=128, description="SNMP Community（入库自动加密）")
    snmp_v3_auth: str | None = Field(default=None, description="SNMPv3 认证配置 JSON（入库自动加密）")
    description: str | None = Field(default=None, max_length=255)


class DeviceCredentialUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    auth_type: AuthType | None = None
    username: str | None = Field(default=None, max_length=64)
    password: str | None = Field(default=None, max_length=256, description="传空值不修改，传非空则重新加密覆盖")
    enable_secret: str | None = Field(default=None, max_length=256)
    ssh_private_key: str | None = None
    snmp_community: str | None = Field(default=None, max_length=128)
    snmp_v3_auth: str | None = None
    description: str | None = Field(default=None, max_length=255)


class DeviceCredentialResponse(BaseModel):
    """脱敏凭据响应：仅返回是否已配置密钥的布尔标志，严禁返回明文或密文"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    auth_type: str
    username: str | None = None
    has_password: bool = False
    has_enable_secret: bool = False
    has_ssh_private_key: bool = False
    has_snmp_community: bool = False
    has_snmp_v3_auth: bool = False
    key_version: str
    description: str | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm_masked(cls, obj) -> DeviceCredentialResponse:
        return cls(
            id=obj.id,
            name=obj.name,
            auth_type=obj.auth_type,
            username=obj.username,
            has_password=bool(obj.password_encrypted),
            has_enable_secret=bool(obj.enable_secret_encrypted),
            has_ssh_private_key=bool(obj.ssh_private_key_encrypted),
            has_snmp_community=bool(obj.snmp_community_encrypted),
            has_snmp_v3_auth=bool(obj.snmp_v3_auth_encrypted),
            key_version=obj.key_version,
            description=obj.description,
            created_at=obj.created_at,
            updated_at=obj.updated_at,
        )
