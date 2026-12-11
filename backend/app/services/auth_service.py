from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.captcha import captcha_store
from app.core.config import settings
from app.core.exception_handlers import AppException, UnauthorizedException
from app.core.permissions import collect_user_permissions
from app.core.rate_limiter import login_rate_limiter
from app.core.security import (
    JWTError,
    create_access_token,
    create_refresh_token_with_meta,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.auth import RefreshToken
from app.models.rbac import User
from app.repositories.rbac_repo import RbacRepository
from app.repositories.refresh_token_repo import RefreshTokenRepository
from app.schemas.auth import (
    CaptchaResponse,
    ChangePasswordRequest,
    CurrentUserResponse,
    LoginRequest,
    RefreshTokenRequest,
    SessionTokenResponse,
)
from app.services.audit_service import AuditService


@dataclass(frozen=True)
class IssuedSessionTokens:
    """内部令牌签发结果（refresh_token 仅由路由层写入 HttpOnly Cookie，严禁直接作为 JSON 返回）"""

    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int

    def to_session_response(self) -> SessionTokenResponse:
        return SessionTokenResponse(
            access_token=self.access_token,
            token_type=self.token_type,
            expires_in=self.expires_in,
        )


def _as_utc(dt: datetime) -> datetime:
    """兼容 SQLite 返回 naive datetime 与 PostgreSQL 返回 aware datetime 的统一比较"""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_lockout_message(retry_after_seconds: int, dimension: str | None) -> str:
    minutes = max(1, (retry_after_seconds + 59) // 60)
    if dimension == "ip":
        return f"当前网络来源登录失败次数过多，请 {minutes} 分钟后重试"
    return f"该账号登录失败次数过多已临时锁定，请 {minutes} 分钟后重试"


class AuthService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.rbac_repo = RbacRepository(db)
        self.token_repo = RefreshTokenRepository(db)
        self.audit = AuditService(db)

    def _issue_session_tokens(
        self,
        user: User,
        *,
        family_id: str | None = None,
        device_info: str | None = None,
    ) -> tuple[IssuedSessionTokens, str]:
        """签发一组双 Token 并在 refresh_tokens 表持久化 Refresh Token 哈希状态"""
        access_token = create_access_token(
            subject=user.id,
            extra_claims={
                "username": user.username,
                "is_superuser": user.is_superuser,
            },
        )
        refresh_token, refresh_jti, refresh_expires_at = create_refresh_token_with_meta(
            subject=user.id
        )
        session_family = family_id or uuid4().hex
        record = RefreshToken(
            user_id=user.id,
            family_id=session_family,
            jti=refresh_jti,
            token_hash=hash_token(refresh_token),
            expires_at=refresh_expires_at,
            device_info=(device_info or "")[:255] or None,
        )
        self.token_repo.create(record)
        tokens = IssuedSessionTokens(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
        return tokens, refresh_jti

    def generate_captcha(self) -> CaptchaResponse:
        captcha_id, image_data, expires_in = captcha_store.generate()
        return CaptchaResponse(
            captcha_id=captcha_id,
            image_data=image_data,
            expires_in=expires_in,
        )

    def login(
        self,
        payload: LoginRequest,
        client_ip: str | None = None,
        device_info: str | None = None,
    ) -> IssuedSessionTokens:
        username = payload.username.strip()

        # 1. 登录频率限制检查（账号 + IP 双维度）
        rate_check = login_rate_limiter.check_allowed(username, client_ip)
        if not rate_check.allowed:
            msg = _format_lockout_message(rate_check.retry_after_seconds, rate_check.dimension)
            self.audit.record(
                module="认证中心",
                action="登录触发频率限制拦截",
                http_method="POST",
                request_path="/api/v1/auth/login",
                username=username,
                client_ip=client_ip,
                request_params={
                    "username": username,
                    "dimension": rate_check.dimension,
                    "retry_after_seconds": rate_check.retry_after_seconds,
                },
                status_code=429,
                is_success=False,
                error_message=msg,
            )
            self.db.commit()
            raise AppException(msg, code=42901, status_code=429)

        # 2. 一次性图形验证码校验（验证码错误仅计入 IP 失败次数，防止恶意 DoS 锁他人账号）
        if settings.LOGIN_CAPTCHA_ENABLED:
            if not captcha_store.verify(payload.captcha_id, payload.captcha_code):
                login_rate_limiter.record_failure(
                    username=username, client_ip=client_ip, count_account=False
                )
                self.audit.record(
                    module="认证中心",
                    action="用户登录验证码校验失败",
                    http_method="POST",
                    request_path="/api/v1/auth/login",
                    username=username,
                    client_ip=client_ip,
                    request_params={"username": username, "captcha_id": payload.captcha_id},
                    status_code=400,
                    is_success=False,
                    error_message="图形验证码错误或已过期",
                )
                self.db.commit()
                raise AppException("验证码错误或已过期，请刷新后重试", code=40010, status_code=400)

        # 3. 账号与密码校验（失败同时计入账号与 IP 维度）
        user = self.rbac_repo.get_user_by_username(username)
        if not user or not verify_password(payload.password, user.password_hash):
            fail_state = login_rate_limiter.record_failure(
                username=username, client_ip=client_ip, count_account=True
            )
            self.audit.record(
                module="认证中心",
                action="用户登录失败",
                http_method="POST",
                request_path="/api/v1/auth/login",
                username=username,
                client_ip=client_ip,
                request_params={"username": username, "password": payload.password},
                status_code=429 if not fail_state.allowed else 401,
                is_success=False,
                error_message="用户名或密码错误（已触发临时锁定）"
                if not fail_state.allowed
                else "用户名或密码错误",
            )
            self.db.commit()
            if not fail_state.allowed:
                raise AppException(
                    _format_lockout_message(fail_state.retry_after_seconds, fail_state.dimension),
                    code=42901,
                    status_code=429,
                )
            raise UnauthorizedException("用户名或密码错误")

        if not user.is_active:
            self.audit.record(
                module="认证中心",
                action="禁用账号尝试登录",
                http_method="POST",
                request_path="/api/v1/auth/login",
                user_id=user.id,
                username=user.username,
                client_ip=client_ip,
                status_code=403,
                is_success=False,
                error_message="账号已被禁用",
            )
            self.db.commit()
            raise AppException("该账号已被禁用，请联系管理员", code=40301, status_code=403)

        # 4. 登录成功：清除该账号失败计数、签发并持久化 Refresh Token 会话
        login_rate_limiter.record_success(user.username, client_ip)
        user.last_login_at = datetime.now(timezone.utc)
        tokens, _ = self._issue_session_tokens(user, device_info=device_info)
        self.audit.record(
            module="认证中心",
            action="用户登录成功",
            http_method="POST",
            request_path="/api/v1/auth/login",
            user_id=user.id,
            username=user.username,
            client_ip=client_ip,
            request_params={"username": user.username},
            status_code=200,
            is_success=True,
        )
        self.db.commit()
        return tokens

    def refresh_token(
        self,
        payload: RefreshTokenRequest,
        client_ip: str | None = None,
        device_info: str | None = None,
    ) -> IssuedSessionTokens:
        if not payload.refresh_token:
            raise UnauthorizedException("未提供 Refresh Token，请重新登录")

        # 1. 验证 Refresh Token JWT 签名、有效期、iss、aud 与类型
        try:
            claims = decode_token(payload.refresh_token)
        except JWTError as exc:
            raise UnauthorizedException("Refresh Token 无效或已过期，请重新登录") from exc

        if claims.get("type") != "refresh":
            raise UnauthorizedException("无效的令牌类型，请提供 Refresh Token")

        sub = claims.get("sub")
        jti = claims.get("jti")
        if not sub or not str(sub).isdigit() or not jti or not isinstance(jti, str):
            raise UnauthorizedException("令牌主体或唯一标识无效")

        incoming_hash = hash_token(payload.refresh_token)
        now = datetime.now(timezone.utc)

        # 2. 数据库级原子抢占旧令牌：仅当 revoked_at IS NULL AND expires_at > :now 时成功更新 1 行
        claimed = self.token_repo.claim_active_token(jti=jti, token_hash=incoming_hash, now=now)

        if claimed == 0:
            stored = self.token_repo.get_by_jti(jti)
            if not stored or not secrets.compare_digest(stored.token_hash, incoming_hash):
                raise UnauthorizedException("Refresh Token 无效或会话不存在，请重新登录")

            # 已被撤销/已轮换的旧 Token 再次被使用 -> 判定为重放风险，级联吊销整个会话家族
            if stored.revoked_at is not None:
                self.token_repo.revoke_family(stored.family_id, revoked_at=now)
                self.audit.record(
                    module="认证中心",
                    action="检测到 Refresh Token 重放风险，已吊销对应会话",
                    http_method="POST",
                    request_path="/api/v1/auth/refresh",
                    user_id=stored.user_id,
                    client_ip=client_ip,
                    request_params={"jti": jti, "family_id": stored.family_id},
                    status_code=401,
                    is_success=False,
                    error_message="旧 Refresh Token 被重复使用，会话已强制撤销",
                )
                self.db.commit()
                raise UnauthorizedException("检测到会话令牌异常重放，当前会话已撤销，请重新登录")

            # 令牌已过期
            if _as_utc(stored.expires_at) <= now:
                stored.revoked_at = now
                self.db.commit()
                raise UnauthorizedException("Refresh Token 已过期，请重新登录")

            raise UnauthorizedException("Refresh Token 并发刷新冲突，请重新登录")

        # 3. 原子抢占成功：在同一数据库事务中校验用户、签发新令牌、更新替换关系；任一步失败全部回滚
        try:
            stored = self.token_repo.get_by_jti(jti)
            if not stored:
                self.db.rollback()
                raise UnauthorizedException("Refresh Token 无效或会话不存在，请重新登录")

            user = self.rbac_repo.get_user_by_id(int(sub))
            if not user or not user.is_active or user.id != stored.user_id:
                self.token_repo.revoke_family(stored.family_id, revoked_at=now)
                self.db.commit()
                raise UnauthorizedException("用户不存在或已被禁用")

            new_tokens, new_jti = self._issue_session_tokens(
                user,
                family_id=stored.family_id,
                device_info=device_info or stored.device_info,
            )
            self.token_repo.set_replaced_by(jti=jti, new_jti=new_jti)
            self.db.commit()
            return new_tokens
        except UnauthorizedException:
            raise
        except Exception:
            # 确保新令牌创建或更新失败时，旧令牌的撤销操作随事务一并回滚
            self.db.rollback()
            raise

    def logout(
        self,
        current_user: User,
        refresh_token: str | None = None,
        client_ip: str | None = None,
    ) -> None:
        now = datetime.now(timezone.utc)
        revoked_count = 0

        if refresh_token:
            stored = self.token_repo.get_by_hash(hash_token(refresh_token))
            if stored and stored.user_id == current_user.id:
                revoked_count = self.token_repo.revoke_family(stored.family_id, revoked_at=now)
            else:
                revoked_count = self.token_repo.revoke_all_for_user(current_user.id, revoked_at=now)
        else:
            revoked_count = self.token_repo.revoke_all_for_user(current_user.id, revoked_at=now)

        self.audit.record(
            module="认证中心",
            action="用户退出登录",
            http_method="POST",
            request_path="/api/v1/auth/logout",
            user_id=current_user.id,
            username=current_user.username,
            client_ip=client_ip,
            request_params={"revoked_sessions": revoked_count},
            status_code=200,
            is_success=True,
        )
        self.db.commit()

    def get_current_user_profile(self, current_user: User) -> CurrentUserResponse:
        role_codes = [r.code for r in current_user.roles if r.is_active]
        if current_user.is_superuser:
            all_perms = [p.code for p in self.rbac_repo.list_permissions()]
        else:
            all_perms = sorted(collect_user_permissions(current_user))
        return CurrentUserResponse(
            id=current_user.id,
            username=current_user.username,
            real_name=current_user.real_name,
            email=current_user.email,
            phone=current_user.phone,
            department_id=current_user.department_id,
            is_active=current_user.is_active,
            is_superuser=current_user.is_superuser,
            must_change_password=current_user.must_change_password,
            last_login_at=current_user.last_login_at,
            roles=role_codes,
            permissions=all_perms,
        )

    def change_own_password(
        self,
        current_user: User,
        payload: ChangePasswordRequest,
        client_ip: str | None = None,
    ) -> None:
        if not verify_password(payload.old_password, current_user.password_hash):
            raise AppException("原密码错误", code=40001)
        if payload.old_password == payload.new_password:
            raise AppException("新密码不能与原密码相同", code=40002)

        current_user.password_hash = hash_password(payload.new_password)
        current_user.must_change_password = False
        # 修改密码后撤销该用户所有历史 Refresh Token 会话，强制重新登录
        self.token_repo.revoke_all_for_user(current_user.id)
        self.audit.record(
            module="认证中心",
            action="修改个人登录密码",
            http_method="PUT",
            request_path="/api/v1/auth/password",
            user_id=current_user.id,
            username=current_user.username,
            client_ip=client_ip,
            status_code=200,
            is_success=True,
        )
        self.db.commit()
