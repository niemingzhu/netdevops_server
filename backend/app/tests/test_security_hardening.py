from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from io import BytesIO
from types import SimpleNamespace

import openpyxl
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_client_ip
from app.core.captcha import build_captcha_backend
from app.core.config import Settings, settings
from app.core.exception_handlers import UnauthorizedException
from app.core.rate_limiter import (
    LoginRateLimiter,
    RedisRateLimitBackend,
    build_rate_limit_backend,
)
from app.core.security import hash_password
from app.db.base import Base
from app.main import create_app
from app.models import DeviceCredential, ImportTask, NetworkDevice, RefreshToken, User
from app.repositories.import_task_repo import ImportTaskRepository
from app.repositories.refresh_token_repo import RefreshTokenRepository
from app.schemas.auth import RefreshTokenRequest
from app.services.auth_service import AuthService
from app.tests.conftest import fetch_valid_captcha, login_and_get_headers
from scripts.init_db import init_dictionaries, init_rbac_and_seed

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PROD_ORIGIN = "https://" + "netops.internal.local"
HTTP_ORIGIN = "http://" + "netops.internal.local"
EVIL_ORIGIN = "https://" + "untrusted.internal.local"


def _make_base_settings_kwargs(**overrides):
    data = {
        "APP_ENV": "production",
        "DATABASE_URL": "sqlite:///./_cfg_test.db",
        "JWT_SECRET_KEY": "a" * 40,
        "CREDENTIAL_ENCRYPTION_KEY": settings.CREDENTIAL_ENCRYPTION_KEY,
        "REDIS_URL": "redis://127.0.0.1:6379/0",
        "CORS_ORIGINS": [PROD_ORIGIN],
        "SEED_DEMO_DATA": False,
    }
    data.update(overrides)
    return data


def _build_xlsx(headers: list[str], rows: list[list]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "设备资产"
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ==================== T01 & T02: 登录与刷新响应体严禁返回 refresh_token ====================
def test_t01_t02_login_and_refresh_omit_refresh_token_in_json(client: TestClient) -> None:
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
    login_data = login_resp.json()["data"]
    assert "refresh_token" not in login_data
    assert set(login_data.keys()) == {"access_token", "token_type", "expires_in"}
    assert login_resp.cookies.get(settings.REFRESH_COOKIE_NAME)
    csrf_cookie = login_resp.cookies.get(settings.CSRF_COOKIE_NAME)
    assert csrf_cookie

    refresh_resp = client.post(
        "/api/v1/auth/refresh",
        json={},
        headers={settings.CSRF_HEADER_NAME: csrf_cookie},
    )
    assert refresh_resp.status_code == 200
    refresh_data = refresh_resp.json()["data"]
    assert "refresh_token" not in refresh_data
    assert set(refresh_data.keys()) == {"access_token", "token_type", "expires_in"}


# ==================== T03 & T04: Refresh Token 并发单次消费与事务回滚 ====================
def test_t03_t04_refresh_token_atomic_concurrency_and_rollback(tmp_path, monkeypatch) -> None:
    db_file = tmp_path / "refresh_concurrency.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 15},
    )
    Base.metadata.create_all(bind=engine)
    SessionMaker = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    with SessionMaker() as seed_db:
        user = User(
            username="conc_admin",
            password_hash=hash_password("ConcAdmin@2026"),
            real_name="并发测试管理员",
            is_superuser=True,
            is_active=True,
        )
        seed_db.add(user)
        seed_db.flush()
        auth_svc = AuthService(seed_db)
        issued, old_jti = auth_svc._issue_session_tokens(user, device_info="pytest")
        seed_db.commit()
        old_refresh = issued.refresh_token

    # T04: 模拟新令牌写入失败，旧令牌撤销必须随事务回滚
    with SessionMaker() as rb_db:
        svc = AuthService(rb_db)

        def _boom(*args, **kwargs):
            raise RuntimeError("模拟数据库写入故障")

        monkeypatch.setattr(svc.token_repo, "create", _boom)
        with pytest.raises(RuntimeError, match="模拟数据库写入故障"):
            svc.refresh_token(RefreshTokenRequest(refresh_token=old_refresh))

    with SessionMaker() as verify_db:
        rec = RefreshTokenRepository(verify_db).get_by_jti(old_jti)
        assert rec is not None
        assert rec.revoked_at is None

    # T03: 多线程并发使用同一个旧 Refresh Token 刷新，最多只有一个成功且不产生多余有效会话
    def _worker() -> str:
        with SessionMaker() as worker_db:
            try:
                AuthService(worker_db).refresh_token(RefreshTokenRequest(refresh_token=old_refresh))
                return "ok"
            except UnauthorizedException:
                return "rejected"

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(_worker), pool.submit(_worker)]
        results = [f.result() for f in futures]

    assert results.count("ok") == 1
    assert results.count("rejected") == 1

    with SessionMaker() as final_db:
        all_tokens = final_db.query(RefreshToken).all()
        assert len(all_tokens) == 2
        old_rec = RefreshTokenRepository(final_db).get_by_jti(old_jti)
        assert old_rec is not None and old_rec.revoked_at is not None
        assert old_rec.replaced_by_jti is not None

    engine.dispose()


