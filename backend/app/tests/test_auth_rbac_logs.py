from __future__ import annotations

from fastapi.testclient import TestClient

from app.tests.conftest import fetch_valid_captcha, login_and_get_headers


def test_login_captcha_validation_and_replay_protection(client: TestClient) -> None:
    # 1. 未提供验证码 -> 400 (code=40010)
    no_cap = client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": "Admin@123456"}
    )
    assert no_cap.status_code == 400
    assert no_cap.json()["code"] == 40010

    # 2. 获取验证码并验证 SVG Data URL 格式
    cap_resp = client.get("/api/v1/auth/captcha")
    assert cap_resp.status_code == 200
    cap_data = cap_resp.json()["data"]
    assert cap_data["captcha_id"]
    assert cap_data["image_data"].startswith("data:image/svg+xml;base64,")
    assert cap_data["expires_in"] >= 30

    # 3. 错误验证码 -> 400，且该 captcha_id 立即失效（防爆破）
    bad_cap = client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin",
            "password": "Admin@123456",
            "captcha_id": cap_data["captcha_id"],
            "captcha_code": "0000",
        },
    )
    assert bad_cap.status_code == 400
    assert bad_cap.json()["code"] == 40010

    # 4. 正确验证码登录成功，重复使用同一验证码应被拦截（防重放）
    cid, ccode = fetch_valid_captcha(client)
    ok_login = client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin",
            "password": "Admin@123456",
            "captcha_id": cid,
            "captcha_code": ccode.lower(),  # 不区分大小写
        },
    )
    assert ok_login.status_code == 200

    replay_login = client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin",
            "password": "Admin@123456",
            "captcha_id": cid,
            "captcha_code": ccode,
        },
    )
    assert replay_login.status_code == 400
    assert replay_login.json()["code"] == 40010


def test_login_refresh_me_and_change_password(client: TestClient) -> None:
    # 1. 错误密码登录（携带有效验证码）应返回 401
    cid1, ccode1 = fetch_valid_captcha(client)
    bad_resp = client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin",
            "password": "WrongPassword!",
            "captcha_id": cid1,
            "captcha_code": ccode1,
        },
    )
    assert bad_resp.status_code == 401
    assert bad_resp.json()["code"] == 40100

    # 2. 正常登录并获取双 Token
    cid2, ccode2 = fetch_valid_captcha(client)
    login_resp = client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin",
            "password": "Admin@123456",
            "captcha_id": cid2,
            "captcha_code": ccode2,
        },
    )
    assert login_resp.status_code == 200
    token_data = login_resp.json()["data"]
    assert token_data["access_token"]
    assert token_data["refresh_token"]
    headers = {"Authorization": f"Bearer {token_data['access_token']}"}

    # 3. 使用 Refresh Token 换取新 Token
    refresh_resp = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": token_data["refresh_token"]}
    )
    assert refresh_resp.status_code == 200
    assert refresh_resp.json()["data"]["access_token"]

    # 4. 不能使用 Refresh Token 直接访问受保护接口
    bad_type_resp = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token_data['refresh_token']}"}
    )
    assert bad_type_resp.status_code == 401

    # 5. 获取当前用户信息与全量权限
    me_resp = client.get("/api/v1/auth/me", headers=headers)
    assert me_resp.status_code == 200
    profile = me_resp.json()["data"]
    assert profile["username"] == "admin"
    assert "user:manage" in profile["permissions"]

    # 6. 修改个人密码并使用新密码登录
    pwd_resp = client.put(
        "/api/v1/auth/password",
        headers=headers,
        json={"old_password": "Admin@123456", "new_password": "NewAdmin@2026"},
    )
    assert pwd_resp.status_code == 200

    cid3, ccode3 = fetch_valid_captcha(client)
    relogin_resp = client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin",
            "password": "NewAdmin@2026",
            "captcha_id": cid3,
            "captcha_code": ccode3,
        },
    )
    assert relogin_resp.status_code == 200

    # 7. 退出登录
    logout_resp = client.post("/api/v1/auth/logout", headers=headers)
    assert logout_resp.status_code == 200


def test_rbac_permission_enforcement(client: TestClient) -> None:
    # 未携带 Token -> 401
    unauth = client.get("/api/v1/users")
    assert unauth.status_code == 401

    # 普通只读用户访问用户管理与日志接口 -> 403
    viewer_headers = login_and_get_headers(client, "viewer", "Viewer@123456")
    assert client.get("/api/v1/users", headers=viewer_headers).status_code == 403
    assert client.get("/api/v1/roles", headers=viewer_headers).status_code == 403
    assert client.get("/api/v1/logs/operations", headers=viewer_headers).status_code == 403


def test_user_and_role_management_and_audit_logs(client: TestClient) -> None:
    admin_headers = login_and_get_headers(client, "admin", "Admin@123456")

    # 1. 查询权限列表
    perms_resp = client.get("/api/v1/roles/permissions", headers=admin_headers)
    assert perms_resp.status_code == 200
    perms = perms_resp.json()["data"]
    assert len(perms) >= 10
    log_read_perm_id = next(p["id"] for p in perms if p["code"] == "log:read")

    # 2. 新增自定义角色并分配 log:read 权限
    role_resp = client.post(
        "/api/v1/roles",
        headers=admin_headers,
        json={
            "code": "audit_specialist",
            "name": "安全审计专员",
            "description": "负责查看操作审计日志",
            "permission_ids": [log_read_perm_id],
        },
    )
    assert role_resp.status_code == 200
    role_id = role_resp.json()["data"]["id"]

    # 3. 新增用户并绑定该角色
    user_resp = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "username": "auditor01",
            "password": "AuditUser@123",
            "real_name": "审计专员一号",
            "email": "auditor01@netops.local",
            "role_ids": [role_id],
        },
    )
    assert user_resp.status_code == 200
    user_id = user_resp.json()["data"]["id"]

    # 4. 新用户登录并验证可查看日志，但无权管理用户
    auditor_headers = login_and_get_headers(client, "auditor01", "AuditUser@123")
    logs_resp = client.get("/api/v1/logs/operations", headers=auditor_headers)
    assert logs_resp.status_code == 200
    assert logs_resp.json()["data"]["total"] >= 3
    assert client.get("/api/v1/users", headers=auditor_headers).status_code == 403

    # 5. 验证审计日志中的密码字段已自动脱敏
    items = logs_resp.json()["data"]["items"]
    create_user_log = next(i for i in items if "新增用户: auditor01" in i["action"])
    assert create_user_log["request_params"]["password"] == "******"

    # 6. 禁用该用户，验证无法再登录或使用原 Token
    disable_resp = client.patch(
        f"/api/v1/users/{user_id}/status",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert disable_resp.status_code == 200
    assert client.get("/api/v1/logs/operations", headers=auditor_headers).status_code == 403
    cid4, ccode4 = fetch_valid_captcha(client)
    assert (
        client.post(
            "/api/v1/auth/login",
            json={
                "username": "auditor01",
                "password": "AuditUser@123",
                "captcha_id": cid4,
                "captcha_code": ccode4,
            },
        ).status_code
        == 403
    )

    # 7. 角色仍绑定用户时不允许删除；解绑角色后可删除
    del_blocked = client.delete(f"/api/v1/roles/{role_id}", headers=admin_headers)
    assert del_blocked.status_code == 400

    unbind_resp = client.put(
        f"/api/v1/users/{user_id}",
        headers=admin_headers,
        json={"role_ids": []},
    )
    assert unbind_resp.status_code == 200

    del_ok = client.delete(f"/api/v1/roles/{role_id}", headers=admin_headers)
    assert del_ok.status_code == 200
