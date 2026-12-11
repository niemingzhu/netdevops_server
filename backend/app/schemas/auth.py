from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CaptchaResponse(BaseModel):
    captcha_id: str = Field(..., description="一次性验证码标识")
    image_data: str = Field(..., description="SVG Base64 图形验证码 Data URL")
    expires_in: int = Field(..., description="有效期（秒）")


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50, description="登录账号")
    password: str = Field(..., min_length=1, max_length=128, description="登录密码")
    captcha_id: str | None = Field(default=None, max_length=64, description="图形验证码 ID")
    captcha_code: str | None = Field(default=None, max_length=16, description="图形验证码文本")


class RefreshTokenRequest(BaseModel):
    refresh_token: str | None = Field(
        default=None,
        min_length=10,
        description="Refresh Token（浏览器优先通过 HttpOnly Cookie 自动携带，API 客户端也可通过 Body 提交）",
    )


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(
        default=None,
        min_length=10,
        description="可选：当前会话的 Refresh Token，传入后精确撤销对应会话；不传则撤销当前用户所有会话",
    )


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(..., min_length=1, max_length=128, description="原密码")
    new_password: str = Field(..., min_length=8, max_length=128, description="新密码（至少 8 位）")


class SessionTokenResponse(BaseModel):
    """浏览器会话响应模型：严禁在 JSON 响应体中暴露 Refresh Token（仅通过 HttpOnly Cookie 下发）"""

    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="Access Token 有效期（秒）")


# 兼容既有类型引用别名
TokenResponse = SessionTokenResponse


class CurrentUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    real_name: str
    email: str | None = None
    phone: str | None = None
    department_id: int | None = None
    is_active: bool
    is_superuser: bool
    must_change_password: bool = False
    last_login_at: datetime | None = None
    roles: list[str] = Field(default_factory=list, description="角色编码列表")
    permissions: list[str] = Field(default_factory=list, description="权限编码列表")
