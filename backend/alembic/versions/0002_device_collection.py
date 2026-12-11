"""Add device auto-collection metrics, jobs, items and schedule tables.

Revision ID: 0002_device_collection
Revises: 0001_initial_schema
Create Date: 2026-12-11 16:20:00
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_device_collection"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BigIntPK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
JSONType = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    # 1. Extend network_devices with lossless nullable/default columns
    with op.batch_alter_table("network_devices") as batch_op:
        batch_op.add_column(sa.Column("cpu_usage", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("memory_usage", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("last_collection_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(
            sa.Column("collection_status", sa.String(length=20), nullable=False, server_default="never")
        )
        batch_op.add_column(sa.Column("collection_error", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("collection_method", sa.String(length=32), nullable=False, server_default="auto")
        )
        batch_op.add_column(
            sa.Column("field_sources", JSONType, nullable=False, server_default="{}")
        )
        batch_op.create_check_constraint(
            "cpu_usage_range", "cpu_usage IS NULL OR (cpu_usage >= 0 AND cpu_usage <= 100)"
        )
        batch_op.create_check_constraint(
            "memory_usage_range", "memory_usage IS NULL OR (memory_usage >= 0 AND memory_usage <= 100)"
        )

    op.create_index("ix_network_devices_last_collection_at", "network_devices", ["last_collection_at"])
    op.create_index("ix_network_devices_collection_status", "network_devices", ["collection_status"])

    # 2. device_metrics
    op.create_table(
        "device_metrics",
        sa.Column("id", BigIntPK, primary_key=True, autoincrement=True),
        sa.Column(
            "device_id",
            BigIntPK,
            sa.ForeignKey("network_devices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("cpu_usage", sa.Float(), nullable=True),
        sa.Column("memory_usage", sa.Float(), nullable=True),
        sa.Column("online_status", sa.String(length=32), nullable=False, server_default="unknown"),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("collection_method", sa.String(length=32), nullable=False, server_default="auto"),
        sa.Column("collection_status", sa.String(length=20), nullable=False, server_default="success"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "cpu_usage IS NULL OR (cpu_usage >= 0 AND cpu_usage <= 100)", name="metric_cpu_range"
        ),
        sa.CheckConstraint(
            "memory_usage IS NULL OR (memory_usage >= 0 AND memory_usage <= 100)", name="metric_mem_range"
        ),
    )
    op.create_index("ix_device_metrics_device_id", "device_metrics", ["device_id"])
    op.create_index("ix_device_metrics_collected_at", "device_metrics", ["collected_at"])
    op.create_index(
        "ix_device_metrics_device_collected", "device_metrics", ["device_id", "collected_at"]
    )

    # 3. device_collection_schedules
    op.create_table(
        "device_collection_schedules",
        sa.Column("id", BigIntPK, primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=100), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("schedule_type", sa.String(length=32), nullable=False, server_default="interval"),
        sa.Column("cron_expression", sa.String(length=100), nullable=True),
        sa.Column("interval_seconds", sa.Integer(), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=False, server_default="Asia/Shanghai"),
        sa.Column("collection_method", sa.String(length=32), nullable=False, server_default="auto"),
        sa.Column("device_scope", JSONType, nullable=False, server_default="{}"),
        sa.Column("max_concurrency", sa.Integer(), nullable=False, server_default=sa.text("10")),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default=sa.text("60")),
        sa.Column("retry_times", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_job_id", BigIntPK, nullable=True),
        sa.Column(
            "created_by",
            BigIntPK,
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_by_name", sa.String(length=64), nullable=False, server_default="管理员"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_collection_schedules_enabled_next",
        "device_collection_schedules",
        ["enabled", "next_run_at"],
    )

    # 4. device_collection_jobs
    op.create_table(
        "device_collection_jobs",
        sa.Column("id", BigIntPK, primary_key=True, autoincrement=True),
        sa.Column("task_id", sa.String(length=64), nullable=False),
        sa.Column("task_name", sa.String(length=128), nullable=False, server_default="设备状态采集"),
        sa.Column("task_type", sa.String(length=32), nullable=False),
        sa.Column("collection_method", sa.String(length=32), nullable=False, server_default="auto"),
        sa.Column("scope_summary", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("total_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("pending_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("running_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("success_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("progress", sa.Float(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "schedule_id",
            BigIntPK,
            sa.ForeignKey("device_collection_schedules.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_by",
            BigIntPK,
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_by_name", sa.String(length=64), nullable=False, server_default="系统调度"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("celery_task_id", sa.String(length=64), nullable=True),
        sa.Column("extra_params", JSONType, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_device_collection_jobs_task_id", "device_collection_jobs", ["task_id"], unique=True)
    op.create_index("ix_device_collection_jobs_task_type", "device_collection_jobs", ["task_type"])
    op.create_index("ix_device_collection_jobs_status", "device_collection_jobs", ["status"])
    op.create_index("ix_device_collection_jobs_created_by", "device_collection_jobs", ["created_by"])
    op.create_index("ix_device_collection_jobs_celery_task_id", "device_collection_jobs", ["celery_task_id"])
    op.create_index("ix_device_collection_jobs_created_at", "device_collection_jobs", ["created_at"])
    op.create_index(
        "ix_collection_jobs_status_created", "device_collection_jobs", ["status", "created_at"]
    )
    op.create_index(
        "ix_collection_jobs_schedule_status", "device_collection_jobs", ["schedule_id", "status"]
    )

    # 5. device_collection_job_items
    op.create_table(
        "device_collection_job_items",
        sa.Column("id", BigIntPK, primary_key=True, autoincrement=True),
        sa.Column(
            "job_id",
            BigIntPK,
            sa.ForeignKey("device_collection_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "device_id",
            BigIntPK,
            sa.ForeignKey("network_devices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("hostname", sa.String(length=128), nullable=False),
        sa.Column("management_ip", sa.String(length=45), nullable=False),
        sa.Column("collection_method", sa.String(length=32), nullable=False, server_default="auto"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("cpu_usage", sa.Float(), nullable=True),
        sa.Column("memory_usage", sa.Float(), nullable=True),
        sa.Column("online_status", sa.String(length=32), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("error_type", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_device_collection_job_items_job_id", "device_collection_job_items", ["job_id"])
    op.create_index(
        "ix_device_collection_job_items_device_id", "device_collection_job_items", ["device_id"]
    )
    op.create_index(
        "ix_collection_job_items_job_status", "device_collection_job_items", ["job_id", "status"]
    )
    op.create_index(
        "ix_collection_job_items_device_time",
        "device_collection_job_items",
        ["device_id", "collected_at"],
    )


def downgrade() -> None:
    op.drop_table("device_collection_job_items")
    op.drop_table("device_collection_jobs")
    op.drop_table("device_collection_schedules")
    op.drop_table("device_metrics")

    op.drop_index("ix_network_devices_collection_status", table_name="network_devices")
    op.drop_index("ix_network_devices_last_collection_at", table_name="network_devices")
    with op.batch_alter_table("network_devices") as batch_op:
        batch_op.drop_constraint("memory_usage_range", type_="check")
        batch_op.drop_constraint("cpu_usage_range", type_="check")
        batch_op.drop_column("field_sources")
        batch_op.drop_column("collection_method")
        batch_op.drop_column("collection_error")
        batch_op.drop_column("collection_status")
        batch_op.drop_column("last_seen_at")
        batch_op.drop_column("last_collection_at")
        batch_op.drop_column("memory_usage")
        batch_op.drop_column("cpu_usage")
