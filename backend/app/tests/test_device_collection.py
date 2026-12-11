from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.collectors import (
    CollectionAuthError,
    CollectionResult,
    CollectionTimeoutError,
    CollectorFactory,
    CollectorTarget,
    DecryptedCredentials,
)
from app.collectors.oids import oid_registry
from app.collectors.parsers import CiscoParser, H3CParser, HuaweiParser, RuijieParser
from app.collectors.snmp_collector import SnmpCollector
from app.core.device_lock import device_collection_lock
from app.models import (
    AssetChangeLog,
    DeviceCollectionJob,
    DeviceCollectionSchedule,
    DeviceCredential,
    DeviceMetric,
    NetworkDevice,
)
from app.services.collection_schedule_service import CollectionScheduleService, compute_next_run_at
from app.services.device_collection_service import DeviceCollectionService
from app.tests.conftest import login_and_get_headers


# ==================== 1. 多厂商 TextFSM 解析与边界测试 ====================
def test_multi_vendor_textfsm_parsers_and_edge_cases() -> None:
    # Huawei VRP 真实格式样本
    hw = HuaweiParser()
    hw_ver = hw.parse_version(
        "Huawei Versatile Routing Platform Software\n"
        "VRP (R) software, Version 5.170 (S5735 V200R022C00SPC500)\n"
        "HUAWEI S5735-L48T4S-A1 Routing Switch uptime is 12 weeks, 3 days\n"
        "PCB Version : VER.B\n"
    )
    assert hw_ver["model"] == "S5735-L48T4S-A1"
    assert hw_ver["software_version"] == "V200R022C00SPC500"
    assert hw_ver["hardware_version"] == "VER.B"
    assert hw.parse_serial("ESN of slot 0: 2102353ABC10M1000123\n") == "2102353ABC10M1000123"
    assert hw.parse_cpu("CPU Usage            : 23% Max: 45%\n") == 23.0
    assert hw.parse_memory("Memory Using Percentage Is: 48%\n") == 48.0
    assert (
        hw.parse_memory("System Total Memory Is: 1000000 bytes\nTotal Memory Used Is: 250000 bytes\n")
        == 25.0
    )

    # H3C Comware 真实格式样本
    h3c = H3CParser()
    h3c_ver = h3c.parse_version(
        "H3C Comware Software, Version 7.1.070, Release 6635P01\n"
        "H3C S6850-56HF uptime is 5 weeks, 1 day\n"
        "Hardware Version is REV.C\n"
    )
    assert h3c_ver["model"] == "S6850-56HF"
    assert "7.1.070" in (h3c_ver["software_version"] or "")
    assert h3c.parse_serial("DEVICE_NAME          : S6850-56HF\nDEVICE_SERIAL_NUMBER : 219801A123456\n") == "219801A123456"
    assert h3c.parse_cpu("  12% in last 5 seconds\n  18% in last 1 minute\n  15% in last 5 minutes\n") == 18.0
    assert h3c.parse_memory("Mem:   2048000   1024000   1024000   0   0   50.0%\n") == 50.0

    # Cisco IOS / IOS-XE 真实格式样本
    cisco = CiscoParser()
    c_ver = cisco.parse_version(
        "Cisco IOS XE Software, Version 17.06.04,\n"
        "cisco C9300-48P (X86_64_LINUX_IOSD-UNIVERSALK9-M) processor\n"
        "Processor board ID FCW2345G0AB\n"
    )
    assert c_ver["model"] == "C9300-48P"
    assert c_ver["software_version"] == "17.06.04"
    assert c_ver["serial_number"] == "FCW2345G0AB"
    assert (
        cisco.parse_cpu("CPU utilization for five seconds: 11%/2%; one minute: 14%; five minutes: 12%\n")
        == 14.0
    )
    assert (
        cisco.parse_memory("Processor Pool Total: 1000000000 Used: 400000000 Free: 600000000\n")
        == 40.0
    )

    # Ruijie RGOS 真实格式样本
    rj = RuijieParser()
    rj_ver = rj.parse_version(
        "System description      : Ruijie High-density Switch (RG-S2910-48GT4XS-E)\n"
        "System hardware version : 1.01\n"
        "System version          : RGOS 11.4(1)B70\n"
        "System serial number    : G1Q9012345678\n"
    )
    assert rj_ver["model"] == "RG-S2910-48GT4XS-E"
    assert rj_ver["serial_number"] == "G1Q9012345678"
    assert (
        rj.parse_cpu(
            "CPU utilization in five seconds: 9%\n"
            "CPU utilization in one minute: 16%\n"
            "CPU utilization in five minutes: 15%\n"
        )
        == 16.0
    )
    assert (
        rj.parse_memory("System Memory: 512000KB total, 256000KB used, 256000KB free, 50.0% used\n")
        == 50.0
    )

    # 异常输出、不支持命令与总内存为 0 边界防护
    assert hw.parse_cpu("Error: Unrecognized command found at '^' position.\n") is None
    assert cisco.parse_memory("Processor Pool Total: 0 Used: 0 Free: 0\n") is None
    assert rj.parse_cpu("") is None


