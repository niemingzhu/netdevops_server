from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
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
    CORS_ORIGINS: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"],
        description="允许跨域访问的前端 Origin 白名单（生产环境禁止 * 且必须为 https://）",
    )

    # 可信反向代理 IP/CIDR 白名单（仅当直连对端命中该白名单时才解析 X-Forwarded-For）
    TRUSTED_PROXIES: list[str] = Field(
        default_factory=lambda: ["127.0.0.1/32", "::1/128"],
        description="可信代理 IP 或 CIDR 网段列表，例如 ['127.0.0.1/32', '10.0.0.0/8']",
    )

    # 是否允许初始化脚本写入演示设备和演示凭据（生产环境强制禁止）
    SEED_DEMO_DATA: bool = False

    # 数据库配置（严禁硬编码密码，必须从环境变量读取）
    DATABASE_URL: str = Field(..., description="SQLAlchemy 数据库连接串")
    DB_POOL_SIZE: int = Field(default=10, ge=1, le=100)
    DB_MAX_OVERFLOW: int = Field(default=20, ge=0, le=200)
    DB_ECHO: bool = False

    # JWT 配置
    JWT_SECRET_KEY: str = Field(..., min_length=32, description="JWT 签名密钥")
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = Field(default="netops-asset-api", min_length=1, description="JWT 签发者 (iss)")
    JWT_AUDIENCE: str = Field(default="netops-asset-web", min_length=1, description="JWT 受众 (aud)")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, ge=5, le=1440)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1, le=90)

    # HttpOnly Cookie 与 CSRF 防护配置
    REFRESH_COOKIE_NAME: str = "netops_refresh_token"
    CSRF_COOKIE_NAME: str = "netops_csrf_token"
    CSRF_HEADER_NAME: str = "X-CSRF-Token"
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    COOKIE_SECURE: bool | None = Field(
        default=None,
        description="是否强制仅 HTTPS 传输 Cookie（未设置时 production 自动为 true，本地开发为 false）",
    )
    COOKIE_PATH: str = "/api/v1/auth"

    @property
    def effective_cookie_secure(self) -> bool:
        if self.COOKIE_SECURE is not None:
            return self.COOKIE_SECURE
        return self.APP_ENV == "production"

    # Redis 配置（生产环境必填，用于多 Worker 共享图形验证码与登录频率限制）
    REDIS_URL: str | None = Field(default=None, description="Redis 连接串，如 redis://127.0.0.1:6379/0")
    CAPTCHA_REDIS_PREFIX: str = "netops:captcha:"
    RATE_LIMIT_REDIS_PREFIX: str = "netops:login_rl:"

    # 登录图形验证码安全配置
    LOGIN_CAPTCHA_ENABLED: bool = True
    CAPTCHA_EXPIRE_SECONDS: int = Field(default=180, ge=30, le=600)

    # 登录频率限制安全配置（账号 + IP 双维度防爆破）
    LOGIN_RATE_LIMIT_ENABLED: bool = True
    LOGIN_MAX_FAILED_ATTEMPTS_ACCOUNT: int = Field(default=5, ge=1, le=100)
    LOGIN_MAX_FAILED_ATTEMPTS_IP: int = Field(default=15, ge=1, le=500)
    LOGIN_FAIL_WINDOW_SECONDS: int = Field(default=900, ge=60, le=86400)
    LOGIN_LOCKOUT_SECONDS: int = Field(default=900, ge=60, le=86400)

    # Fernet 对称加密密钥（用于加密网络设备密码、SNMP Community、SSH 私钥）
    CREDENTIAL_ENCRYPTION_KEY: str = Field(..., min_length=32)

    # Excel 资源保护阈值与暂存生命周期配置
    EXCEL_MAX_FILE_SIZE_MB: int = Field(default=10, ge=1, le=50)
    EXCEL_MAX_UNCOMPRESSED_MB: int = Field(default=50, ge=5, le=200)
    EXCEL_MAX_SHEETS: int = Field(default=10, ge=1, le=50)
    EXCEL_MAX_IMPORT_ROWS: int = Field(default=5000, ge=100, le=50000)
    EXCEL_MAX_PARSE_SECONDS: int = Field(default=30, ge=5, le=300)
    IMPORT_STAGING_TTL_HOURS: int = Field(default=24, ge=1, le=168)
    EXCEL_EXPORT_BATCH_SIZE: int = Field(default=500, ge=50, le=5000)

    # 采集与定时巡检配置
    CELERY_BROKER_URL: str | None = Field(
        default=None,
        description="Celery Broker URL（默认复用 REDIS_URL）",
    )
    CELERY_RESULT_BACKEND: str | None = Field(
        default=None,
        description="Celery Result Backend URL（默认复用 REDIS_URL）",
    )
    CELERY_TASK_ALWAYS_EAGER: bool = Field(
        default=False,
        description="本地测试/无独立 Worker 时可设为 True 同步执行任务",
    )
    COLLECTION_DEFAULT_CONCURRENCY: int = Field(default=10, ge=1, le=100)
    COLLECTION_MAX_CONCURRENCY: int = Field(default=50, ge=1, le=200)
    COLLECTION_GLOBAL_MAX_INFLIGHT: int = Field(default=50, ge=1, le=200)
    COLLECTION_CHUNK_SIZE: int = Field(default=10, ge=1, le=50)
    COLLECTION_MAX_BATCH_DEVICES: int = Field(default=500, ge=1, le=5000)
    COLLECTION_CONNECT_TIMEOUT: int = Field(default=10, ge=2, le=60)
    COLLECTION_READ_TIMEOUT: int = Field(default=20, ge=5, le=120)
    COLLECTION_DEVICE_TIMEOUT: int = Field(default=60, ge=10, le=300)
    COLLECTION_TASK_SOFT_TIME_LIMIT: int = Field(default=300, ge=30, le=3600)
    COLLECTION_TASK_TIME_LIMIT: int = Field(default=360, ge=60, le=3900)
    COLLECTION_DEVICE_LOCK_TTL: int = Field(default=90, ge=15, le=600)
    COLLECTION_LOCK_RENEW_INTERVAL: int = Field(default=25, ge=5, le=180)
    COLLECTION_LOCK_MAX_HOLD_SECONDS: int = Field(default=900, ge=60, le=3600)
    COLLECTION_ITEM_LEASE_SECONDS: int = Field(default=120, ge=30, le=600)
    COLLECTION_ALLOW_MEMORY_LOCK: bool = Field(
        default=False,
        description="仅允许在开发/单元测试环境显式启用进程内设备锁；生产环境强制禁止",
    )
    COLLECTION_DEFAULT_RETRIES: int = Field(default=1, ge=0, le=5)
    COLLECTION_METRIC_RETENTION_DAYS: int = Field(default=90, ge=7, le=730)
    COLLECTION_ALLOW_OVERWRITE_MANUAL_ASSET: bool = Field(
        default=False,
        description="是否允许自动采集覆盖人工确认(manual)的设备型号/序列号/硬件版本",
    )
    COLLECTION_CPU_WARN_THRESHOLD: float = Field(default=60.0, ge=1.0, le=99.0)
    COLLECTION_CPU_CRITICAL_THRESHOLD: float = Field(default=80.0, ge=1.0, le=100.0)
    COLLECTION_MEM_WARN_THRESHOLD: float = Field(default=60.0, ge=1.0, le=99.0)
    COLLECTION_MEM_CRITICAL_THRESHOLD: float = Field(default=80.0, ge=1.0, le=100.0)

    @property
    def effective_celery_broker(self) -> str:
        return self.CELERY_BROKER_URL or self.REDIS_URL or "memory://"

    @property
    def effective_celery_backend(self) -> str:
        return self.CELERY_RESULT_BACKEND or self.REDIS_URL or "cache+memory://"

    # 日志配置
    LOG_LEVEL: str = "INFO"
    LOG_DIR: str = "logs"

    @field_validator("JWT_SECRET_KEY", "CREDENTIAL_ENCRYPTION_KEY")
    @classmethod
    def reject_placeholder_secrets(cls, value: str, info) -> str:
        if "CHANGE_ME" in value:
            raise ValueError(f"环境变量 {info.field_name} 不能使用示例占位符，请配置真实随机密钥")
        return value

    @model_validator(mode="after")
    def validate_production_constraints(self) -> Settings:
        if self.APP_ENV == "production":
            if not self.CORS_ORIGINS:
                raise ValueError("生产环境必须显式配置 CORS_ORIGINS 白名单")
            if any(origin.strip() == "*" for origin in self.CORS_ORIGINS):
                raise ValueError("生产环境禁止在 CORS_ORIGINS 中使用通配符 '*'")
            if any(not origin.strip().startswith("https://") for origin in self.CORS_ORIGINS):
                raise ValueError("生产环境 CORS_ORIGINS 来源必须全部使用 HTTPS")
            if not self.REDIS_URL or not self.REDIS_URL.strip():
                raise ValueError("生产环境必须配置 REDIS_URL，禁止静默回退到单进程内存存储")
            if self.SEED_DEMO_DATA:
                raise ValueError("生产环境禁止开启 SEED_DEMO_DATA 演示数据开关")
            if self.COLLECTION_ALLOW_MEMORY_LOCK:
                raise ValueError("生产环境禁止开启 COLLECTION_ALLOW_MEMORY_LOCK，必须使用 Redis 分布式锁")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


settings = get_settings()
