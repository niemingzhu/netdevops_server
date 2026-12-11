from __future__ import annotations

import os
import secrets
import sys
from datetime import date
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, settings
from app.core.security import credential_cipher, hash_password
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models import (
    AssetChangeLog,
    Department,
    DeviceCredential,
    Dictionary,
    NetworkDevice,
    Permission,
    Role,
    Site,
    User,
)

DEFAULT_PERMISSIONS = [
    ("dashboard:view", "查看统计仪表盘", "menu", "/dashboard", "GET", "/api/v1/dashboard"),
    ("device:read", "查看设备资产", "menu", "/assets/devices", "GET", "/api/v1/devices"),
    ("device:create", "新增设备资产", "button", None, "POST", "/api/v1/devices"),
    ("device:update", "修改设备资产", "button", None, "PUT", "/api/v1/devices/*"),
    ("device:delete", "删除设备资产", "button", None, "DELETE", "/api/v1/devices/*"),
    ("device:import", "批量导入设备", "button", None, "POST", "/api/v1/import-export/import"),
    ("import:manage_all", "管理全部导入任务", "button", None, "*", "/api/v1/import-export/tasks"),
    ("device:export", "导出设备资产", "button", None, "POST", "/api/v1/import-export/export"),
    ("device_collection:read", "查看采集任务与指标", "menu", "/operations/device-collection", "GET", "/api/v1/device-collection/*"),
    ("device_collection:run", "执行设备状态采集", "button", None, "POST", "/api/v1/device-collection/*/run"),
    ("device_collection:manage", "管理定时巡检策略", "button", None, "*", "/api/v1/device-collection/schedules"),
    ("device_collection:cancel", "取消采集任务", "button", None, "POST", "/api/v1/device-collection/jobs/*/cancel"),
    ("user:manage", "用户管理", "menu", "/system/users", "*", "/api/v1/users"),
    ("role:manage", "角色权限管理", "menu", "/system/roles", "*", "/api/v1/roles"),
    ("log:read", "查看变更与操作日志", "menu", "/system/logs", "GET", "/api/v1/logs"),
    ("dict:manage", "数据字典管理", "menu", "/system/dicts", "*", "/api/v1/dictionaries"),
    ("org:manage", "站点与部门管理", "menu", "/system/org", "*", "/api/v1/sites"),
    ("credential:manage", "设备凭据管理", "menu", "/assets/credentials", "*", "/api/v1/credentials"),
]

DEFAULT_ROLES = {
    "super_admin": {
        "name": "超级管理员",
        "description": "拥有系统全部管理与运维权限",
        "perms": [p[0] for p in DEFAULT_PERMISSIONS],
    },
    "network_admin": {
        "name": "网络管理员",
        "description": "负责网络设备资产增删改、批量导入导出与日志查看",
        "perms": [
            "dashboard:view",
            "device:read",
            "device:create",
            "device:update",
            "device:delete",
            "device:import",
            "import:manage_all",
            "device:export",
            "device_collection:read",
            "device_collection:run",
            "device_collection:manage",
            "device_collection:cancel",
            "log:read",
            "dict:manage",
            "org:manage",
            "credential:manage",
        ],
    },
    "network_operator": {
        "name": "网络运维人员",
        "description": "查询网络设备资产并执行授权的更新与导出操作",
        "perms": [
            "dashboard:view",
            "device:read",
            "device:update",
            "device:export",
            "device_collection:read",
            "device_collection:run",
            "log:read",
        ],
    },
    "normal_user": {
        "name": "普通用户",
        "description": "仅具备仪表盘与设备资产只读查询权限",
        "perms": ["dashboard:view", "device:read"],
    },
}


