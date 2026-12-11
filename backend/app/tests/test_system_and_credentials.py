from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import credential_cipher
from app.models.credential import DeviceCredential
from app.tests.conftest import login_and_get_headers


def test_dictionaries_sites_and_departments_crud(client: TestClient) -> None:
    admin_headers = login_and_get_headers(client, "admin", "Admin@123456")
    viewer_headers = login_and_get_headers(client, "viewer", "Viewer@123456")

    # 1. 所有登录用户均可查询启用字典项与站点/部门列表（供下拉框使用）
    vendors = client.get("/api/v1/dictionaries/type/vendor", headers=viewer_headers)
    assert vendors.status_code == 200
    assert any(item["dict_code"] == "Huawei" for item in vendors.json()["data"])

    # 普通用户无权写入字典/站点/部门 -> 403
    assert (
        client.post(
            "/api/v1/dictionaries",
            headers=viewer_headers,
            json={"dict_type": "vendor", "dict_code": "Juniper", "dict_label": "瞻博 Juniper"},
        ).status_code
        == 403
    )

    # 2. 管理员新增/更新/删除字典项
    d_create = client.post(
        "/api/v1/dictionaries",
        headers=admin_headers,
        json={"dict_type": "vendor", "dict_code": "Juniper", "dict_label": "瞻博 Juniper", "sort_order": 5},
    )
    assert d_create.status_code == 200
    dict_id = d_create.json()["data"]["id"]

    # 重复字典项 -> 409
    assert (
        client.post(
            "/api/v1/dictionaries",
            headers=admin_headers,
            json={"dict_type": "vendor", "dict_code": "Juniper", "dict_label": "重复"},
        ).status_code
        == 409
    )

    d_upd = client.put(
        f"/api/v1/dictionaries/{dict_id}",
        headers=admin_headers,
        json={"dict_label": "Juniper Networks"},
    )
    assert d_upd.status_code == 200
    assert d_upd.json()["data"]["dict_label"] == "Juniper Networks"
    assert client.delete(f"/api/v1/dictionaries/{dict_id}", headers=admin_headers).status_code == 200

    # 3. 站点 CRUD 与设备绑定删除保护
    s_create = client.post(
        "/api/v1/sites",
        headers=admin_headers,
        json={"code": "DG-DC1", "name": "东莞研发机房", "region": "华南区", "address": "东莞南城"},
    )
    assert s_create.status_code == 200
    site_id = s_create.json()["data"]["id"]

    # 绑定一台设备到该站点后，删除站点应被拦截 -> 400
    dev_resp = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json={
            "hostname": "DG-DC1-SW01",
            "management_ip": "10.66.0.1",
            "vendor": "Huawei",
            "model": "S5735",
            "device_type": "switch",
            "site_id": site_id,
        },
    )
    assert dev_resp.status_code == 200
    dev_id = dev_resp.json()["data"]["id"]
    assert dev_resp.json()["data"]["site"] == "东莞研发机房"
    assert dev_resp.json()["data"]["region"] == "华南区"

    assert client.delete(f"/api/v1/sites/{site_id}", headers=admin_headers).status_code == 400
    # 软删除设备后站点可删除
    client.delete(f"/api/v1/devices/{dev_id}", headers=admin_headers)
    assert client.delete(f"/api/v1/sites/{site_id}", headers=admin_headers).status_code == 200

    # 4. 部门父子层级与删除保护
    parent_resp = client.post(
        "/api/v1/departments",
        headers=admin_headers,
        json={"code": "IT-OPS", "name": "运维中心", "leader": "总工"},
    )
    assert parent_resp.status_code == 200
    parent_id = parent_resp.json()["data"]["id"]

    child_resp = client.post(
        "/api/v1/departments",
        headers=admin_headers,
        json={"parent_id": parent_id, "code": "IT-NET", "name": "网络运维组", "leader": "网工"},
    )
    assert child_resp.status_code == 200
    child_id = child_resp.json()["data"]["id"]

    # 存在子部门时父部门不可删除 -> 400
    assert client.delete(f"/api/v1/departments/{parent_id}", headers=admin_headers).status_code == 400
    assert client.delete(f"/api/v1/departments/{child_id}", headers=admin_headers).status_code == 200
    assert client.delete(f"/api/v1/departments/{parent_id}", headers=admin_headers).status_code == 200


