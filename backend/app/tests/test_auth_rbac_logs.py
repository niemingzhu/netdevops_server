from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from jose import jwt

from app.core.captcha import CaptchaStore, RedisCaptchaBackend
from app.core.config import settings
from app.core.security import decode_token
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

    # 2. 正常登录并获取 Access Token（Refresh Token 仅通过 HttpOnly Cookie 下发，不出现在 JSON 体）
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
    assert "refresh_token" not in token_data
    refresh_cookie = login_resp.cookies.get(settings.REFRESH_COOKIE_NAME)
    csrf_cookie = login_resp.cookies.get(settings.CSRF_COOKIE_NAME)
    assert refresh_cookie
    assert csrf_cookie
    headers = {"Authorization": f"Bearer {token_data['access_token']}"}

    # 3. 使用 HttpOnly Cookie + CSRF Header 换取新 Access Token（响应体同样不含 refresh_token）
    refresh_resp = client.post(
        "/api/v1/auth/refresh",
        json={},
        headers={settings.CSRF_HEADER_NAME: csrf_cookie},
    )
    assert refresh_resp.status_code == 200
    refresh_data = refresh_resp.json()["data"]
    assert refresh_data["access_token"]
    assert "refresh_token" not in refresh_data

    # 4. 不能使用 Refresh Token 直接访问受保护接口
    bad_type_resp = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {refresh_cookie}"}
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


def test_refresh_token_rotation_reuse_detection_and_logout_revocation(client: TestClient) -> None:
    # 1. 正常登录获取初始会话（RT1 仅存在于 HttpOnly Cookie 中）
    cid, ccode = fetch_valid_captcha(client)
    login_resp = client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin",
            "password": "Admin@123456",
            "captcha_id": cid,
            "captcha_code": ccode,
        },
        headers={"User-Agent": "PytestBrowser/1.0"},
    )
    assert login_resp.status_code == 200
    assert "refresh_token" not in login_resp.json()["data"]
    rt1 = login_resp.cookies.get(settings.REFRESH_COOKIE_NAME)
    assert rt1

    # 2. 使用 RT1 轮换获取 RT2（响应体不暴露 refresh_token）
    r1 = client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert r1.status_code == 200
    assert "refresh_token" not in r1.json()["data"]
    rt2 = r1.cookies.get(settings.REFRESH_COOKIE_NAME)
    assert rt2 and rt2 != rt1

    # 3. 故意重放已使用过的 RT1 -> 应被拦截(401)并级联吊销整个会话家族（连带 RT2 一起失效）
    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert replay.status_code == 401
    assert "重放" in replay.json()["message"]

    r2_after_replay = client.post("/api/v1/auth/refresh", json={"refresh_token": rt2})
    assert r2_after_replay.status_code == 401

    # 4. 重新登录获取新会话 (AT3 / RT3)，退出登录后 RT3 不得再刷新
    cid2, ccode2 = fetch_valid_captcha(client)
    login2 = client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin",
            "password": "Admin@123456",
            "captcha_id": cid2,
            "captcha_code": ccode2,
        },
    )
    assert login2.status_code == 200
    at3 = login2.json()["data"]["access_token"]
    rt3 = login2.cookies.get(settings.REFRESH_COOKIE_NAME)
    assert rt3

    logout_resp = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {at3}"},
        json={"refresh_token": rt3},
    )
    assert logout_resp.status_code == 200

    refresh_after_logout = client.post("/api/v1/auth/refresh", json={"refresh_token": rt3})
    assert refresh_after_logout.status_code == 401


