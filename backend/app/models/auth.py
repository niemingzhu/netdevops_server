from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, BigIntPK


class RefreshToken(Base):
    """Refresh Token 会话状态表（支持一次性轮换、退出撤销与重放家族级联吊销）"""

    __tablename__ = "refresh_tokens"
    __table_args__ = (
        Index("ix_refresh_tokens_user_revoked", "user_id", "revoked_at"),
        Index("ix_refresh_tokens_family_revoked", "family_id", "revoked_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigIntPK, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    family_id: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True, comment="同一次登录及其轮换链共享的会话家族 ID"
    )
    jti: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True, comment="JWT 唯一标识"
    )
    token_hash: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True, comment="Refresh Token SHA-256 哈希"
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_jti: Mapped[str | None] = mapped_column(
        String(64), nullable=True, comment="被轮换后的新 Refresh Token jti"
    )
    device_info: Mapped[str | None] = mapped_column(
        String(255), nullable=True, comment="登录设备/User-Agent 与来源 IP 摘要"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