def test_encrypted_credentials_masking_and_protection(
    client: TestClient, db_session: Session
) -> None:
    admin_headers = login_and_get_headers(client, "admin", "Admin@123456")
    viewer_headers = login_and_get_headers(client, "viewer", "Viewer@123456")

    # 1. 普通用户禁止访问凭据管理 -> 403
    assert client.get("/api/v1/credentials", headers=viewer_headers).status_code == 403

    # 2. 创建加密凭据，响应体仅返回 has_* 布尔标志，绝不返回明文或密文
    c_resp = client.post(
        "/api/v1/credentials",
        headers=admin_headers,
        json={
            "name": "华南核心SSH凭据",
            "auth_type": "ssh_password",
            "username": "netops_core",
            "password": "SuperSecretPassword!99",
            "enable_secret": "EnableSecret!88",
            "snmp_community": "PrivateSnmpReadOnly",
        },
    )
    assert c_resp.status_code == 200, c_resp.text
    cred_data = c_resp.json()["data"]
    cred_id = cred_data["id"]

    assert cred_data["has_password"] is True
    assert cred_data["has_enable_secret"] is True
    assert cred_data["has_snmp_community"] is True
    assert cred_data["has_ssh_private_key"] is False
    raw_text = c_resp.text
    assert "SuperSecretPassword!99" not in raw_text
    assert "EnableSecret!88" not in raw_text
    assert "PrivateSnmpReadOnly" not in raw_text
    assert "password_encrypted" not in cred_data

    # 3. 直接检查数据库，确认保存的是 Fernet 密文且可正确解密
    db_cred = db_session.scalar(select(DeviceCredential).where(DeviceCredential.id == cred_id))
    assert db_cred is not None
    assert db_cred.password_encrypted != "SuperSecretPassword!99"
    assert credential_cipher.decrypt(db_cred.password_encrypted) == "SuperSecretPassword!99"
    assert credential_cipher.decrypt(db_cred.enable_secret_encrypted) == "EnableSecret!88"

    # 4. 检查操作审计日志中已脱敏，未泄露密码明文
    logs = client.get("/api/v1/logs/operations?module=设备凭据", headers=admin_headers).json()["data"]["items"]
    assert len(logs) >= 1
    assert logs[0]["request_params"]["password"] == "******"
    assert logs[0]["request_params"]["enable_secret"] == "******"
    assert logs[0]["request_params"]["snmp_community"] == "******"

    # 5. 设备绑定该凭据时禁止删除凭据 -> 400
    dev_resp = client.post(
        "/api/v1/devices",
        headers=admin_headers,
        json={
            "hostname": "CRED-TEST-SW01",
            "management_ip": "10.77.0.1",
            "vendor": "H3C",
            "model": "S6850",
            "device_type": "switch",
            "credential_id": cred_id,
        },
    )
    assert dev_resp.status_code == 200
    dev_id = dev_resp.json()["data"]["id"]

    assert client.delete(f"/api/v1/credentials/{cred_id}", headers=admin_headers).status_code == 400

    # 解绑后可软删除
    unbind_resp = client.put(
        f"/api/v1/devices/{dev_id}",
        headers=admin_headers,
        json={"credential_id": None, "version": 1},
    )
    assert unbind_resp.status_code == 200
    assert client.delete(f"/api/v1/credentials/{cred_id}", headers=admin_headers).status_code == 200
    assert client.get(f"/api/v1/credentials/{cred_id}", headers=admin_headers).status_code == 404