def init_dictionaries(db: Session) -> None:
    items = [
        ("vendor", "Huawei", "华为 Huawei", "red", {"default_platform": "huawei"}, 1),
        ("vendor", "H3C", "华三 H3C", "blue", {"default_platform": "hp_comware"}, 2),
        ("vendor", "Cisco", "思科 Cisco", "cyan", {"default_platform": "cisco_ios"}, 3),
        ("vendor", "Ruijie", "锐捷 Ruijie", "geekblue", {"default_platform": "ruijie_os"}, 4),
        ("vendor", "Other", "其他厂商", "default", {"default_platform": "generic"}, 99),
        ("device_type", "switch", "交换机", "blue", None, 1),
        ("device_type", "router", "路由器", "purple", None, 2),
        ("device_type", "firewall", "防火墙", "volcano", None, 3),
        ("device_type", "wlc", "无线控制器", "cyan", None, 4),
        ("device_type", "ap", "无线 AP", "geekblue", None, 5),
        ("device_type", "lb", "负载均衡", "gold", None, 6),
        ("device_role", "core_switch", "核心交换机", "red", None, 1),
        ("device_role", "agg_switch", "汇聚交换机", "orange", None, 2),
        ("device_role", "access_switch", "接入交换机", "blue", None, 3),
        ("device_role", "border_router", "出口路由器", "purple", None, 4),
        ("device_role", "perimeter_fw", "边界防火墙", "volcano", None, 5),
        ("asset_status", "in_use", "在用", "green", None, 1),
        ("asset_status", "disabled", "停用", "default", None, 2),
        ("asset_status", "maintenance", "维修", "orange", None, 3),
        ("asset_status", "scrapped", "报废", "red", None, 4),
        ("online_status", "online", "在线", "green", None, 1),
        ("online_status", "offline", "离线", "red", None, 2),
        ("online_status", "unknown", "未知", "default", None, 3),
        ("mgmt_protocol", "SSH", "SSH", "green", {"default_port": 22}, 1),
        ("mgmt_protocol", "NETCONF", "NETCONF", "blue", {"default_port": 830}, 2),
        ("mgmt_protocol", "SNMP", "SNMP", "cyan", {"default_port": 161}, 3),
    ]
    for d_type, d_code, d_label, color, meta, order in items:
        exists = db.scalar(
            select(Dictionary).where(Dictionary.dict_type == d_type, Dictionary.dict_code == d_code)
        )
        if not exists:
            db.add(
                Dictionary(
                    dict_type=d_type,
                    dict_code=d_code,
                    dict_label=d_label,
                    tag_color=color,
                    extra_meta=meta,
                    sort_order=order,
                )
            )


def _seed_demo_data(db: Session, *, admin: User, dept: Department, site: Site) -> None:
    """仅限非生产环境且显式开启 SEED_DEMO_DATA=true 时写入演示设备与随机加密演示凭据"""
    cred = db.scalar(select(DeviceCredential).where(DeviceCredential.name == "开发演示SSH凭据"))
    if not cred:
        # 演示凭据使用随机口令加密落库，代码中不留固定可用口令
        cred = DeviceCredential(
            name="开发演示SSH凭据",
            auth_type="ssh_password",
            username="netops_demo",
            password_encrypted=credential_cipher.encrypt(secrets.token_urlsafe(16)),
            enable_secret_encrypted=credential_cipher.encrypt(secrets.token_urlsafe(16)),
            key_version="v1",
        )
        db.add(cred)
        db.flush()

    sample_devices = [
        ("GZ-HQ-CORE-SW01", "10.10.0.1", "Huawei", "S12700E-8", "switch", "core_switch", "huawei", "SN-HW-0001", "online"),
        ("GZ-HQ-AGG-SW01", "10.10.0.11", "H3C", "S6850-56HF", "switch", "agg_switch", "hp_comware", "SN-H3C-0011", "online"),
        ("GZ-HQ-EDGE-RT01", "10.10.0.254", "Cisco", "ASR1001-X", "router", "border_router", "cisco_xe", "SN-CS-0254", "online"),
        ("GZ-HQ-ACC-SW01", "10.10.10.11", "Ruijie", "RG-S2910-48GT4XS-E", "switch", "access_switch", "ruijie_os", "SN-RJ-1011", "offline"),
    ]
    for hostname, ip, vendor, model, d_type, d_role, platform, sn, online in sample_devices:
        exists = db.scalar(
            select(NetworkDevice).where(
                NetworkDevice.hostname == hostname, NetworkDevice.is_deleted.is_(False)
            )
        )
        if not exists:
            dev = NetworkDevice(
                hostname=hostname,
                management_ip=ip,
                vendor=vendor,
                model=model,
                device_type=d_type,
                device_role=d_role,
                automation_platform=platform,
                serial_number=sn,
                site_id=site.id,
                site=site.name,
                region=site.region,
                building="A座",
                room="3F核心机房",
                rack="A01",
                rack_position="U10-U12",
                credential_id=cred.id,
                status="in_use",
                online_status=online,
                purchase_date=date(2025, 6, 1),
                warranty_expiry_date=date(2028, 6, 1),
                responsible_person="网络运维组",
                department_id=dept.id,
                department=dept.name,
            )
            db.add(dev)
            db.flush()
            db.add(
                AssetChangeLog(
                    device_id=dev.id,
                    device_hostname=dev.hostname,
                    device_ip=dev.management_ip,
                    change_type="CREATE",
                    changed_fields=["hostname", "management_ip", "vendor", "model"],
                    before_data=None,
                    after_data={"hostname": hostname, "management_ip": ip, "vendor": vendor, "model": model},
                    change_reason="开发环境演示数据初始化",
                    operator_id=admin.id,
                    operator_name=admin.real_name,
                )
            )


