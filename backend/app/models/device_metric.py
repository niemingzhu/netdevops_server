from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, BigIntPK


class DeviceMetric(Base):
    """设备运行性能指标历史表（支持趋势查询与按保留周期定期清理）"""

    __tablename__ = "device_metrics"
    __table_args__ = (
        CheckConstraint("cpu_usage IS NULL OR (cpu_usage >= 0 AND cpu_usage <= 100)", name="metric_cpu_range"),
        CheckConstraint("memory_usage IS NULL OR (memory_usage >= 0 AND memory_usage <= 100)", name="metric_mem_range"),
        Index("ix_device_metrics_device_collected", "device_id", "collected_at"),
        Index("uq_device_metrics_job_item_id", "job_item_id", unique=True),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    device_id: Mapped[int] = mapped_column(
        BigIntPK, ForeignKey("network_devices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_item_id: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("device_collection_job_items.id", ondelete="SET NULL"), nullable=True
    )
    cpu_usage: Mapped[float | None] = mapped_column(Float, nullable=True)
    memory_usage: Mapped[float | None] = mapped_column(Float, nullable=True)
    cpu_metric_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    memory_metric_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    metric_scope: Mapped[str | None] = mapped_column(String(64), nullable=True)
    online_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    collection_method: Mapped[str] = mapped_column(String(32), nullable=False, default="auto")
    collection_status: Mapped[str] = mapped_column(String(20), nullable=False, default="success")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
