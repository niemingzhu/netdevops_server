from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, BigIntPK, JSONType, TimestampMixin


class DeviceCollectionSchedule(Base, TimestampMixin):
    """数据库持久化的定时采集巡检策略表（由 Celery Beat 周期扫描投递）"""

    __tablename__ = "device_collection_schedules"
    __table_args__ = (
        Index("ix_collection_schedules_enabled_next", "enabled", "next_run_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    schedule_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="interval",
        comment="interval/daily/cron",
    )
    cron_expression: Mapped[str | None] = mapped_column(String(100), nullable=True)
    interval_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, default="Asia/Shanghai", server_default="Asia/Shanghai"
    )
    collection_method: Mapped[str] = mapped_column(
        String(32), nullable=False, default="auto", server_default="auto"
    )
    device_scope: Mapped[dict[str, Any]] = mapped_column(
        JSONType,
        nullable=False,
        default=dict,
        server_default="{}",
        comment="采集范围: {scope_type: all/vendor/device_type/site/device_ids, ...}",
    )
    max_concurrency: Mapped[int] = mapped_column(Integer, nullable=False, default=10, server_default="10")
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60, server_default="60")
    retry_times: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_job_id: Mapped[int | None] = mapped_column(BigIntPK, nullable=True)
    created_by: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_by_name: Mapped[str] = mapped_column(String(64), nullable=False, default="管理员")
