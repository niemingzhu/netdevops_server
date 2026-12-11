from __future__ import annotations

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, BigIntPK, SoftDeleteMixin, TimestampMixin


class DeviceCredential(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "device_credentials"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    auth_type: Mapped[str] = mapped_column(String(32), nullable=False, default="ssh_password", index=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    password_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    enable_secret_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    ssh_private_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    snmp_community_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    snmp_v3_auth_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1", server_default="v1")
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
