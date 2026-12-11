from __future__ import annotations

import base64
import logging
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any, Protocol

from app.core.config import Settings, settings

logger = logging.getLogger("netops.captcha")

# 排除易混淆字符 0/O/1/I/l
CAPTCHA_CHARSET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
MAX_STORE_SIZE = 5000

_LUA_GETDEL = """
local val = redis.call('GET', KEYS[1])
if val then
    redis.call('DEL', KEYS[1])
end
return val
"""


class CaptchaBackend(Protocol):
    def set(self, captcha_id: str, code: str, ttl_seconds: int) -> None: ...
    def pop(self, captcha_id: str) -> str | None: ...
    def peek(self, captcha_id: str) -> str | None: ...
    def ping(self) -> bool: ...


@dataclass
class _CaptchaEntry:
    code: str
    expires_at: float


class MemoryCaptchaBackend:
    """单进程线程安全内存存储（仅限本地开发/测试环境使用）"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: dict[str, _CaptchaEntry] = {}

    def _cleanup_expired_locked(self, now: float) -> None:
        expired_keys = [k for k, v in self._items.items() if v.expires_at <= now]
        for k in expired_keys:
            self._items.pop(k, None)
        if len(self._items) > MAX_STORE_SIZE:
            oldest = sorted(self._items.items(), key=lambda kv: kv[1].expires_at)[
                : len(self._items) - MAX_STORE_SIZE + 500
            ]
            for k, _ in oldest:
                self._items.pop(k, None)

    def set(self, captcha_id: str, code: str, ttl_seconds: int) -> None:
        now = time.monotonic()
        with self._lock:
            self._cleanup_expired_locked(now)
            self._items[captcha_id] = _CaptchaEntry(code=code, expires_at=now + ttl_seconds)

    def pop(self, captcha_id: str) -> str | None:
        now = time.monotonic()
        with self._lock:
            self._cleanup_expired_locked(now)
            entry = self._items.pop(captcha_id, None)
        if not entry or entry.expires_at <= now:
            return None
        return entry.code

    def peek(self, captcha_id: str) -> str | None:
        now = time.monotonic()
        with self._lock:
            entry = self._items.get(captcha_id)
            if not entry or entry.expires_at <= now:
                return None
            return entry.code

    def ping(self) -> bool:
        return True


class RedisCaptchaBackend:
    """基于 Redis 的多 Worker 共享验证码存储（TTL 自动过期 + 一次性原子消费）"""

    def __init__(self, redis_client: Any, prefix: str = "netops:captcha:") -> None:
        self._redis = redis_client
        self._prefix = prefix

    def _key(self, captcha_id: str) -> str:
        return f"{self._prefix}{captcha_id}"

    @staticmethod
    def _decode(val: Any) -> str | None:
        if val is None:
            return None
        if isinstance(val, bytes):
            return val.decode("utf-8")
        return str(val)

    def set(self, captcha_id: str, code: str, ttl_seconds: int) -> None:
        self._redis.set(self._key(captcha_id), code, ex=ttl_seconds)

    def pop(self, captcha_id: str) -> str | None:
        key = self._key(captcha_id)
        if hasattr(self._redis, "getdel"):
            try:
                return self._decode(self._redis.getdel(key))
            except Exception:
                pass
        if hasattr(self._redis, "eval"):
            return self._decode(self._redis.eval(_LUA_GETDEL, 1, key))
        val = self._redis.get(key)
        if val is not None:
            self._redis.delete(key)
        return self._decode(val)

    def peek(self, captcha_id: str) -> str | None:
        return self._decode(self._redis.get(self._key(captcha_id)))

    def ping(self) -> bool:
        return bool(self._redis.ping())


def build_captcha_backend(cfg: Settings | None = None) -> CaptchaBackend:
    """
    构建验证码存储后端：
    - 生产环境（APP_ENV == 'production'）：强制使用 Redis 且执行 ping() 校验，失败直接 Fail-Closed 抛出 RuntimeError，绝不静默回退内存。
    - 开发/测试环境：配置了 REDIS_URL 时优先连接 Redis，未配置时允许使用单进程内存后端。
    """
    active_cfg = cfg or settings
    if active_cfg.APP_ENV == "production":
        if not active_cfg.REDIS_URL:
            raise RuntimeError("生产环境必须配置 REDIS_URL，禁止验证码回退单进程内存存储")
        try:
            import redis  # type: ignore[import-not-found]

            client = redis.Redis.from_url(
                active_cfg.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
            client.ping()
            logger.info("生产环境图形验证码已连接共享 Redis 存储")
            return RedisCaptchaBackend(client, prefix=active_cfg.CAPTCHA_REDIS_PREFIX)
        except Exception as exc:
            logger.error("生产环境 Redis 验证码存储不可用，已阻止启动（Fail-Closed）: %s", exc)
            raise RuntimeError(f"生产环境 Redis 验证码存储连接失败: {exc}") from exc

    if active_cfg.REDIS_URL:
        try:
            import redis  # type: ignore[import-not-found]

            client = redis.Redis.from_url(
                active_cfg.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
            client.ping()
            logger.info("图形验证码已启用 Redis 共享存储后端")
            return RedisCaptchaBackend(client, prefix=active_cfg.CAPTCHA_REDIS_PREFIX)
        except Exception as exc:
            logger.warning("非生产环境初始化 Redis 验证码存储失败，回退至单进程内存模式: %s", exc)

    return MemoryCaptchaBackend()


class CaptchaStore:
    """图形验证码管理器（支持 Redis / 内存双后端、TTL 过期与一次性原子消费防重放）"""

    def __init__(self, backend: CaptchaBackend | None = None) -> None:
        self._backend: CaptchaBackend = backend or build_captcha_backend()

    def set_backend(self, backend: CaptchaBackend) -> None:
        self._backend = backend

    @property
    def backend_name(self) -> str:
        return type(self._backend).__name__

    def is_healthy(self) -> bool:
        try:
            return self._backend.ping()
        except Exception:
            return False

    def _render_svg(self, code: str) -> str:
        width, height = 132, 42
        palette = ["#1d4ed8", "#0369a1", "#4338ca", "#0f766e", "#1e3a8a", "#6d28d9"]
        line_colors = ["#93c5fd", "#a5b4fc", "#67e8f9", "#cbd5e1", "#c4b5fd"]

        lines_svg: list[str] = []
        for _ in range(5):
            x1 = secrets.randbelow(20)
            y1 = 6 + secrets.randbelow(height - 12)
            cx = 30 + secrets.randbelow(width - 60)
            cy = 4 + secrets.randbelow(height - 8)
            x2 = width - 20 + secrets.randbelow(20)
            y2 = 6 + secrets.randbelow(height - 12)
            color = secrets.choice(line_colors)
            lines_svg.append(
                f'<path d="M {x1} {y1} Q {cx} {cy} {x2} {y2}" '
                f'stroke="{color}" stroke-width="1.3" fill="none" opacity="0.75" />'
            )

        dots_svg: list[str] = []
        for _ in range(26):
            cx = 4 + secrets.randbelow(width - 8)
            cy = 4 + secrets.randbelow(height - 8)
            r = 1 + (secrets.randbelow(10) / 10.0)
            color = secrets.choice(line_colors)
            dots_svg.append(f'<circle cx="{cx}" cy="{cy}" r="{r:.1f}" fill="{color}" opacity="0.65" />')

        chars_svg: list[str] = []
        for idx, ch in enumerate(code):
            x = 18 + idx * 27 + secrets.randbelow(5)
            y = 28 + secrets.randbelow(5) - 2
            angle = secrets.randbelow(33) - 16
            font_size = 22 + secrets.randbelow(4)
            color = secrets.choice(palette)
            chars_svg.append(
                f'<text x="{x}" y="{y}" fill="{color}" font-size="{font_size}" '
                f'font-weight="700" font-family="Segoe UI, Arial, sans-serif" '
                f'transform="rotate({angle} {x} {y})">{ch}</text>'
            )

        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">'
            '<defs><linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">'
            '<stop offset="0%" stop-color="#f0f6ff"/>'
            '<stop offset="100%" stop-color="#e6eefc"/>'
            "</linearGradient></defs>"
            f'<rect width="{width}" height="{height}" rx="6" fill="url(#bg)"/>'
            f'{"".join(lines_svg)}'
            f'{"".join(dots_svg)}'
            f'{"".join(chars_svg)}'
            "</svg>"
        )
        encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
        return f"data:image/svg+xml;base64,{encoded}"

    def generate(self) -> tuple[str, str, int]:
        code = "".join(secrets.choice(CAPTCHA_CHARSET) for _ in range(4))
        captcha_id = secrets.token_urlsafe(18)
        ttl = settings.CAPTCHA_EXPIRE_SECONDS
        self._backend.set(captcha_id, code, ttl)
        return captcha_id, self._render_svg(code), ttl

    def verify(self, captcha_id: str | None, captcha_code: str | None) -> bool:
        if not captcha_id or not captcha_code:
            return False
        expected = self._backend.pop(captcha_id.strip())
        if not expected:
            return False
        return secrets.compare_digest(expected.upper(), captcha_code.strip().upper())

    def peek_code_for_testing(self, captcha_id: str) -> str | None:
        """仅供自动化测试读取验证码明文使用，不对外暴露"""
        return self._backend.peek(captcha_id)


captcha_store = CaptchaStore()