def test_jwt_issuer_and_audience_claims_enforced(client: TestClient) -> None:
    cid, ccode = fetch_valid_captcha(client)
    login_resp = client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin",
            "password": "Admin@123456",
            "captcha_id": cid,
            "captcha_code": ccode,
        },
    )
    assert login_resp.status_code == 200
    access_token = login_resp.json()["data"]["access_token"]
    claims = decode_token(access_token)
    assert claims["iss"] == settings.JWT_ISSUER
    assert claims["aud"] == settings.JWT_AUDIENCE

    now = datetime.now(timezone.utc)
    # 伪造错误 iss
    bad_iss_token = jwt.encode(
        {
            "sub": "1",
            "type": "access",
            "jti": "test-bad-iss",
            "iss": "evil-issuer",
            "aud": settings.JWT_AUDIENCE,
            "iat": now,
            "exp": now + timedelta(minutes=10),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {bad_iss_token}"}).status_code
        == 401
    )

    # 伪造错误 aud
    bad_aud_token = jwt.encode(
        {
            "sub": "1",
            "type": "access",
            "jti": "test-bad-aud",
            "iss": settings.JWT_ISSUER,
            "aud": "other-service",
            "iat": now,
            "exp": now + timedelta(minutes=10),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {bad_aud_token}"}).status_code
        == 401
    )


def test_redis_captcha_backend_ttl_and_one_time_consumption() -> None:
    class _FakeRedis:
        def __init__(self) -> None:
            self.data: dict[str, str] = {}
            self.ttls: dict[str, int] = {}

        def set(self, key: str, value: str, ex: int | None = None) -> None:
            self.data[key] = value
            if ex is not None:
                self.ttls[key] = ex

        def get(self, key: str) -> str | None:
            return self.data.get(key)

        def getdel(self, key: str) -> str | None:
            return self.data.pop(key, None)

    fake_redis = _FakeRedis()
    store_worker_a = CaptchaStore(backend=RedisCaptchaBackend(fake_redis, prefix="test:cap:"))
    store_worker_b = CaptchaStore(backend=RedisCaptchaBackend(fake_redis, prefix="test:cap:"))

    # Worker A 生成验证码，验证已写入 Redis 且设置了 TTL
    captcha_id, img_data, ttl = store_worker_a.generate()
    assert img_data.startswith("data:image/svg+xml;base64,")
    assert fake_redis.ttls[f"test:cap:{captcha_id}"] == ttl
    code = store_worker_a.peek_code_for_testing(captcha_id)
    assert code is not None

    # Worker B 跨进程校验通过，且立即原子删除（再次重放返回 False）
    assert store_worker_b.verify(captcha_id, code.lower()) is True
    assert store_worker_b.verify(captcha_id, code) is False


def test_login_rate_limiting_account_and_ip(client: TestClient, monkeypatch) -> None:
    # 模拟 TestClient 作为受信任的反向代理以验证按 X-Forwarded-For 隔离不同来源 IP
    monkeypatch.setattr(settings, "TRUSTED_PROXIES", ["testclient", "127.0.0.1/32"])
    # 1. 同一账号连续密码错误达到上限（默认 5 次）应触发 429 临时锁定
    for idx in range(settings.LOGIN_MAX_FAILED_ATTEMPTS_ACCOUNT):
        cid, ccode = fetch_valid_captcha(client)
        resp = client.post(
            "/api/v1/auth/login",
            json={
                "username": "viewer",
                "password": f"WrongPass#{idx}",
                "captcha_id": cid,
                "captcha_code": ccode,
            },
            headers={"X-Forwarded-For": "10.99.0.10"},
        )
        if idx < settings.LOGIN_MAX_FAILED_ATTEMPTS_ACCOUNT - 1:
            assert resp.status_code == 401
        else:
            assert resp.status_code == 429
            assert resp.json()["code"] == 42901

    # 锁定期间即使使用正确密码与正确验证码也应被拦截 (429)
    cid_ok, ccode_ok = fetch_valid_captcha(client)
    locked_resp = client.post(
        "/api/v1/auth/login",
        json={
            "username": "viewer",
            "password": "Viewer@123456",
            "captcha_id": cid_ok,
            "captcha_code": ccode_ok,
        },
        headers={"X-Forwarded-For": "10.99.0.10"},
    )
    assert locked_resp.status_code == 429

    # 2. 同一 IP 尝试不同账号爆破达到 IP 上限（默认 15 次）应触发 IP 维度锁定 (429)
    for idx in range(settings.LOGIN_MAX_FAILED_ATTEMPTS_IP):
        cid_ip, ccode_ip = fetch_valid_captcha(client)
        resp_ip = client.post(
            "/api/v1/auth/login",
            json={
                "username": f"ghost_user_{idx}",
                "password": "WrongPassword!",
                "captcha_id": cid_ip,
                "captcha_code": ccode_ip,
            },
            headers={"X-Forwarded-For": "10.99.0.99"},
        )
        if idx < settings.LOGIN_MAX_FAILED_ATTEMPTS_IP - 1:
            assert resp_ip.status_code == 401
        else:
            assert resp_ip.status_code == 429
            assert resp_ip.json()["code"] == 42901

    # 该 IP 下连正常 admin 账号也会被 IP 维度拦截
    cid_adm, ccode_adm = fetch_valid_captcha(client)
    ip_blocked = client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin",
            "password": "Admin@123456",
            "captcha_id": cid_adm,
            "captcha_code": ccode_adm,
        },
        headers={"X-Forwarded-For": "10.99.0.99"},
    )
    assert ip_blocked.status_code == 429


