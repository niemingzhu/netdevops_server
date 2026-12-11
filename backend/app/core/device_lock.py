from __future__ import annotations

import logging
import secrets
import threading
import time
from typing import Any

from app.core.config import settings

logger = logging.getLogger("netops.device_lock")

_LUA_RELEASE_LOCK = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('DEL', KEYS[1])
end
return 0
"""


class DeviceCollectionLock:
    """
    设备级互斥锁（支持 Redis 分布式锁 + 单进程内存锁回退）：
    - 同一设备不允许多个采集任务并发执行
    - 强制 TTL 自动过期，避免 Worker 异常退出导致死锁
    - 释放时比对持有者 token，防止误删其他 Worker 的锁
    """

    def __init__(self, redis_client: Any | None = None, prefix: str = "netops:dev_lock:") -> None:
        self._prefix = prefix
        self._redis = redis_client
        self._mem_lock = threading.Lock()
        self._mem_entries: dict[str, tuple[str, float]] = {}

        if self._redis is None and settings.REDIS_URL:
            try:
                import redis  # type: ignore[import-not-found]

                client = redis.Redis.from_url(
                    settings.REDIS_URL,
                    decode_responses=True,
                    socket_connect_timeout=2,
                    socket_timeout=2,
                )
                client.ping()
                self._redis = client
            except Exception as exc:
                if settings.APP_ENV == "production":
                    logger.error("生产环境设备采集分布式锁连接 Redis 失败: %s", exc)
                else:
                    logger.warning("非生产环境设备锁回退至进程内存模式: %s", exc)

    def _key(self, device_id: int) -> str:
        return f"{self._prefix}{device_id}"

    def acquire(self, device_id: int, ttl_seconds: int | None = None) -> str | None:
        ttl = ttl_seconds or settings.COLLECTION_DEVICE_LOCK_TTL
        token = secrets.token_hex(12)
        key = self._key(device_id)

        if self._redis is not None:
            ok = self._redis.set(key, token, nx=True, ex=ttl)
            return token if ok else None

        now = time.monotonic()
        with self._mem_lock:
            existing = self._mem_entries.get(key)
            if existing and existing[1] > now:
                return None
            self._mem_entries[key] = (token, now + ttl)
            return token

    def release(self, device_id: int, token: str | None) -> bool:
        if not token:
            return False
        key = self._key(device_id)

        if self._redis is not None:
            try:
                if hasattr(self._redis, "eval"):
                    return bool(self._redis.eval(_LUA_RELEASE_LOCK, 1, key, token))
                if self._redis.get(key) == token:
                    self._redis.delete(key)
                    return True
                return False
            except Exception as exc:
                logger.warning("释放 Redis 设备锁失败 (device_id=%s): %s", device_id, exc)
                return False

        with self._mem_lock:
            existing = self._mem_entries.get(key)
            if existing and existing[0] == token:
                self._mem_entries.pop(key, None)
                return True
            return False

    def reset_memory(self) -> None:
        with self._mem_lock:
            self._mem_entries.clear()


device_collection_lock = DeviceCollectionLock()
