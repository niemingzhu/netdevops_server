from __future__ import annotations

import secrets

from fastapi import APIRouter, Body, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user
from app.core.config import settings
from app.core.exception_handlers import ForbiddenException, UnauthorizedException
from app.db.session import get_db
from app.models.rbac import User
from app.schemas.auth import (
    CaptchaResponse,
    ChangePasswordRequest,
    CurrentUserResponse,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    SessionTokenResponse,
)
from app.schemas.common import ApiResponse, ok
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Auth"])


def _extract_device_info(request: Request, client_ip: str | None) -> str:
    ua = (request.headers.get("User-Agent") or "unknown").strip()
    ip_part = client_ip or "unknown"
    return f"{ip_part} | {ua}"[:255]


def _set_auth_cookies(response: Response, refresh_token: str) -> None:
    """将 Refresh Token 仅通过 HttpOnly + Secure + SameSite Cookie 下发，并签发配套双提交 CSRF Cookie"""
    max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400
    secure_flag = settings.effective_cookie_secure

    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=max_age,
        httponly=True,
        secure=secure_flag,
        samesite=settings.COOKIE_SAMESITE,
        path=settings.COOKIE_PATH,
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=secrets.token_urlsafe(24),
        max_age=max_age,
        httponly=False,
        secure=secure_flag,
        samesite=settings.COOKIE_SAMESITE,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    secure_flag = settings.effective_cookie_secure
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path=settings.COOKIE_PATH,
        httponly=True,
        secure=secure_flag,
        samesite=settings.COOKIE_SAMESITE,
    )
    response.delete_cookie(
        key=settings.CSRF_COOKIE_NAME,
        path="/",
        httponly=False,
        secure=secure_flag,
        samesite=settings.COOKIE_SAMESITE,
    )


def _verify_csrf_for_cookie_request(request: Request) -> None:
    """基于 Double-Submit Cookie 模式校验 CSRF Token，防止跨站伪造刷新请求"""
    csrf_cookie = request.cookies.get(settings.CSRF_COOKIE_NAME)
    csrf_header = request.headers.get(settings.CSRF_HEADER_NAME)
    if not csrf_cookie or not csrf_header or not secrets.compare_digest(csrf_cookie, csrf_header):
        raise ForbiddenException("CSRF 安全校验失败，请刷新页面后重试")


@router.get("/captcha", response_model=ApiResponse[CaptchaResponse], summary="获取登录图形验证码")
def get_captcha(db: Session = Depends(get_db)) -> ApiResponse[CaptchaResponse]:
    data = AuthService(db).generate_captcha()
    return ok(data)


@router.post("/login", response_model=ApiResponse[SessionTokenResponse], summary="用户登录")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> ApiResponse[SessionTokenResponse]:
    client_ip = get_client_ip(request)
    issued = AuthService(db).login(
        payload,
        client_ip=client_ip,
        device_info=_extract_device_info(request, client_ip),
    )
    _set_auth_cookies(response, issued.refresh_token)
    return ok(issued.to_session_response(), message="登录成功")


@router.post(
    "/refresh",
    response_model=ApiResponse[SessionTokenResponse],
    summary="刷新 Access Token（HttpOnly Cookie + CSRF 校验 + 数据库原子轮换）",
)
def refresh_token(
    request: Request,
    response: Response,
    payload: RefreshTokenRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> ApiResponse[SessionTokenResponse]:
    raw_refresh = payload.refresh_token if payload and payload.refresh_token else None
    using_cookie = False
    if not raw_refresh:
        raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
        using_cookie = True

    if not raw_refresh:
        raise UnauthorizedException("未提供 Refresh Token，请重新登录")

    if using_cookie:
        _verify_csrf_for_cookie_request(request)

    client_ip = get_client_ip(request)
    try:
        issued = AuthService(db).refresh_token(
            RefreshTokenRequest(refresh_token=raw_refresh),
            client_ip=client_ip,
            device_info=_extract_device_info(request, client_ip),
        )
    except UnauthorizedException:
        if using_cookie:
            _clear_auth_cookies(response)
        raise

    _set_auth_cookies(response, issued.refresh_token)
    return ok(issued.to_session_response(), message="刷新成功")


@router.post("/logout", response_model=ApiResponse[None], summary="退出登录并撤销服务端会话")
def logout(
    request: Request,
    response: Response,
    payload: LogoutRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    raw_refresh = (
        payload.refresh_token
        if payload and payload.refresh_token
        else request.cookies.get(settings.REFRESH_COOKIE_NAME)
    )
    AuthService(db).logout(
        current_user,
        refresh_token=raw_refresh,
        client_ip=get_client_ip(request),
    )
    _clear_auth_cookies(response)
    return ok(None, message="已退出登录")


@router.get("/me", response_model=ApiResponse[CurrentUserResponse], summary="获取当前登录用户信息与权限")
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[CurrentUserResponse]:
    profile = AuthService(db).get_current_user_profile(current_user)
    return ok(profile)


@router.put("/password", response_model=ApiResponse[None], summary="修改当前用户登录密码")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    AuthService(db).change_own_password(current_user, payload, client_ip=get_client_ip(request))
    _clear_auth_cookies(response)
    return ok(None, message="密码修改成功")
