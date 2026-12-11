"""Initial schema for NetOps Asset Management System (14 core tables).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-11 15:05:00
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BigIntPK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
JSONType = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    # 1. departments
    op.create_table(
        "departments",
        sa.Column("id", BigIntPK, primary_key=True, autoincrement=True),
        sa.Column(
            "parent_id",
            BigIntPK,
            sa.ForeignKey("departments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("code", sa.String(length=64), nullable=False, unique=True, comment="部门编码"),
        sa.Column("name", sa.String(length=64), nullable=False, comment="部门名称"),
        sa.Column("leader", sa.String(length=64), nullable=True, comment="负责人"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
    op.create_index("ix_departments_parent_id", "departments", ["parent_id"])

    # 2. sites
    op.create_table(
        "sites",
        sa.Column("id", BigIntPK, primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(length=64), nullable=False, unique=True, comment="站点编码"),
        sa.Column("name", sa.String(length=64), nullable=False, unique=True, comment="站点名称"),
        sa.Column("region", sa.String(length=64), nullable=True, comment="所属区域"),
        sa.Column("address", sa.String(length=255), nullable=True, comment="详细地址"),
        sa.Column("contact_person", sa.String(length=64), nullable=True),
        sa.Column("contact_phone", sa.String(length=32), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("description", sa.Text(), nullable=True),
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
    op.create_index("ix_sites_region", "sites", ["region"])

    # 3. dictionaries
    op.create_table(
        "dictionaries",
        sa.Column("id", BigIntPK, primary_key=True, autoincrement=True),
        sa.Column("dict_type", sa.String(length=64), nullable=False, comment="字典分类"),
        sa.Column("dict_code", sa.String(length=64), nullable=False, comment="字典编码"),
        sa.Column("dict_label", sa.String(length=100), nullable=False, comment="字典显示值"),
        sa.Column("tag_color", sa.String(length=32), nullable=True),
        sa.Column("extra_meta", JSONType, nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("description", sa.String(length=255), nullable=True),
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
        sa.UniqueConstraint("dict_type", "dict_code", name="uq_dictionaries_type_code"),
    )
    op.create_index(
        "ix_dictionaries_type_active_sort",
        "dictionaries",
        ["dict_type", "is_active", "sort_order"],
    )

    # 4. users
    op.create_table(
        "users",
        sa.Column("id", BigIntPK, primary_key=True, autoincrement=True),
        sa.Column("username", sa.String(length=50), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("real_name", sa.String(length=64), nullable=False),
        sa.Column("email", sa.String(length=120), nullable=True),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column(
            "department_id",
            BigIntPK,
            sa.ForeignKey("departments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_superuser", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "must_change_password", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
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
    op.create_index("ix_users_username", "users", ["username"], unique=True)
    op.create_index("ix_users_email", "users", ["email"])
    op.create_index("ix_users_department_id", "users", ["department_id"])

    # 5. roles
    op.create_table(
        "roles",
        sa.Column("id", BigIntPK, primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False, unique=True),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("is_builtin", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
    op.create_index("ix_roles_code", "roles", ["code"], unique=True)

    # 6. permissions
    op.create_table(
        "permissions",
        sa.Column("id", BigIntPK, primary_key=True, autoincrement=True),
        sa.Column(
            "parent_id",
            BigIntPK,
            sa.ForeignKey("permissions.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("perm_type", sa.String(length=20), nullable=False, comment="menu/button/api"),
        sa.Column("route_path", sa.String(length=200), nullable=True),
        sa.Column("api_method", sa.String(length=10), nullable=True),
        sa.Column("api_path", sa.String(length=200), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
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
    op.create_index("ix_permissions_code", "permissions", ["code"], unique=True)
    op.create_index("ix_permissions_parent_id", "permissions", ["parent_id"])

    # 7. user_roles
    op.create_table(
        "user_roles",
        sa.Column(
            "user_id",
            BigIntPK,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "role_id",
            BigIntPK,
            sa.ForeignKey("roles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    # 8. role_permissions
    op.create_table(
        "role_permissions",
        sa.Column(
            "role_id",
            BigIntPK,
            sa.ForeignKey("roles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "permission_id",
            BigIntPK,
            sa.ForeignKey("permissions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    # 9. refresh_tokens
    op.create_table(
        "refresh_tokens",
        sa.Column("id", BigIntPK, primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            BigIntPK,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("family_id", sa.String(length=64), nullable=False),
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_jti", sa.String(length=64), nullable=True),
        sa.Column("device_info", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"])
    op.create_index("ix_refresh_tokens_jti", "refresh_tokens", ["jti"], unique=True)
    op.create_index("ix_refresh_tokens_token_hash", "refresh_tokens", ["token_hash"], unique=True)
    op.create_index("ix_refresh_tokens_user_revoked", "refresh_tokens", ["user_id", "revoked_at"])
    op.create_index(
        "ix_refresh_tokens_family_revoked", "refresh_tokens", ["family_id", "revoked_at"]
    )

    # 10. device_credentials
    op.create_table(
        "device_credentials",
        sa.Column("id", BigIntPK, primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=100), nullable=False, unique=True),
        sa.Column(
            "auth_type",
            sa.String(length=32),
            nullable=False,
            server_default="ssh_password",
        ),
        sa.Column("username", sa.String(length=64), nullable=True),
        sa.Column("password_encrypted", sa.Text(), nullable=True),
        sa.Column("enable_secret_encrypted", sa.Text(), nullable=True),
        sa.Column("ssh_private_key_encrypted", sa.Text(), nullable=True),
        sa.Column("snmp_community_encrypted", sa.Text(), nullable=True),
        sa.Column("snmp_v3_auth_encrypted", sa.Text(), nullable=True),
        sa.Column("key_version", sa.String(length=32), nullable=False, server_default="v1"),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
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
    op.create_index("ix_device_credentials_auth_type", "device_credentials", ["auth_type"])
    op.create_index("ix_device_credentials_is_deleted", "device_credentials", ["is_deleted"])

    # 11. network_devices
    op.create_table(
        "network_devices",
        sa.Column("id", BigIntPK, primary_key=True, autoincrement=True),
        sa.Column("hostname", sa.String(length=128), nullable=False, comment="设备名称"),
        sa.Column("management_ip", sa.String(length=45), nullable=False, comment="管理 IP"),
        sa.Column("vendor", sa.String(length=32), nullable=False, comment="设备厂商"),
        sa.Column("model", sa.String(length=100), nullable=False, comment="设备型号"),
        sa.Column("device_type", sa.String(length=32), nullable=False, comment="设备类型"),
        sa.Column("device_role", sa.String(length=32), nullable=True, comment="设备角色"),
        sa.Column(
            "site_id",
            BigIntPK,
            sa.ForeignKey("sites.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("site", sa.String(length=64), nullable=True),
        sa.Column("region", sa.String(length=64), nullable=True),
        sa.Column("building", sa.String(length=64), nullable=True),
        sa.Column("room", sa.String(length=64), nullable=True),
        sa.Column("rack", sa.String(length=32), nullable=True),
        sa.Column("rack_position", sa.String(length=32), nullable=True),
        sa.Column("serial_number", sa.String(length=100), nullable=True),
        sa.Column("software_version", sa.String(length=128), nullable=True),
        sa.Column("hardware_version", sa.String(length=128), nullable=True),
        sa.Column(
            "management_protocol",
            sa.String(length=32),
            nullable=False,
            server_default="SSH",
        ),
        sa.Column("management_port", sa.Integer(), nullable=False, server_default=sa.text("22")),
        sa.Column("automation_platform", sa.String(length=32), nullable=True),
        sa.Column(
            "credential_id",
            BigIntPK,
            sa.ForeignKey("device_credentials.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="in_use"),
        sa.Column("online_status", sa.String(length=32), nullable=False, server_default="unknown"),
        sa.Column("purchase_date", sa.Date(), nullable=True),
        sa.Column("warranty_expiry_date", sa.Date(), nullable=True),
        sa.Column("responsible_person", sa.String(length=64), nullable=True),
        sa.Column(
            "department_id",
            BigIntPK,
            sa.ForeignKey("departments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("department", sa.String(length=64), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("extra_data", JSONType, nullable=False, server_default="{}"),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            "management_port >= 1 AND management_port <= 65535", name="mgmt_port_range"
        ),
    )
    op.create_index("ix_network_devices_vendor", "network_devices", ["vendor"])
    op.create_index("ix_network_devices_model", "network_devices", ["model"])
    op.create_index("ix_network_devices_device_type", "network_devices", ["device_type"])
    op.create_index("ix_network_devices_device_role", "network_devices", ["device_role"])
    op.create_index("ix_network_devices_site_id", "network_devices", ["site_id"])
    op.create_index("ix_network_devices_site", "network_devices", ["site"])
    op.create_index("ix_network_devices_region", "network_devices", ["region"])
    op.create_index(
        "ix_network_devices_automation_platform", "network_devices", ["automation_platform"]
    )
    op.create_index("ix_network_devices_credential_id", "network_devices", ["credential_id"])
    op.create_index("ix_network_devices_status", "network_devices", ["status"])
    op.create_index("ix_network_devices_online_status", "network_devices", ["online_status"])
    op.create_index(
        "ix_network_devices_warranty_expiry_date", "network_devices", ["warranty_expiry_date"]
    )
    op.create_index(
        "ix_network_devices_responsible_person", "network_devices", ["responsible_person"]
    )
    op.create_index("ix_network_devices_department_id", "network_devices", ["department_id"])
    op.create_index("ix_network_devices_is_deleted", "network_devices", ["is_deleted"])
    op.create_index(
        "uq_network_devices_hostname_active",
        "network_devices",
        ["hostname"],
        unique=True,
        postgresql_where=sa.text("is_deleted = false"),
        sqlite_where=sa.text("is_deleted = 0"),
    )
    op.create_index(
        "uq_network_devices_mgmt_ip_active",
        "network_devices",
        ["management_ip"],
        unique=True,
        postgresql_where=sa.text("is_deleted = false"),
        sqlite_where=sa.text("is_deleted = 0"),
    )
    op.create_index(
        "uq_network_devices_sn_active",
        "network_devices",
        ["serial_number"],
        unique=True,
        postgresql_where=sa.text("serial_number IS NOT NULL AND is_deleted = false"),
        sqlite_where=sa.text("serial_number IS NOT NULL AND is_deleted = 0"),
    )
    op.create_index(
        "ix_network_devices_filter_main",
        "network_devices",
        ["is_deleted", "vendor", "device_type", "status"],
    )
    op.create_index(
        "ix_network_devices_location",
        "network_devices",
        ["is_deleted", "site_id", "building", "room"],
    )

    # 12. asset_change_logs
    op.create_table(
        "asset_change_logs",
        sa.Column("id", BigIntPK, primary_key=True, autoincrement=True),
        sa.Column(
            "device_id",
            BigIntPK,
            sa.ForeignKey("network_devices.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("device_hostname", sa.String(length=128), nullable=False),
        sa.Column("device_ip", sa.String(length=45), nullable=False),
        sa.Column("change_type", sa.String(length=32), nullable=False),
        sa.Column("changed_fields", JSONType, nullable=True),
        sa.Column("before_data", JSONType, nullable=True),
        sa.Column("after_data", JSONType, nullable=True),
        sa.Column("change_reason", sa.String(length=255), nullable=True),
        sa.Column(
            "operator_id",
            BigIntPK,
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("operator_name", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_asset_change_logs_change_type", "asset_change_logs", ["change_type"])
    op.create_index("ix_asset_change_logs_operator_id", "asset_change_logs", ["operator_id"])
    op.create_index("ix_asset_change_logs_created_at", "asset_change_logs", ["created_at"])
    op.create_index(
        "ix_asset_change_logs_device_time", "asset_change_logs", ["device_id", "created_at"]
    )

    # 13. operation_logs
    op.create_table(
        "operation_logs",
        sa.Column("id", BigIntPK, primary_key=True, autoincrement=True),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column(
            "user_id",
            BigIntPK,
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("username", sa.String(length=50), nullable=True),
        sa.Column("module", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=128), nullable=False),
        sa.Column("http_method", sa.String(length=10), nullable=False),
        sa.Column("request_path", sa.String(length=255), nullable=False),
        sa.Column("client_ip", sa.String(length=45), nullable=True),
        sa.Column("request_params", JSONType, nullable=True),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("is_success", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_operation_logs_request_id", "operation_logs", ["request_id"])
    op.create_index("ix_operation_logs_username", "operation_logs", ["username"])
    op.create_index("ix_operation_logs_module", "operation_logs", ["module"])
    op.create_index("ix_operation_logs_is_success", "operation_logs", ["is_success"])
    op.create_index("ix_operation_logs_created_at", "operation_logs", ["created_at"])
    op.create_index("ix_operation_logs_user_time", "operation_logs", ["user_id", "created_at"])

    # 14. import_tasks
    op.create_table(
        "import_tasks",
        sa.Column("id", BigIntPK, primary_key=True, autoincrement=True),
        sa.Column("task_no", sa.String(length=64), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("import_mode", sa.String(length=20), nullable=False, server_default="reject"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("success_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("failed_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("error_details", JSONType, nullable=True),
        sa.Column("staging_data", JSONType, nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "operator_id",
            BigIntPK,
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("operator_name", sa.String(length=64), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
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
    op.create_index("ix_import_tasks_task_no", "import_tasks", ["task_no"], unique=True)
    op.create_index("ix_import_tasks_status", "import_tasks", ["status"])
    op.create_index("ix_import_tasks_expires_at", "import_tasks", ["expires_at"])
    op.create_index("ix_import_tasks_operator_id", "import_tasks", ["operator_id"])


def downgrade() -> None:
    op.drop_table("import_tasks")
    op.drop_table("operation_logs")
    op.drop_table("asset_change_logs")
    op.drop_table("network_devices")
    op.drop_table("device_credentials")
    op.drop_table("refresh_tokens")
    op.drop_table("role_permissions")
    op.drop_table("user_roles")
    op.drop_table("permissions")
    op.drop_table("roles")
    op.drop_table("users")
    op.drop_table("dictionaries")
    op.drop_table("sites")
    op.drop_table("departments")
