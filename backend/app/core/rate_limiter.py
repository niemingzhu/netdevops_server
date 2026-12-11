from __future__ import annotations

import logging
import math
import threading
import time
from dataclasses import dataclass
from typing import Any, Protocol

from app.core.config import settings

logger = logging.getLogger("netops.rate_limiter")


@dataclass
class RateLimitCheckResult:
    allowed: bool
    retry_after_seconds: int = 0
    dimension: str | None = None  # "account" | "ip"


class RateLimitBackend(Protocol):
    def get_lock_ttl(self, key: str) -> int: ...
    def incr_failure(self, key: str, window_seconds: int) -> int: ...
    def set_lock(self, key: str, lockout_seconds: int) -> None: ...
    def clear(self, *keys: str) -> None: ...
    def reset_all(self) -> None: ...


class MemoryRateLimitBackend:
    """线程安全内存限流存储（单进程开发/测试默认）"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[str, tuple[int, float]] = {}
        self._locks: dict[str, float] = {}

    def get_lock_ttl(self, key: str) -> int:
        now = time.monotonic()
        with self._lock:
            expires_at = self._locks.get(key)
            if not expires_at:
                return 0
            if expires_at <= now:
                self._locks.pop(key, None)
                return 0
            return max(1, math.ceil(expires_at - now))

    def incr_failure(self, key: str, window_seconds: int) -> int:
        now = time.monotonic()
        with self._lock:
            current = self._counters.get(key)
            if not current or current[1] <= now:
                self._counters[key] = (1, now + window_seconds)
                return 1
            count = current[0] + 1
            self._counters[key] = (count, current[1])
            return count

    def set_lock(self, key: str, lockout_seconds: int) -> None:
        now = time.monotonic()
        with self._lock:
            self._locks[key] = now + lockout_seconds

    def clear(self, *keys: str) -> None:
        with self._lock:
            for key in keys:
                self._counters.pop(key, None)
                self._locks.pop(key, None)

    def reset_all(self) -> None:
        with self._lock:
            self._counters.clear()
            self._locks.clear()


class RedisRateLimitBackend:
    """基于 Redis 的多 Worker 共享登录限流存储"""

    def __init__(self, redis_client: Any, prefix: str = "netops:login_rl:") -> None:
        self._redis = redis_client
        self._prefix = prefix

    def _k(self, key: str) -> str:
        return f"{self._prefix}{key}"

    def get_lock_ttl(self, key: str) -> int:
        ttl = self._redis.ttl(self._k(key))
        return int(ttl) if ttl and int(ttl) > 0 else 0

    def incr_failure(self, key: str, window_seconds: int) -> int:
        full_key = self._k(key)
        count = int(self._redis.incr(full_key))
        if count == 1:
            self._redis.expire(full_key, window_seconds)
        return count

    def set_lock(self, key: str, lockout_seconds: int) -> None:
        self._redis.set(self._k(key), "1", ex=lockout_seconds)

    def clear(self, *keys: str) -> None:
        if keys:
            self._redis.delete(*(self._k(k) for k in keys))

    def reset_all(self) -> None:
        # 仅在测试中使用，生产环境不清空整个 Redis
        pass


def _build_rate_limit_backend() -> RateLimitBackend:
    if settings.REDIS_URL:
        try:
            import redis  # type: ignore[import-not-found]

            client = redis.Redis.from_url(
                settings.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
            logger.info("登录频率限制已启用 Redis 共享存储后端")
            return RedisRateLimitBackend(client, prefix=settings.RATE_LIMIT_REDIS_PREFIX)
        except Exception as exc:
            logger.warning("初始化 Redis 限流存储失败，回退至单进程内存模式: %s", exc)
    return MemoryRateLimitBackend()


class LoginRateLimiter:
    """账号 + IP 双维度登录失败频率限制与临时锁定保护"""

    def __init__(self, backend: RateLimitBackend | None = None) -> None:
        self._backend: RateLimitBackend = backend or _build_rate_limit_backend()

    def set_backend(self, backend: RateLimitBackend) -> None:
        self._backend = backend

    @staticmethod
    def _norm_account(username: str | None) -> str:
        return (username or "").strip().lower()

    @staticmethod
    def _norm_ip(client_ip: str | None) -> str:
        return (client_ip or "unknown").strip()

    def check_allowed(self, username: str | None, client_ip: str | None) -> RateLimitCheckResult:
        if not settings.LOGIN_RATE_LIMIT_ENABLED:
            return RateLimitCheckResult(allowed=True)

        ip = self._norm_ip(client_ip)
        ip_ttl = self._backend.get_lock_ttl(f"lock:ip:{ip}")
        if ip_ttl > 0:
            return RateLimitCheckResult(allowed=False, retry_after_seconds=ip_ttl, dimension="ip")

        account = self._norm_account(username)
        if account:
            acc_ttl = self._backend.get_lock_ttl(f"lock:acc:{account}")
            if acc_ttl > 0:
                return RateLimitCheckResult(
                    allowed=False, retry_after_seconds=acc_ttl, dimension="account"
                )

        return RateLimitCheckResult(allowed=True)

    def record_failure(
        self,
        *,
        username: str | None = None,
        client_ip: str | None = None,
        count_account: bool = True,
    ) -> RateLimitCheckResult:
        """记录登录失败；验证码错误时建议 count_account=False 仅计入 IP，避免恶意 DoS 锁他人账号"""
        if not settings.LOGIN_RATE_LIMIT_ENABLED:
            return RateLimitCheckResult(allowed=True)

        window = settings.LOGIN_FAIL_WINDOW_SECONDS
        lockout = settings.LOGIN_LOCKOUT_SECONDS

        ip = self._norm_ip(client_ip)
        ip_fails = self._backend.incr_failure(f"fail:ip:{ip}", window)
        if ip_fails >= settings.LOGIN_MAX_FAILED_ATTEMPTS_IP:
            self._backend.set_lock(f"lock:ip:{ip}", lockout)
            return RateLimitCheckResult(allowed=False, retry_after_seconds=lockout, dimension="ip")

        account = self._norm_account(username)
        if count_account and account:
            acc_fails = self._backend.incr_failure(f"fail:acc:{account}", window)
            if acc_fails >= settings.LOGIN_MAX_FAILED_ATTEMPTS_ACCOUNT:
                self._backend.set_lock(f"lock:acc:{account}", lockout)
                return RateLimitCheckResult(
                    allowed=False, retry_after_seconds=lockout, dimension="account"
                )

        return RateLimitCheckResult(allowed=True)

    def record_success(self, username: str | None, client_ip: str | None = None) -> None:
        """登录成功后清除账号维度的失败计数与锁定态"""
        account = self._norm_account(username)
        if account:
            self._backend.clear(f"fail:acc:{account}", f"lock:acc:{account}")

    def reset_all(self) -> None:
        self._backend.reset_all()


login_rate_limiter = LoginRateLimiter()
