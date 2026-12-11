from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.device import NetworkDevice
from app.models.organization import Department, Site
from app.repositories.device_repo import DeviceRepository
from app.services.device_service import DeviceService
from app.tests.conftest import login_and_get_headers


def _make_device_payload(
    hostname: str,
    ip: str,
    *,
    vendor: str = "Huawei",
    model: str = "S5735-L48T4S-A1",
    device_type: str = "switch",
    device_role: str = "access_switch",
    site: str = "广州总部",
    region: str = "华南区",
    department: str = "网络运维部",
    status: str = "in_use",
    online_status: str = "online",
    responsible_person: str = "张工",
    serial_number: str | None = None,
    warranty_expiry_date: str | None = None,
) -> dict:
    return {
        "hostname": hostname,
        "management_ip": ip,
        "vendor": vendor,
        "model": model,
        "device_type": device_type,
        "device_role": device_role,
        "site": site,
        "region": region,
        "building": "A座",
        "room": "3F机房",
        "rack": "A01",
        "rack_position": "U10",
        "serial_number": serial_number,
        "software_version": "V200R022C00",
        "hardware_version": "VER.B",
        "management_protocol": "SSH",
        "management_port": 22,
        "status": status,
        "online_status": online_status,
        "responsible_person": responsible_person,
        "department": department,
        "warranty_expiry_date": warranty_expiry_date,
    }


def test_device_crud_optimistic_lock_and_change_logs(client: TestClient) -> None:
    admin_headers = login_and_get_headers(client, "admin", "Admin@123456")

    # 1. 非法 IP 地址校验 -> 422
    bad_ip_resp = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json=_make_device_payload("BAD-IP-SW01", "999.10.1.1"),
    )
    assert bad_ip_resp.status_code == 422

    # 2. 正常新增设备
    create_resp = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json=_make_device_payload(
            "GZ-CORE-SW01", "10.20.0.1", serial_number="SN-2026-0001"
        ),
    )
    assert create_resp.status_code == 200, create_resp.text
    dev = create_resp.json()["data"]
    dev_id = dev["id"]
    assert dev["version"] == 1
    assert "password_encrypted" not in dev

    # 3. 重复 hostname / management_ip / serial_number -> 409
    dup_host = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json=_make_device_payload("GZ-CORE-SW01", "10.20.0.2"),
    )
    assert dup_host.status_code == 409

    dup_ip = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json=_make_device_payload("GZ-CORE-SW02", "10.20.0.1"),
    )
    assert dup_ip.status_code == 409

    dup_sn = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json=_make_device_payload("GZ-CORE-SW03", "10.20.0.3", serial_number="SN-2026-0001"),
    )
    assert dup_sn.status_code == 409

    # 4. 查询详情
    detail_resp = client.get(f"/api/v1/devices/{dev_id}", headers=admin_headers)
    assert detail_resp.status_code == 200
    assert detail_resp.json()["data"]["hostname"] == "GZ-CORE-SW01"

    # 5. 修改设备（正确 version=1）-> version 递增为 2，且自动生成 UPDATE 变更记录
    upd_resp = client.put(
        f"/api/v1/devices/{dev_id}",
        headers=admin_headers,
        json={
            "rack": "B08",
            "software_version": "V200R023C00",
            "version": 1,
            "change_reason": "机柜搬迁与固件升级",
        },
    )
    assert upd_resp.status_code == 200
    updated = upd_resp.json()["data"]
    assert updated["version"] == 2
    assert updated["rack"] == "B08"

    # 6. 乐观锁冲突：携带过期 version=1 再次提交 -> 409
    stale_resp = client.put(
        f"/api/v1/devices/{dev_id}",
        headers=admin_headers,
        json={"rack": "C01", "version": 1},
    )
    assert stale_resp.status_code == 409

    # 7. 校验 asset_change_logs 精确记录变更前后 Diff
    logs_resp = client.get(
        f"/api/v1/logs/asset-changes?device_id={dev_id}", headers=admin_headers
    )
    assert logs_resp.status_code == 200
    logs = logs_resp.json()["data"]["items"]
    assert len(logs) == 2
    latest = logs[0]
    assert latest["change_type"] == "UPDATE"
    assert set(latest["changed_fields"]) == {"rack", "software_version"}
    assert latest["before_data"]["rack"] == "A01"
    assert latest["after_data"]["rack"] == "B08"

    # 8. 软删除设备 -> 查询返回 404，但同 hostname/IP 可重新录入
    del_resp = client.delete(f"/api/v1/devices/{dev_id}?reason=下线报废", headers=admin_headers)
    assert del_resp.status_code == 200
    assert client.get(f"/api/v1/devices/{dev_id}", headers=admin_headers).status_code == 404

    recreate_resp = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json=_make_device_payload("GZ-CORE-SW01", "10.20.0.1", serial_number="SN-2026-0001"),
    )
    assert recreate_resp.status_code == 200


