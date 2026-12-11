from __future__ import annotations

import logging
import time
from uuid import uuid4

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.captcha import captcha_store
from app.core.config import Settings, settings
from app.core.exception_handlers import register_exception_handlers
from app.core.logging import request_id_ctx, setup_logging
from app.core.rate_limiter import login_rate_limiter
from app.schemas.common import ApiResponse, ok

logger = logging.getLogger("netops.main")


def create_app(app_settings: Settings | None = None) -> FastAPI:
    cfg = app_settings or settings
    setup_logging()

    app = FastAPI(
        title=cfg.APP_NAME,
        version="1.0.0",
        docs_url="/docs" if cfg.APP_ENV != "production" else None,
        redoc_url="/redoc" if cfg.APP_ENV != "production" else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or uuid4().hex
        token = request_id_ctx.set(req_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Process-Time-Ms"] = str(int((time.perf_counter() - start) * 1000))
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            if not request.url.path.startswith(("/docs", "/redoc", "/openapi.json")):
                response.headers["Content-Security-Policy"] = (
                    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                    "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; "
                    "object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
                )
            return response
        finally:
            request_id_ctx.reset(token)

    register_exception_handlers(app)
    app.include_router(api_router, prefix=cfg.API_V1_PREFIX)

    @app.get("/health", response_model=ApiResponse[dict[str, str]], tags=["System"])
    def health_check():
        captcha_ok = captcha_store.is_healthy()
        rl_ok = login_rate_limiter.is_healthy()
        redis_healthy = captcha_ok and rl_ok
        backend_label = (
            "redis"
            if captcha_store.backend_name.startswith("Redis")
            else "memory"
        )
        if not redis_healthy:
            logger.error(
                "健康检查异常：安全存储后端不可用 (captcha=%s, rate_limiter=%s)",
                captcha_ok,
                rl_ok,
            )
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content=ok(
                    {
                        "status": "degraded",
                        "env": cfg.APP_ENV,
                        "security_store": backend_label,
                        "security_store_status": "error",
                    },
                    message="安全存储后端不可用",
                ).model_dump(mode="json"),
            )
        return ok(
            {
                "status": "ok",
                "env": cfg.APP_ENV,
                "security_store": backend_label,
                "security_store_status": "ok",
            }
        )

    return app


app = create_app()