# ==================== 2. SNMP OID Profile 匹配与部分成功容错 ====================
def test_snmp_oid_registry_and_partial_collection(monkeypatch) -> None:
    assert oid_registry.match("Huawei")[0].name == "huawei_vrp_default"
    assert oid_registry.match("H3C")[0].name == "h3c_comware_default"
    assert oid_registry.match("Cisco")[0].name == "cisco_ios_default"
    assert oid_registry.match("Ruijie")[0].name == "ruijie_rgos_default"

    collector = SnmpCollector()

    async def _fake_get_many(self, engine, auth_data, transport, oids):
        return {"1.3.6.1.2.1.1.1.0": "Huawei VRP", "1.3.6.1.2.1.1.5.0": "HW-SW01"}

    async def _fake_walk(self, engine, auth_data, transport, oid_prefix, *, numeric_only=False, max_rows=16):
        if oid_prefix.endswith(".5"):  # CPU OID 支持
            return "37"
        if oid_prefix.endswith(".11"):  # Serial OID 支持
            return "SN-SNMP-001"
        return None  # 内存 OID 不支持 -> 应返回 partial 而不是整体 failed

    monkeypatch.setattr(SnmpCollector, "_snmp_get_many", _fake_get_many)
    monkeypatch.setattr(SnmpCollector, "_snmp_walk_first_value", _fake_walk)

    target = CollectorTarget(
        device_id=1,
        hostname="HW-SW01",
        management_ip="10.50.0.1",
        vendor="Huawei",
        management_protocol="SNMP",
        management_port=161,
        automation_platform="huawei",
        model="S5735",
        software_version=None,
        collection_method="snmp_v2c",
        credentials=DecryptedCredentials(auth_type="snmp_v2c", snmp_community="public_ro"),
    )
    res = collector.collect(target)
    assert res.online_status == "online"
    assert res.collection_status == "partial"
    assert res.cpu_usage == 37.0
    assert res.memory_usage is None
    assert res.serial_number == "SN-SNMP-001"