def test_device_filtering_sorting_pagination_and_batch_delete(client: TestClient) -> None:
    admin_headers = login_and_get_headers(client, "admin", "Admin@123456")
    viewer_headers = login_and_get_headers(client, "viewer", "Viewer@123456")

    expiring_soon = (date.today() + timedelta(days=15)).isoformat()
    devices_seed = [
        _make_device_payload(
            "GZ-SW-01",
            "10.1.1.1",
            vendor="Huawei",
            model="CE6865",
            device_type="switch",
            device_role="core_switch",
            site="广州总部",
            region="华南区",
            department="基础网络组",
            status="in_use",
            online_status="online",
            responsible_person="李工",
            warranty_expiry_date=expiring_soon,
        ),
        _make_device_payload(
            "DG-SW-02",
            "10.1.2.2",
            vendor="H3C",
            model="S6850",
            device_type="switch",
            device_role="agg_switch",
            site="东莞分部",
            region="华南区",
            department="办公网组",
            status="maintenance",
            online_status="offline",
            responsible_person="王工",
        ),
        _make_device_payload(
            "SH-FW-01",
            "10.2.1.1",
            vendor="Cisco",
            model="FPR2130",
            device_type="firewall",
            device_role="perimeter_fw",
            site="上海数据中心",
            region="华东区",
            department="安全运维组",
            status="in_use",
            online_status="online",
            responsible_person="赵工",
        ),
    ]
    created_ids: list[int] = []
    for item in devices_seed:
        r = client.post("/api/v1/devices", headers=admin_headers, json=item)
        assert r.status_code == 200
        created_ids.append(r.json()["data"]["id"])

    # 普通只读用户可查询列表与统计，但无权新增/删除
    assert client.get("/api/v1/devices", headers=viewer_headers).status_code == 200
    assert client.get("/api/v1/devices/statistics", headers=viewer_headers).status_code == 200
    assert (
        client.post(
            "/api/v1/devices",
            headers=viewer_headers,
            json=_make_device_payload("NO-PERM-SW", "10.9.9.9"),
        ).status_code
        == 403
    )

    # 多条件组合筛选 + 分页总数校验
    filt = client.get(
        "/api/v1/devices?region=华南&device_type=switch&sort_by=hostname&sort_order=asc&page=1&page_size=1",
        headers=admin_headers,
    )
    assert filt.status_code == 200
    data = filt.json()["data"]
    assert data["total"] == 2
    assert len(data["items"]) == 1
    assert data["items"][0]["hostname"] == "DG-SW-02"

    # 非法排序字段应被白名单拦截 -> 400
    bad_sort = client.get(
        "/api/v1/devices?sort_by=id;DROP TABLE network_devices", headers=admin_headers
    )
    assert bad_sort.status_code == 400
    assert bad_sort.json()["code"] == 40030

    # 设备统计与仪表盘数据准确性验证
    stats = client.get("/api/v1/devices/statistics", headers=admin_headers).json()["data"]
    assert stats["total"] == 3
    assert stats["online_count"] == 2
    assert stats["offline_count"] == 1
    assert stats["warranty_expiring_30d"] == 1

    overview = client.get("/api/v1/dashboard/overview", headers=viewer_headers).json()["data"]
    assert overview["total_devices"] == 3
    assert overview["in_use_devices"] == 2
    assert overview["maintenance_devices"] == 1
    assert overview["recent_changes_7d"] >= 3

    charts = client.get("/api/v1/dashboard/charts", headers=viewer_headers).json()["data"]
    assert len(charts["change_trend_7d"]) == 7
    assert {b["name"] for b in charts["by_vendor"]} == {"Huawei", "H3C", "Cisco"}

    recent = client.get("/api/v1/dashboard/recent-changes?limit=5", headers=viewer_headers)
    assert recent.status_code == 200
    assert len(recent.json()["data"]) == 3

    # 批量删除（含一个不存在的 ID）
    batch_resp = client.post(
        "/api/v1/devices/batch-delete",
        headers=admin_headers,
        json={"device_ids": [created_ids[0], created_ids[1], 999999], "reason": "批量清理"},
    )
    assert batch_resp.status_code == 200
    batch_data = batch_resp.json()["data"]
    assert batch_data["deleted_count"] == 2
    assert batch_data["not_found_ids"] == [999999]

    after_stats = client.get("/api/v1/devices/statistics", headers=admin_headers).json()["data"]
    assert after_stats["total"] == 1


