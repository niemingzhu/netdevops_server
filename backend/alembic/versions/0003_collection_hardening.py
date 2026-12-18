"""Harden device collection with job item leases, idempotent metrics, and metric status fields.

Revision ID: 0003_collection_hardening
Revises: 0002_device_collection
Create Date: 2026-12-11 17:40:00
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_collection_hardening"
down_revision: Union[str, None] = "0002_device_collection"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BigIntPK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    # 1. device_collection_jobs: 超时统计与协作式取消请求时间
    with op.batch_alter_table("device_collection_jobs") as batch_op:
        batch_op.add_column(
            sa.Column("timeout_count", sa.Integer(), nullable=False, server_default=sa.text("0"))
        )
        batch_op.add_column(
            sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True)
        )

    # 2. device_collection_job_items: 租约恢复字段、重试计数、Worker 标识与指标状态细化
    with op.batch_alter_table("device_collection_job_items") as batch_op:
        batch_op.add_column(sa.Column("cpu_metric_status", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("memory_metric_status", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("metric_scope", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(
            sa.Column("attempt_count", sa.Integer(), nullable=False, server_default=sa.text("0"))
        )
        batch_op.add_column(
            sa.Column("max_attempts", sa.Integer(), nullable=False, server_default=sa.text("2"))
        )
        batch_op.add_column(sa.Column("worker_id", sa.String(length=128), nullable=True))

    op.create_index(
        "ix_collection_job_items_status_lease",
        "device_collection_job_items",
        ["status", "lease_expires_at"],
    )
    op.create_index(
        "ix_collection_job_items_job_attempt",
        "device_collection_job_items",
        ["job_id", "attempt_count"],
    )

    # 3. device_metrics: 关联 job_item_id 幂等防重 + 指标状态字段
    with op.batch_alter_table("device_metrics") as batch_op:
        batch_op.add_column(sa.Column("job_item_id", BigIntPK, nullable=True))
        batch_op.add_column(sa.Column("cpu_metric_status", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("memory_metric_status", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("metric_scope", sa.String(length=64), nullable=True))
        batch_op.create_foreign_key(
            "fk_device_metrics_job_item_id",
            "device_collection_job_items",
            ["job_item_id"],
            ["id"],
            ondelete="SET NULL",
        )

    op.create_index(
        "uq_device_metrics_job_item_id",
        "device_metrics",
        ["job_item_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_device_metrics_job_item_id", table_name="device_metrics")
    with op.batch_alter_table("device_metrics") as batch_op:
        batch_op.drop_constraint("fk_device_metrics_job_item_id", type_="foreignkey")
        batch_op.drop_column("metric_scope")
        batch_op.drop_column("memory_metric_status")
        batch_op.drop_column("cpu_metric_status")
        batch_op.drop_column("job_item_id")

    op.drop_index("ix_collection_job_items_job_attempt", table_name="device_collection_job_items")
    op.drop_index("ix_collection_job_items_status_lease", table_name="device_collection_job_items")
    with op.batch_alter_table("device_collection_job_items") as batch_op:
        batch_op.drop_column("worker_id")
        batch_op.drop_column("max_attempts")
        batch_op.drop_column("attempt_count")
        batch_op.drop_column("lease_expires_at")
        batch_op.drop_column("heartbeat_at")
        batch_op.drop_column("started_at")
        batch_op.drop_column("metric_scope")
        batch_op.drop_column("memory_metric_status")
        batch_op.drop_column("cpu_metric_status")

    with op.batch_alter_table("device_collection_jobs") as batch_op:
        batch_op.drop_column("cancel_requested_at")
        batch_op.drop_column("timeout_count")
