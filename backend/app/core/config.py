from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    APP_NAME: str = "NetOps Asset Management API"
    APP_ENV: Literal["development", "testing", "production"] = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: list[str] = Field(default_factory=lambda: ["*"])

    # 数据库配置（严禁硬编码密码，必须从环境变量读取）
    DATABASE_URL: str = Field(..., description="SQLAlchemy 数据库连接串")
    DB_POOL_SIZE: int = Field(default=10, ge=1, le=100)
    DB_MAX_OVERFLOW: int = Field(default=20, ge=0, le=200)
    DB_ECHO: bool = False

    # JWT 配置
    JWT_SECRET_KEY: str = Field(..., min_length=32, description="JWT 签名密钥")
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, ge=5, le=1440)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1, le=90)

    # 登录图形验证码安全配置
    LOGIN_CAPTCHA_ENABLED: bool = True
    CAPTCHA_EXPIRE_SECONDS: int = Field(default=180, ge=30, le=600)

    # Fernet 对称加密密钥（用于加密网络设备密码、SNMP Community、SSH 私钥）
    CREDENTIAL_ENCRYPTION_KEY: str = Field(..., min_length=32)

    # Excel 资源保护阈值
    EXCEL_MAX_FILE_SIZE_MB: int = Field(default=10, ge=1, le=50)
    EXCEL_MAX_IMPORT_ROWS: int = Field(default=5000, ge=100, le=50000)

    # 日志配置
    LOG_LEVEL: str = "INFO"
    LOG_DIR: str = "logs"

    @field_validator("JWT_SECRET_KEY", "CREDENTIAL_ENCRYPTION_KEY")
    @classmethod
    def reject_placeholder_secrets(cls, value: str, info) -> str:
        if "CHANGE_ME" in value:
            raise ValueError(f"环境变量 {info.field_name} 不能使用示例占位符，请配置真实随机密钥")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


settings = get_settings()
