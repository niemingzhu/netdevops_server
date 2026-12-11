from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.captcha import captcha_store
from app.core.rate_limiter import login_rate_limiter
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Permission, Role, User
from scripts.init_db import DEFAULT_PERMISSIONS, DEFAULT_ROLES, init_dictionaries


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    db = TestingSessionLocal()
    try:
        init_dictionaries(db)

        perm_map: dict[str, Permission] = {}
        for code, name, p_type, route, method, path in DEFAULT_PERMISSIONS:
            perm = Permission(
                code=code, name=name, perm_type=p_type, route_path=route, api_method=method, api_path=path
            )
            db.add(perm)
            perm_map[code] = perm
        db.flush()

        role_map: dict[str, Role] = {}
        for code, cfg in DEFAULT_ROLES.items():
            role = Role(code=code, name=cfg["name"], description=cfg["description"], is_builtin=True)
            role.permissions = [perm_map[p] for p in cfg["perms"]]
            db.add(role)
            role_map[code] = role
        db.flush()

        admin = User(
            username="admin",
            password_hash=hash_password("Admin@123456"),
            real_name="超级管理员",
            is_superuser=True,
            is_active=True,
        )
        admin.roles = [role_map["super_admin"]]

        normal_user = User(
            username="viewer",
            password_hash=hash_password("Viewer@123456"),
            real_name="普通只读用户",
            is_superuser=False,
            is_active=True,
        )
        normal_user.roles = [role_map["normal_user"]]

        db.add_all([admin, normal_user])
        db.commit()

        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    login_rate_limiter.reset_all()
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    login_rate_limiter.reset_all()


def fetch_valid_captcha(client: TestClient) -> tuple[str, str]:
    resp = client.get("/api/v1/auth/captcha")
    assert resp.status_code == 200, resp.text
    captcha_id = resp.json()["data"]["captcha_id"]
    code = captcha_store.peek_code_for_testing(captcha_id)
    assert code is not None
    return captcha_id, code


def login_and_get_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    captcha_id, captcha_code = fetch_valid_captcha(client)
    resp = client.post(
        "/api/v1/auth/login",
        json={
            "username": username,
            "password": password,
            "captcha_id": captcha_id,
            "captcha_code": captcha_code,
        },
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}