# ==================== T05 & T06: 生产初始化密码校验与演示数据隔离 ====================
def test_t05_t06_init_db_production_password_required_and_no_demo_data(monkeypatch) -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    SessionMaker = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    prod_cfg = Settings(**_make_base_settings_kwargs())
    monkeypatch.delenv("INIT_ADMIN_PASSWORD", raising=False)

    # T05: 未配置 INIT_ADMIN_PASSWORD 时初始化必须明确失败
    with SessionMaker() as db:
        init_dictionaries(db)
        with pytest.raises(RuntimeError, match="INIT_ADMIN_PASSWORD"):
            init_rbac_and_seed(db, cfg=prod_cfg)

    # T06: 显式提供密码初始化生产环境 -> 创建 admin (must_change_password=True)，且不创建演示设备与演示凭据
    with SessionMaker() as db:
        init_dictionaries(db)
        init_rbac_and_seed(db, cfg=prod_cfg, init_admin_password="ProdStrong#2026!")
        db.commit()

        admin = db.query(User).filter(User.username == "admin").one()
        assert admin.must_change_password is True
        original_hash = admin.password_hash
        assert db.query(NetworkDevice).count() == 0
        assert db.query(DeviceCredential).count() == 0

        # 重复执行初始化脚本绝不重置已有管理员密码
        init_rbac_and_seed(db, cfg=prod_cfg, init_admin_password="AnotherPassword#999")
        db.commit()
        db.refresh(admin)
        assert admin.password_hash == original_hash


# ==================== T07 & T08: 生产 Redis Fail-Closed 与多 Worker 限流一致性 ====================
def test_t07_t08_redis_fail_closed_and_multi_worker_rate_limit() -> None:
    # T07a: 生产环境未配置 REDIS_URL 直接校验失败
    with pytest.raises(ValidationError, match="REDIS_URL"):
        Settings(**_make_base_settings_kwargs(REDIS_URL=None))

    # T07b: 生产环境配置不可达 Redis 时，必须抛出 RuntimeError（绝不静默回退内存）
    bad_redis_cfg = Settings(**_make_base_settings_kwargs(REDIS_URL="redis://127.0.0.1:1/0"))
    with pytest.raises(RuntimeError, match="Redis"):
        build_captcha_backend(bad_redis_cfg)
    with pytest.raises(RuntimeError, match="Redis"):
        build_rate_limit_backend(bad_redis_cfg)

    # T08: 模拟多 Worker 共享同一 Redis 限流状态（含 Lua 原子脚本调用路径）
    class _SharedFakeRedis:
        def __init__(self) -> None:
            self.kv: dict[str, int | str] = {}
            self.ttls: dict[str, int] = {}

        def eval(self, script: str, numkeys: int, key: str, window: int) -> int:
            assert "INCR" in script and "EXPIRE" in script
            cur = int(self.kv.get(key, 0)) + 1
            self.kv[key] = cur
            if cur == 1:
                self.ttls[key] = int(window)
            return cur

        def set(self, key: str, val: str, ex: int | None = None) -> None:
            self.kv[key] = val
            if ex is not None:
                self.ttls[key] = ex

        def ttl(self, key: str) -> int:
            return self.ttls.get(key, -2)

        def delete(self, *keys: str) -> None:
            for k in keys:
                self.kv.pop(k, None)
                self.ttls.pop(k, None)

        def ping(self) -> bool:
            return True

    shared_redis = _SharedFakeRedis()
    worker_a = LoginRateLimiter(backend=RedisRateLimitBackend(shared_redis, prefix="test:rl:"))
    worker_b = LoginRateLimiter(backend=RedisRateLimitBackend(shared_redis, prefix="test:rl:"))

    for idx in range(settings.LOGIN_MAX_FAILED_ATTEMPTS_ACCOUNT):
        limiter = worker_a if idx % 2 == 0 else worker_b
        limiter.record_failure(username="shared_user", client_ip="10.1.1.10", count_account=True)

    assert worker_a.check_allowed("shared_user", "10.1.1.10").allowed is False
    assert worker_b.check_allowed("shared_user", "10.1.1.10").allowed is False