def test_device_atomic_optimistic_lock_integrity_and_reference_validation(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    admin_headers = login_and_get_headers(client, "admin", "Admin@123456")

    # 1. 创建基础测试设备
    create_resp = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json=_make_device_payload("LOCK-TEST-SW01", "10.30.0.1", serial_number="SN-LOCK-01"),
    )
    assert create_resp.status_code == 200, create_resp.text
    dev_id = create_resp.json()["data"]["id"]

    # 2. 更新接口强制要求 version，不传返回 422
    no_ver = client.put(
        f"/api/v1/devices/{dev_id}",
        headers=admin_headers,
        json={"rack": "B01"},
    )
    assert no_ver.status_code == 422

    # 3. 验证数据库级原子乐观锁：模拟在应用层检查之后、数据库原子 UPDATE 之前版本已被并发修改
    repo = DeviceRepository(db_session)
    assert repo.atomic_update_with_version(dev_id, expected_version=1, values={"rack": "Z01"}) == 1
    db_session.commit()
    # 再次以旧版本 1 原子更新，影响行数必为 0
    assert repo.atomic_update_with_version(dev_id, expected_version=1, values={"rack": "Z02"}) == 0
    db_session.rollback()

    # 通过 API 提交过期 version=1 -> 409
    stale = client.put(
        f"/api/v1/devices/{dev_id}",
        headers=admin_headers,
        json={"rack": "Z03", "version": 1},
    )
    assert stale.status_code == 409

    # 4. 并发唯一性竞争窗口：绕过前置 _check_uniqueness 触发数据库 IntegrityError -> 应转换为 HTTP 409
    monkeypatch.setattr(DeviceService, "_check_uniqueness", lambda self, **kwargs: None)
    race_dup = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json=_make_device_payload("LOCK-TEST-SW01", "10.30.0.2"),
    )
    assert race_dup.status_code == 409
    assert "设备名称" in race_dup.json()["message"]

    # 5. 主数据与字典关联校验
    # 5a. 不存在的站点 / 部门 / 凭据
    bad_site = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json={**_make_device_payload("REF-SW01", "10.30.0.11"), "site_id": 99999},
    )
    assert bad_site.status_code == 400
    assert bad_site.json()["code"] == 40031

    bad_dept = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json={**_make_device_payload("REF-SW02", "10.30.0.12"), "department_id": 99999},
    )
    assert bad_dept.status_code == 400
    assert bad_dept.json()["code"] == 40032

    bad_cred = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json={**_make_device_payload("REF-SW03", "10.30.0.13"), "credential_id": 99999},
    )
    assert bad_cred.status_code == 400
    assert bad_cred.json()["code"] == 40033

    # 5b. 已停用的站点与部门不允许绑定
    inactive_site = Site(code="DIS-SITE", name="停用站点", is_active=False)
    inactive_dept = Department(code="DIS-DEPT", name="停用部门", is_active=False)
    db_session.add_all([inactive_site, inactive_dept])
    db_session.commit()

    dis_site_resp = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json={**_make_device_payload("REF-SW04", "10.30.0.14"), "site_id": inactive_site.id},
    )
    assert dis_site_resp.status_code == 400
    assert dis_site_resp.json()["code"] == 40031

    dis_dept_resp = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json={**_make_device_payload("REF-SW05", "10.30.0.15"), "department_id": inactive_dept.id},
    )
    assert dis_dept_resp.status_code == 400
    assert dis_dept_resp.json()["code"] == 40032

    # 5c. 非法字典编码拦截
    bad_vendor = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json=_make_device_payload("REF-SW06", "10.30.0.16", vendor="UnknownVendor"),
    )
    assert bad_vendor.status_code == 400
    assert bad_vendor.json()["code"] == 40034

    # 确认数据库未写入脏数据
    assert db_session.query(NetworkDevice).filter(NetworkDevice.hostname == "REF-SW06").count() == 0