# ==================== 3. 采集服务业务规则、乐观锁与字段来源保护 ====================
def test_collection_service_rules_locks_and_field_sources(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    device_collection_lock.reset_memory()
    admin_headers = login_and_get_headers(client, "admin", "Admin@123456")

    # 创建凭据与设备
    cred_resp = client.post(
        "/api/v1/credentials",
        headers=admin_headers,
        json={
            "name": "COL-SSH-CRED",
            "auth_type": "ssh_password",
            "username": "netops",
            "password": "SecretPassword!123",
        },
    )
    assert cred_resp.status_code == 200
    cred_id = cred_resp.json()["data"]["id"]

    dev_resp = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json={
            "hostname": "COL-HW-01",
            "management_ip": "10.60.0.1",
            "vendor": "Huawei",
            "model": "ManualModel-S5735",
            "device_type": "switch",
            "credential_id": cred_id,
        },
    )
    assert dev_resp.status_code == 200
    dev_id = dev_resp.json()["data"]["id"]
    orig_updated_at = dev_resp.json()["data"]["updated_at"]

    # 3a. 模拟采集成功：更新 CPU/内存/在线状态与未人工锁定的 software_version/serial_number，但不覆盖人工确认的 model
    fake_collector = MagicMock()
    fake_collector.collect.return_value = CollectionResult(
        online_status="online",
        collection_status="success",
        collection_method="netmiko_textfsm",
        model="AutoModel-ShouldNotOverwrite",
        software_version="V200R022C00",
        serial_number="SN-AUTO-001",
        cpu_usage=32.5,
        memory_usage=58.2,
    )
    monkeypatch.setattr(
        CollectorFactory, "resolve", classmethod(lambda cls, target: (fake_collector, "netmiko_textfsm"))
    )

    svc = DeviceCollectionService(db_session)
    res = svc.collect_device(dev_id, collection_method="netmiko_textfsm", retry_times=0)
    assert res.collection_status == "success"

    dev = db_session.query(NetworkDevice).filter(NetworkDevice.id == dev_id).one()
    assert dev.cpu_usage == 32.5
    assert dev.memory_usage == 58.2
    assert dev.online_status == "online"
    assert dev.collection_status == "success"
    assert dev.model == "ManualModel-S5735"  # 人工字段受保护
    assert dev.software_version == "V200R022C00"  # 空字段被自动补齐
    assert dev.serial_number == "SN-AUTO-001"
    assert dev.field_sources.get("software_version") == "auto"
    assert dev.field_sources.get("model") == "manual"
    assert db_session.query(DeviceMetric).filter(DeviceMetric.device_id == dev_id).count() == 1

    # 3b. 仅指标变化（无资产字段变更）时，不得改变 updated_at 与 version
    ver_before_tick = dev.version
    updated_before_tick = dev.updated_at
    fake_collector.collect.return_value = CollectionResult(
        online_status="online",
        collection_status="success",
        collection_method="netmiko_textfsm",
        cpu_usage=41.0,
        memory_usage=61.5,
    )
    svc.collect_device(dev_id, collection_method="netmiko_textfsm", retry_times=0)
    db_session.refresh(dev)
    assert dev.cpu_usage == 41.0
    assert dev.version == ver_before_tick
    assert dev.updated_at == updated_before_tick

    # 3c. SSH 认证失败 -> 不应将设备判为离线，且不清空历史有效 CPU/内存
    fake_collector.collect.side_effect = CollectionAuthError("SSH 认证失败")
    res_auth = svc.collect_device(dev_id, collection_method="netmiko_textfsm", retry_times=0)
    assert res_auth.error_type == "auth_failed"
    db_session.refresh(dev)
    assert dev.online_status == "online"  # 认证失败不判离线
    assert dev.cpu_usage == 41.0  # 历史指标保留
    assert dev.collection_status == "failed"

    # 3d. SSH 连接超时 -> 判定离线，但仍保留历史有效指标与资产字段
    fake_collector.collect.side_effect = CollectionTimeoutError("SSH 连接超时")
    res_to = svc.collect_device(dev_id, collection_method="netmiko_textfsm", retry_times=0)
    assert res_to.error_type == "timeout"
    db_session.refresh(dev)
    assert dev.online_status == "offline"
    assert dev.cpu_usage == 41.0
    assert dev.model == "ManualModel-S5735"

    # 3e. 设备级互斥锁防并发重入
    token = device_collection_lock.acquire(dev_id, ttl_seconds=30)
    assert token is not None
    locked_res = svc.collect_device(dev_id, collection_method="netmiko_textfsm", retry_times=0)
    assert locked_res.error_type == "locked"
    assert device_collection_lock.release(dev_id, token) is True
    assert orig_updated_at is not None


