from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, BigIntPK, JSONType


class DeviceCollectionJob(Base):
    """设备采集批次任务表（以数据库持久化记录作为任务进度与状态的唯一权威来源）"""

    __tablename__ = "device_collection_jobs"
    __table_args__ = (
        Index("ix_collection_jobs_status_created", "status", "created_at"),
        Index("ix_collection_jobs_schedule_status", "schedule_id", "status"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    task_name: Mapped[str] = mapped_column(String(128), nullable=False, default="设备状态采集")
    task_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        index=True,
        comment="single/batch/all/scheduled",
    )
    collection_method: Mapped[str] = mapped_column(String(32), nullable=False, default="auto")
    scope_summary: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        server_default="pending",
        index=True,
        comment="pending/running/cancelling/success/partial/failed/cancelled",
    )
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    pending_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    running_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    success_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    timeout_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    progress: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")
    schedule_id: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("device_collection_schedules.id", ondelete="SET NULL"), nullable=True
    )
    created_by: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by_name: Mapped[str] = mapped_column(String(64), nullable=False, default="系统调度")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    extra_params: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    items: Mapped[list[DeviceCollectionJobItem]] = relationship(
        "DeviceCollectionJobItem", back_populates="job", cascade="all, delete-orphan"
    )


class DeviceCollectionJobItem(Base):
    """采集任务单台设备执行明细表"""

    __tablename__ = "device_collection_job_items"
    __table_args__ = (
        Index("ix_collection_job_items_job_status", "job_id", "status"),
        Index("ix_collection_job_items_device_time", "device_id", "collected_at"),
        Index("ix_collection_job_items_status_lease", "status", "lease_expires_at"),
        Index("ix_collection_job_items_job_attempt", "job_id", "attempt_count"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(
        BigIntPK, ForeignKey("device_collection_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    device_id: Mapped[int] = mapped_column(
        BigIntPK, ForeignKey("network_devices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    hostname: Mapped[str] = mapped_column(String(128), nullable=False)
    management_ip: Mapped[str] = mapped_column(String(45), nullable=False)
    collection_method: Mapped[str] = mapped_column(String(32), nullable=False, default="auto")
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        server_default="pending",
        comment="pending/running/success/partial/failed/cancelled/skipped",
    )
    cpu_usage: Mapped[float | None] = mapped_column(Float, nullable=True)
    memory_usage: Mapped[float | None] = mapped_column(Float, nullable=True)
    cpu_metric_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    memory_metric_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    metric_scope: Mapped[str | None] = mapped_column(String(64), nullable=True)
    online_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    error_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=2, server_default="2")
    worker_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    job: Mapped[DeviceCollectionJob] = relationship("DeviceCollectionJob", back_populates="items")