def init_rbac_and_seed(
    db: Session,
    *,
    cfg: Settings | None = None,
    init_admin_password: str | None = None,
) -> None:
    active_cfg = cfg or settings

    dept = db.scalar(select(Department).where(Department.code == "NETOPS"))
    if not dept:
        dept = Department(code="NETOPS", name="网络运维部", leader="网络主管", sort_order=1)
        db.add(dept)
        db.flush()

    site = db.scalar(select(Site).where(Site.code == "GZ-HQ-DC1"))
    if not site:
        site = Site(code="GZ-HQ-DC1", name="广州总部数据中心", region="华南区", address="广州市天河区")
        db.add(site)
        db.flush()

    perm_map: dict[str, Permission] = {}
    for code, name, p_type, route, method, path in DEFAULT_PERMISSIONS:
        perm = db.scalar(select(Permission).where(Permission.code == code))
        if not perm:
            perm = Permission(
                code=code, name=name, perm_type=p_type, route_path=route, api_method=method, api_path=path
            )
            db.add(perm)
        perm_map[code] = perm
    db.flush()

    role_map: dict[str, Role] = {}
    for code, role_cfg in DEFAULT_ROLES.items():
        role = db.scalar(select(Role).where(Role.code == code))
        if not role:
            role = Role(
                code=code,
                name=role_cfg["name"],
                description=role_cfg["description"],
                is_builtin=True,
            )
            role.permissions = [perm_map[p] for p in role_cfg["perms"]]
            db.add(role)
        else:
            existing_codes = {p.code for p in role.permissions}
            for p_code in role_cfg["perms"]:
                if p_code not in existing_codes:
                    role.permissions.append(perm_map[p_code])
        role_map[code] = role
    db.flush()

    # 仅在 admin 不存在时创建，绝不在重复执行时重置已有管理员密码
    admin = db.scalar(select(User).where(User.username == "admin"))
    if not admin:
        resolved_pwd = (
            init_admin_password
            if init_admin_password is not None
            else os.getenv("INIT_ADMIN_PASSWORD")
        )
        if not resolved_pwd or len(resolved_pwd.strip()) < 8 or "CHANGE_ME" in resolved_pwd:
            raise RuntimeError(
                "初始化超级管理员必须通过环境变量 INIT_ADMIN_PASSWORD 显式提供至少 8 位高强度密码"
            )
        admin = User(
            username="admin",
            password_hash=hash_password(resolved_pwd.strip()),
            real_name="系统超级管理员",
            email="admin@netops.local",
            department_id=dept.id,
            is_superuser=True,
            is_active=True,
            must_change_password=True,
        )
        admin.roles = [role_map["super_admin"]]
        db.add(admin)
        db.flush()

    # 演示数据仅在非生产环境且显式开启 SEED_DEMO_DATA 时写入
    if active_cfg.APP_ENV != "production" and active_cfg.SEED_DEMO_DATA:
        _seed_demo_data(db, admin=admin, dept=dept, site=site)


def main() -> None:
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        init_dictionaries(db)
        init_rbac_and_seed(db)
        db.commit()
    print("[OK] 数据库字典、4个默认角色、14项权限与基础组织数据初始化完成。")


if __name__ == "__main__":
    main()