# ==================== T09 & T10: CORS 生产白名单强校验 ====================
def test_t09_t10_cors_production_validation_and_whitelist() -> None:
    with pytest.raises(ValidationError, match="通配符"):
        Settings(**_make_base_settings_kwargs(CORS_ORIGINS=["*"]))
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(**_make_base_settings_kwargs(CORS_ORIGINS=[]))
    with pytest.raises(ValidationError, match="HTTPS"):
        Settings(**_make_base_settings_kwargs(CORS_ORIGINS=[HTTP_ORIGIN]))

    valid_cfg = Settings(**_make_base_settings_kwargs(CORS_ORIGINS=[PROD_ORIGIN]))
    cors_app = create_app(valid_cfg)
    with TestClient(cors_app) as tc:
        ok_resp = tc.options(
            "/health",
            headers={
                "Origin": PROD_ORIGIN,
                "Access-Control-Request-Method": "GET",
            },
        )
        assert ok_resp.headers.get("access-control-allow-origin") == PROD_ORIGIN

        bad_resp = tc.options(
            "/health",
            headers={
                "Origin": EVIL_ORIGIN,
                "Access-Control-Request-Method": "GET",
            },
        )
        assert bad_resp.headers.get("access-control-allow-origin") is None


# ==================== T11 & T12: X-Forwarded-For 伪造防护与可信代理链解析 ====================
def test_t11_t12_trusted_proxy_ip_resolution(monkeypatch) -> None:
    monkeypatch.setattr(settings, "TRUSTED_PROXIES", ["127.0.0.1/32", "10.0.0.0/8"])

    # T11: 非可信公网直连客户端伪造 X-Forwarded-For，服务端必须忽略伪造值
    untrusted_req = SimpleNamespace(
        client=SimpleNamespace(host="203.0.113.55"),
        headers={"X-Forwarded-For": "1.2.3.4", "X-Real-IP": "5.6.7.8"},
    )
    assert get_client_ip(untrusted_req) == "203.0.113.55"  # type: ignore[arg-type]

    # T12a: 单级可信代理（127.0.0.1）转发真实客户端 IP
    single_proxy_req = SimpleNamespace(
        client=SimpleNamespace(host="127.0.0.1"),
        headers={"X-Forwarded-For": "198.51.100.22"},
    )
    assert get_client_ip(single_proxy_req) == "198.51.100.22"  # type: ignore[arg-type]

    # T12b: 多级可信代理链（客户端伪造前缀 + 真实客户端 + 内网网关代理），从右向左跳过可信网段取真实客户端 IP
    multi_proxy_req = SimpleNamespace(
        client=SimpleNamespace(host="10.10.0.5"),
        headers={"X-Forwarded-For": "8.8.8.8, 198.51.100.88, 10.10.0.2"},
    )
    assert get_client_ip(multi_proxy_req) == "198.51.100.88"  # type: ignore[arg-type]


# ==================== T13 & T14: Excel 过期任务原子抢占与并发抢占 ====================
def test_t13_t14_excel_claim_expiry_and_concurrency(
    client: TestClient, db_session: Session, tmp_path
) -> None:
    admin_headers = login_and_get_headers(client, "admin", "Admin@123456")
    valid_bytes = _build_xlsx(
        ["设备名称*", "管理IP*", "设备厂商*", "设备型号*", "设备类型*"],
        [["EXP-CLAIM-SW01", "10.79.0.1", "Huawei", "S5735", "switch"]],
    )

    # T13: 已过期任务在数据库原子抢占 SQL 层面直接返回 0，不能进入处理流程
    prev = client.post(
        "/api/v1/import-export/preview",
        headers=admin_headers,
        files={"file": ("exp_claim.xlsx", valid_bytes, XLSX_MIME)},
    )
    assert prev.status_code == 200
    task_no = prev.json()["data"]["task_no"]

    task = db_session.query(ImportTask).filter(ImportTask.task_no == task_no).one()
    task.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()

    repo = ImportTaskRepository(db_session)
    assert repo.claim_for_processing(task_no, "skip", now=datetime.now(timezone.utc)) == 0
    assert db_session.query(NetworkDevice).filter(NetworkDevice.hostname == "EXP-CLAIM-SW01").count() == 0

    # T14: 多线程独立 Session 并发抢占同一个未过期任务，最多只有一个成功
    db_file = tmp_path / "excel_claim_conc.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 15},
    )
    Base.metadata.create_all(bind=engine)
    SessionMaker = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    with SessionMaker() as seed_db:
        seed_db.add(
            ImportTask(
                task_no="IMP-CONC-001",
                file_name="conc.xlsx",
                file_size=128,
                import_mode="preview",
                status="previewed",
                total_rows=1,
                success_rows=0,
                failed_rows=0,
                staging_data=[{"row": 2, "status": "valid", "data": {}}],
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
                operator_name="测试员",
            )
        )
        seed_db.commit()

    def _claim_worker() -> int:
        with SessionMaker() as w_db:
            claimed = ImportTaskRepository(w_db).claim_for_processing(
                "IMP-CONC-001", "skip", now=datetime.now(timezone.utc)
            )
            w_db.commit()
            return claimed

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = [f.result() for f in [pool.submit(_claim_worker), pool.submit(_claim_worker)]]

    assert outcomes.count(1) == 1
    assert outcomes.count(0) == 1
    engine.dispose()