def test_httponly_cookie_refresh_csrf_and_security_headers(client: TestClient) -> None:
    # 1. 登录签发 HttpOnly Refresh Cookie 与配套 CSRF Cookie，同时验证安全响应头
    cid, ccode = fetch_valid_captcha(client)
    login_resp = client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin",
            "password": "Admin@123456",
            "captcha_id": cid,
            "captcha_code": ccode,
        },
    )
    assert login_resp.status_code == 200
    assert login_resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert login_resp.headers.get("X-Frame-Options") == "DENY"
    assert "script-src 'self'" in (login_resp.headers.get("Content-Security-Policy") or "")

    refresh_cookie = login_resp.cookies.get(settings.REFRESH_COOKIE_NAME)
    csrf_cookie = login_resp.cookies.get(settings.CSRF_COOKIE_NAME)
    assert refresh_cookie
    assert csrf_cookie
    set_cookie_headers = login_resp.headers.get_list("set-cookie")
    assert any(
        settings.REFRESH_COOKIE_NAME in hdr and "httponly" in hdr.lower()
        for hdr in set_cookie_headers
    )

    # 2. 通过 Cookie 刷新但缺少 CSRF Header -> 403 拦截
    no_csrf = client.post("/api/v1/auth/refresh", json={})
    assert no_csrf.status_code == 403

    # 3. 携带错误 CSRF Header -> 403 拦截
    bad_csrf = client.post(
        "/api/v1/auth/refresh",
        json={},
        headers={settings.CSRF_HEADER_NAME: "wrong-csrf-token"},
    )
    assert bad_csrf.status_code == 403

    # 4. 携带正确 CSRF Header 通过 HttpOnly Cookie 刷新成功并轮换 Cookie
    ok_refresh = client.post(
        "/api/v1/auth/refresh",
        json={},
        headers={settings.CSRF_HEADER_NAME: csrf_cookie},
    )
    assert ok_refresh.status_code == 200
    new_access = ok_refresh.json()["data"]["access_token"]
    new_csrf = ok_refresh.cookies.get(settings.CSRF_COOKIE_NAME)
    assert new_access
    assert new_csrf

    # 5. 退出登录通过 Cookie 撤销服务端会话并清空 Cookie，之后再次刷新返回 401
    logout_resp = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {new_access}"},
        json={},
    )
    assert logout_resp.status_code == 200

    # 手动重放被撤销前的旧 cookie 刷新 -> 401
    after_logout = client.post(
        "/api/v1/auth/refresh",
        json={},
        headers={settings.CSRF_HEADER_NAME: new_csrf},
    )
    assert after_logout.status_code == 401