# ==================== 4. 异步任务 API、权限隔离、取消与定时巡检全流程 ====================
def test_collection_jobs_schedules_api_and_rbac(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    admin_headers = login_and_get_headers(client, "admin", "Admin@123456")
    viewer_headers = login_and_get_headers(client, "viewer", "Viewer@123456")

    # 创建两台测试设备
    dev_ids = []
    for idx in (1, 2):
        r = client.post(
            "/api/v1/devices",
            headers=admin_headers,
            json={
                "hostname": f"JOB-SW-0{idx}",
                "management_ip": f"10.61.0.{idx}",
                "vendor": "H3C",
                "model": "S6850",
                "device_type": "switch",
            },
        )
        assert r.status_code == 200
        dev_ids.append(r.json()["data"]["id"])

    # 普通只读用户无权访问采集任务与触发采集 (403)
    assert client.get("/api/v1/device-collection/jobs", headers=viewer_headers).status_code == 403
    assert (
        client.post(f"/api/v1/device-collection/devices/{dev_ids[0]}/run", headers=viewer_headers).status_code
        == 403
    )

    # Mock Celery 异步派发，验证接口立即返回 task_id 且不阻塞
    from app.services.collection_job_service import CollectionJobService

    dispatched_jobs: list[int] = []

    def _fake_dispatch(self, job_id, **kwargs):
        dispatched_jobs.append(job_id)
        return f"celery-mock-{job_id}"

    monkeypatch.setattr(CollectionJobService, "_dispatch_job_to_celery", _fake_dispatch)

    # 1. 单台采集任务创建 + 防重复提交 (409)
    single_resp = client.post(
        f"/api/v1/device-collection/devices/{dev_ids[0]}/run",
        headers=admin_headers,
        json={"collection_method": "auto"},
    )
    assert single_resp.status_code == 200
    job1 = single_resp.json()["data"]
    assert job1["task_type"] == "single"
    assert job1["status"] == "pending"
    assert job1["id"] in dispatched_jobs

    dup_single = client.post(
        f"/api/v1/device-collection/devices/{dev_ids[0]}/run",
        headers=admin_headers,
        json={"collection_method": "auto"},
    )
    assert dup_single.status_code == 409

    # 2. 取消任务
    cancel_resp = client.post(
        f"/api/v1/device-collection/jobs/{job1['id']}/cancel", headers=admin_headers
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["data"]["status"] == "cancelled"

    # 3. 批量采集 + 全量采集 + 概览与明细查询
    batch_resp = client.post(
        "/api/v1/device-collection/batch",
        headers=admin_headers,
        json={"device_ids": dev_ids, "collection_method": "auto"},
    )
    assert batch_resp.status_code == 200
    batch_job = batch_resp.json()["data"]
    assert batch_job["total_count"] == 2

    items_resp = client.get(
        f"/api/v1/device-collection/jobs/{batch_job['id']}/items", headers=admin_headers
    )
    assert items_resp.status_code == 200
    assert items_resp.json()["data"]["total"] == 2

    all_resp = client.post("/api/v1/device-collection/all/run", headers=admin_headers, json={})
    assert all_resp.status_code == 200
    assert all_resp.json()["data"]["total_count"] >= 2

    ov_resp = client.get("/api/v1/device-collection/overview", headers=admin_headers)
    assert ov_resp.status_code == 200
    assert ov_resp.json()["data"]["total_devices"] >= 2

    # 4. 定时巡检策略 CRUD、Cron 校验、启停、立即执行与防重叠触发
    bad_cron = client.post(
        "/api/v1/device-collection/schedules",
        headers=admin_headers,
        json={
            "name": "非法Cron策略",
            "schedule_type": "cron",
            "cron_expression": "not-a-cron",
            "device_scope": {"scope_type": "all"},
        },
    )
    assert bad_cron.status_code == 422

    sch_resp = client.post(
        "/api/v1/device-collection/schedules",
        headers=admin_headers,
        json={
            "name": "H3C每30分钟巡检",
            "schedule_type": "interval",
            "interval_seconds": 1800,
            "timezone": "Asia/Shanghai",
            "collection_method": "auto",
            "device_scope": {"scope_type": "vendor", "vendor": "H3C"},
        },
    )
    assert sch_resp.status_code == 200
    sch_id = sch_resp.json()["data"]["id"]
    assert sch_resp.json()["data"]["next_run_at"] is not None

    # 停用与重新启用
    dis_resp = client.post(
        f"/api/v1/device-collection/schedules/{sch_id}/disable", headers=admin_headers
    )
    assert dis_resp.status_code == 200
    assert dis_resp.json()["data"]["enabled"] is False

    en_resp = client.post(
        f"/api/v1/device-collection/schedules/{sch_id}/enable", headers=admin_headers
    )
    assert en_resp.status_code == 200
    assert en_resp.json()["data"]["enabled"] is True

    # 立即执行一次，随后验证重叠保护（上一轮任务仍为 pending 时再次调度应跳过）
    run_sch = client.post(f"/api/v1/device-collection/schedules/{sch_id}/run", headers=admin_headers)
    assert run_sch.status_code == 200

    sch_obj = db_session.query(DeviceCollectionSchedule).filter(DeviceCollectionSchedule.id == sch_id).one()
    sch_obj.next_run_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    # 由于已有 pending 任务，dispatch_due_schedules 应推进 next_run_at 但不重复派发新任务
    triggered = CollectionScheduleService(db_session).dispatch_due_schedules()
    assert triggered == []
    db_session.refresh(sch_obj)
    assert sch_obj.next_run_at is not None

    # 删除策略
    del_sch = client.delete(f"/api/v1/device-collection/schedules/{sch_id}", headers=admin_headers)
    assert del_sch.status_code == 200

    # 验证 Cron 计算支持时区
    next_cron = compute_next_run_at(
        schedule_type="cron",
        interval_seconds=None,
        cron_expression="0 2 * * *",
        tz_name="Asia/Shanghai",
    )
    assert next_cron.tzinfo == timezone.utc

    # 历史指标清理验证
    old_metric = DeviceMetric(
        device_id=dev_ids[0],
        cpu_usage=10.0,
        memory_usage=20.0,
        online_status="online",
        collected_at=datetime.now(timezone.utc) - timedelta(days=120),
        collection_method="auto",
        collection_status="success",
    )
    db_session.add(old_metric)
    db_session.commit()
    deleted_cnt = DeviceCollectionService(db_session).cleanup_expired_metrics(retention_days=90)
    assert deleted_cnt >= 1
