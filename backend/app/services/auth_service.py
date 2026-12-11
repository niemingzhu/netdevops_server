from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.captcha import captcha_store
from app.core.config import settings
from app.core.exception_handlers import AppException, UnauthorizedException
from app.core.permissions import collect_user_permissions
from app.core.security import (
    JWTError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.rbac import User
from app.repositories.rbac_repo import RbacRepository
from app.schemas.auth import (
    CaptchaResponse,
    ChangePasswordRequest,
    CurrentUserResponse,
    LoginRequest,
    RefreshTokenRequest,
    TokenResponse,
)
from app.services.audit_service import AuditService


class AuthService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.rbac_repo = RbacRepository(db)
        self.audit = AuditService(db)

    def _issue_tokens(self, user: User) -> TokenResponse:
        access_token = create_access_token(
            subject=user.id,
            extra_claims={
                "username": user.username,
                "is_superuser": user.is_superuser,
            },
        )
        refresh_token = create_refresh_token(subject=user.id)
        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    def generate_captcha(self) -> CaptchaResponse:
        captcha_id, image_data, expires_in = captcha_store.generate()
        return CaptchaResponse(
            captcha_id=captcha_id,
            image_data=image_data,
            expires_in=expires_in,
        )

    def login(self, payload: LoginRequest, client_ip: str | None = None) -> TokenResponse:
        if settings.LOGIN_CAPTCHA_ENABLED:
            if not captcha_store.verify(payload.captcha_id, payload.captcha_code):
                self.audit.record(
                    module="认证中心",
                    action="用户登录验证码校验失败",
                    http_method="POST",
                    request_path="/api/v1/auth/login",
                    username=payload.username,
                    client_ip=client_ip,
                    request_params={"username": payload.username, "captcha_id": payload.captcha_id},
                    status_code=400,
                    is_success=False,
                    error_message="图形验证码错误或已过期",
                )
                self.db.commit()
                raise AppException("验证码错误或已过期，请刷新后重试", code=40010, status_code=400)

        user = self.rbac_repo.get_user_by_username(payload.username.strip())
        if not user or not verify_password(payload.password, user.password_hash):
            self.audit.record(
                module="认证中心",
                action="用户登录失败",
                http_method="POST",
                request_path="/api/v1/auth/login",
                username=payload.username,
                client_ip=client_ip,
                request_params={"username": payload.username, "password": payload.password},
                status_code=401,
                is_success=False,
                error_message="用户名或密码错误",
            )
            self.db.commit()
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

        user.last_login_at = datetime.now(timezone.utc)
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
        return self._issue_tokens(user)

    def refresh_token(self, payload: RefreshTokenRequest) -> TokenResponse:
        try:
            claims = decode_token(payload.refresh_token)
        except JWTError as exc:
            raise UnauthorizedException("Refresh Token 无效或已过期，请重新登录") from exc

        if claims.get("type") != "refresh":
            raise UnauthorizedException("无效的令牌类型，请提供 Refresh Token")

        sub = claims.get("sub")
        if not sub or not str(sub).isdigit():
            raise UnauthorizedException("令牌主体无效")

        user = self.rbac_repo.get_user_by_id(int(sub))
        if not user or not user.is_active:
            raise UnauthorizedException("用户不存在或已被禁用")

        return self._issue_tokens(user)

    def logout(self, current_user: User, client_ip: str | None = None) -> None:
        self.audit.record(
            module="认证中心",
            action="用户退出登录",
            http_method="POST",
            request_path="/api/v1/auth/logout",
            user_id=current_user.id,
            username=current_user.username,
            client_ip=client_ip,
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
            raise AppException("原密码不正确", code=40002, status_code=400)
        if payload.old_password == payload.new_password:
            raise AppException("新密码不能与原密码相同", code=40003, status_code=400)

        current_user.password_hash = hash_password(payload.new_password)
        self.audit.record(
            module="认证中心",
            action="修改个人登录密码",
            http_method="PUT",
            request_path="/api/v1/auth/password",
            user_id=current_user.id,
            username=current_user.username,
            client_ip=client_ip,
            request_params=payload.model_dump(),
            status_code=200,
            is_success=True,
        )
        self.db.commit()
