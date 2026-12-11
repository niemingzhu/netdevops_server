from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user
from app.db.session import get_db
from app.models.rbac import User
from app.schemas.auth import (
    CaptchaResponse,
    ChangePasswordRequest,
    CurrentUserResponse,
    LoginRequest,
    RefreshTokenRequest,
    TokenResponse,
)
from app.schemas.common import ApiResponse, ok
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.get("/captcha", response_model=ApiResponse[CaptchaResponse], summary="获取登录图形验证码")
def get_captcha(db: Session = Depends(get_db)) -> ApiResponse[CaptchaResponse]:
    data = AuthService(db).generate_captcha()
    return ok(data)


@router.post("/login", response_model=ApiResponse[TokenResponse], summary="用户登录")
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ApiResponse[TokenResponse]:
    data = AuthService(db).login(payload, client_ip=get_client_ip(request))
    return ok(data, message="登录成功")


@router.post("/refresh", response_model=ApiResponse[TokenResponse], summary="刷新 Access Token")
def refresh_token(
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
) -> ApiResponse[TokenResponse]:
    data = AuthService(db).refresh_token(payload)
    return ok(data, message="刷新成功")


@router.post("/logout", response_model=ApiResponse[None], summary="退出登录")
def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    AuthService(db).logout(current_user, client_ip=get_client_ip(request))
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
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    AuthService(db).change_own_password(current_user, payload, client_ip=get_client_ip(request))
    return ok(None, message="密码修改成功")
