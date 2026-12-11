from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_ctx

logger = logging.getLogger(__name__)


class AppException(Exception):
    """统一业务异常基类"""

    def __init__(
        self,
        message: str,
        code: int = 40000,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: Any = None,
    ) -> None:
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details
        super().__init__(message)


class UnauthorizedException(AppException):
    def __init__(self, message: str = "未认证或登录已过期") -> None:
        super().__init__(message=message, code=40100, status_code=status.HTTP_401_UNAUTHORIZED)


class ForbiddenException(AppException):
    def __init__(self, message: str = "权限不足，禁止执行该操作") -> None:
        super().__init__(message=message, code=40300, status_code=status.HTTP_403_FORBIDDEN)


class NotFoundException(AppException):
    def __init__(self, message: str = "请求的资源不存在") -> None:
        super().__init__(message=message, code=40400, status_code=status.HTTP_404_NOT_FOUND)


class ConflictException(AppException):
    def __init__(self, message: str = "数据冲突或资源已存在", details: Any = None) -> None:
        super().__init__(
            message=message, code=40900, status_code=status.HTTP_409_CONFLICT, details=details
        )


def _error_response(status_code: int, code: int, message: str, data: Any = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "code": code,
            "message": message,
            "data": data,
            "request_id": request_id_ctx.get(),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppException)
    async def handle_app_exception(_: Request, exc: AppException) -> JSONResponse:
        return _error_response(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _error_response(exc.status_code, exc.status_code * 100, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def handle_validation_exception(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = []
        for err in exc.errors():
            loc = ".".join(str(x) for x in err.get("loc", []) if x != "body")
            errors.append({"field": loc, "message": err.get("msg", "参数校验失败")})
        first_msg = f"{errors[0]['field']}: {errors[0]['message']}" if errors else "请求参数校验失败"
        return _error_response(status.HTTP_422_UNPROCESSABLE_ENTITY, 42200, first_msg, errors)

    @app.exception_handler(IntegrityError)
    async def handle_integrity_error(_: Request, exc: IntegrityError) -> JSONResponse:
        logger.warning("数据库完整性约束冲突: %s", exc.orig)
        return _error_response(
            status.HTTP_409_CONFLICT,
            40901,
            "数据违反唯一性或外键约束，请检查设备名称、管理 IP 或序列号是否重复",
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("未捕获的系统异常: %s", exc)
        return _error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            50000,
            "系统内部错误，请携带 request_id 联系管理员排查",
        )
