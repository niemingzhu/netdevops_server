from __future__ import annotations

import logging
import secrets
import threading
import time
from collections.abc import Callable
from typing import Any

from app.core.config import settings

logger = logging.getLogger("netops.device_lock")

_LUA_RELEASE_LOCK = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('DEL', KEYS[1])
end
return 0
"""

_LUA_RENEW_LOCK = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('PEXPIRE', KEYS[1], tonumber(ARGV[2]))
end
return 0
"""


class DeviceLockError(RuntimeError):
    """设备锁异常基类"""

    error_type: str = "lock_error"


class DeviceLockUnavailableError(DeviceLockError):
    """Redis 锁服务不可用或超时（生产环境禁止降级为进程内锁）"""

    error_type = "lock_infrastructure_unavailable"


class DeviceLockRenewError(DeviceLockError):
    """设备锁自动续期失败（可能已被过期回收或 Redis 断连）"""

    error_type = "lock_renew_failed"


class DeviceLockLease:
    """
    设备分布式锁租约上下文管理器：
    - 持有期间按 renew_interval 自动执行带持有者校验的续期（Heartbeat/Renewal）
    - 强制受 max_hold_seconds 上限约束，防止异常任务无限续期
    - 退出上下文时立即终止续期线程（Event + join）并按持有者 token 安全释放锁，杜绝线程泄漏
    """

    def __init__(
        self,
        lock_manager: DeviceCollectionLock,
        device_id: int,
        token: str,
        *,
        ttl_seconds: float,
        renew_interval: float,
        max_hold_seconds: float,
        on_heartbeat: Callable[[], None] | None = None,
    ) -> None:
        self._lock_manager = lock_manager
        self.device_id = device_id
        self.token = token
        self.ttl_seconds = ttl_seconds
        self.renew_interval = max(0.05, renew_interval)
        self.max_hold_seconds = max(ttl_seconds, max_hold_seconds)
        self._on_heartbeat = on_heartbeat

        self._stop_event = threading.Event()
        self._state_lock = threading.Lock()
        self._lost = False
        self._lost_reason: str | None = None
        self._renew_count = 0
        self._started_at = time.monotonic()
        self._thread: threading.Thread | None = None

    @property
    def is_valid(self) -> bool:
        with self._state_lock:
            return not self._lost

    @property
    def lost_reason(self) -> str | None:
        with self._state_lock:
            return self._lost_reason

    @property
    def renew_count(self) -> int:
        with self._state_lock:
            return self._renew_count

    def _mark_lost(self, reason: str) -> None:
        with self._state_lock:
            self._lost = True
            self._lost_reason = reason

    def _renew_loop(self) -> None:
        while not self._stop_event.wait(self.renew_interval):
            elapsed = time.monotonic() - self._started_at
            if elapsed >= self.max_hold_seconds:
                self._mark_lost(
                    f"设备锁超过最大允许持有时间 ({int(self.max_hold_seconds)}s)，停止续期"
                )
                logger.warning(
                    "设备锁停止续期 (device_id=%s): 超过最大持有时长 %.1fs",
                    self.device_id,
                    self.max_hold_seconds,
                )
                return

            try:
                ok = self._lock_manager.renew(
                    self.device_id,
                    self.token,
                    ttl_seconds=self.ttl_seconds,
                )
            except DeviceLockUnavailableError as exc:
                self._mark_lost(f"设备锁续期时 Redis 异常: {exc}")
                logger.error("设备锁续期基础设施异常 (device_id=%s): %s", self.device_id, type(exc).__name__)
                return
            except Exception as exc:
                self._mark_lost(f"设备锁续期异常 ({type(exc).__name__})")
                logger.error("设备锁续期异常 (device_id=%s): %s", self.device_id, type(exc).__name__)
                return

            if not ok:
                self._mark_lost("设备锁续期失败：锁已过期或不再由当前任务持有")
                logger.warning("设备锁续期校验失败 (device_id=%s): 持有者不匹配或已过期", self.device_id)
                return

            with self._state_lock:
                self._renew_count += 1

            if self._on_heartbeat is not None:
                try:
                    self._on_heartbeat()
                except Exception as exc:
                    logger.debug(
                        "设备锁续期心跳回调异常 (device_id=%s): %s",
                        self.device_id,
                        type(exc).__name__,
                    )

    def start_renewal(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._renew_loop,
            name=f"netops-lock-renew-{self.device_id}",
            daemon=True,
        )
        self._thread.start()

    def close(self) -> bool:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        try:
            return self._lock_manager.release(self.device_id, self.token)
        except DeviceLockUnavailableError as exc:
            logger.warning("释放设备锁时 Redis 不可用 (device_id=%s): %s", self.device_id, type(exc).__name__)
            return False

    def __enter__(self) -> DeviceLockLease:
        self.start_renewal()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()


class DeviceCollectionLock:
    """
    生产级设备分布式互斥锁：
    - 生产环境强制使用 Redis 分布式锁，Redis 不可用/超时/断连时抛出 DeviceLockUnavailableError，严禁降级内存锁
    - 开发与单元测试环境仅在显式配置 allow_memory_lock=True（且 APP_ENV != production）时启用进程内锁
    - 支持获取、占用检测、持有者校验续期、持有者校验释放、动态 TTL 与自动续期 Lease
    """

    def __init__(
        self,
        redis_client: Any | None = None,
        *,
        prefix: str = "netops:dev_lock:",
        app_env: str | None = None,
        redis_url: str | None = None,
        allow_memory_lock: bool | None = None,
    ) -> None:
        self._prefix = prefix
        self._app_env = app_env
        self._redis_url = redis_url
        self._allow_memory_lock = allow_memory_lock
        self._redis = redis_client
        self._redis_init_attempted = redis_client is not None
        self._init_lock = threading.Lock()
        self._mem_lock = threading.Lock()
        self._mem_entries: dict[str, tuple[str, float]] = {}

    def _effective_env(self) -> str:
        return self._app_env if self._app_env is not None else settings.APP_ENV

    def _effective_redis_url(self) -> str | None:
        return self._redis_url if self._redis_url is not None else settings.REDIS_URL

    def _memory_fallback_allowed(self) -> bool:
        if self._effective_env() == "production":
            return False
        if self._allow_memory_lock is not None:
            return self._allow_memory_lock
        return settings.COLLECTION_ALLOW_MEMORY_LOCK

    def _key(self, device_id: int) -> str:
        return f"{self._prefix}{device_id}"

    def _get_redis_client(self) -> Any | None:
        """
        返回可用的 Redis 客户端；若未配置 Redis 或连接失败：
        - 生产环境或未显式开启 allow_memory_lock 时，一律抛出 DeviceLockUnavailableError（绝不静默降级）
        - 仅在非生产且显式允许内存锁且未配置 Redis（或外部显式允许）时返回 None 走内存锁
        """
        if self._redis is not None:
            return self._redis

        url = self._effective_redis_url()
        if url and url.strip():
            with self._init_lock:
                if self._redis is not None:
                    return self._redis
                try:
                    import redis  # type: ignore[import-not-found]

                    client = redis.Redis.from_url(
                        url,
                        decode_responses=True,
                        socket_connect_timeout=2,
                        socket_timeout=2,
                    )
                    client.ping()
                    self._redis = client
                    self._redis_init_attempted = True
                    return self._redis
                except Exception as exc:
                    # 严禁记录完整 Redis URL（可能包含密码），仅记录异常类型
                    logger.error(
                        "设备分布式锁连接 Redis 失败 (env=%s, err=%s)",
                        self._effective_env(),
                        type(exc).__name__,
                    )
                    raise DeviceLockUnavailableError(
                        f"Redis 分布式锁服务不可用 ({type(exc).__name__})"
                    ) from exc

        if self._memory_fallback_allowed():
            return None

        raise DeviceLockUnavailableError(
            "未配置 Redis 分布式锁服务（生产环境禁止降级内存锁；开发/测试环境请显式启用 COLLECTION_ALLOW_MEMORY_LOCK）"
        )

    @staticmethod
    def compute_ttl(timeout_seconds: int | None = None, retry_times: int = 0) -> int:
        """
        根据单设备超时与重试配置动态计算合理初始 TTL（配合自动续期，既避免短于单次操作，又防止 Worker 崩溃后死锁过久）
        """
        base_ttl = settings.COLLECTION_DEVICE_LOCK_TTL
        if timeout_seconds is None:
            return base_ttl
        # 初始 TTL 至少覆盖单次操作超时 + 30s 余量，并受合理上限控制（长耗时由自动续期接管）
        suggested = max(base_ttl, min(int(timeout_seconds) + 30, 360))
        if retry_times > 0:
            suggested = max(suggested, min(int(timeout_seconds) + 45, 360))
        return suggested

    def acquire(self, device_id: int, ttl_seconds: float | None = None) -> str | None:
        ttl = float(ttl_seconds if ttl_seconds is not None else settings.COLLECTION_DEVICE_LOCK_TTL)
        ttl_ms = max(100, int(round(ttl * 1000)))
        token = secrets.token_hex(16)
        key = self._key(device_id)

        client = self._get_redis_client()
        if client is not None:
            try:
                ok = client.set(key, token, nx=True, px=ttl_ms)
            except Exception as exc:
                logger.error(
                    "获取 Redis 设备锁异常 (device_id=%s, err=%s)",
                    device_id,
                    type(exc).__name__,
                )
                raise DeviceLockUnavailableError(
                    f"Redis 加锁失败 ({type(exc).__name__})"
                ) from exc
            if not ok:
                logger.info("设备锁已被占用 (device_id=%s)", device_id)
                return None
            return token

        # 显式启用的开发/测试进程内锁
        now = time.monotonic()
        with self._mem_lock:
            existing = self._mem_entries.get(key)
            if existing and existing[1] > now:
                logger.info("进程内设备锁已被占用 (device_id=%s)", device_id)
                return None
            self._mem_entries[key] = (token, now + ttl)
            return token

    def is_locked(self, device_id: int) -> bool:
        """检测指定设备当前是否处于锁占用状态"""
        key = self._key(device_id)
        client = self._get_redis_client()
        if client is not None:
            try:
                return bool(client.exists(key))
            except Exception as exc:
                logger.error(
                    "检测 Redis 设备锁状态异常 (device_id=%s, err=%s)",
                    device_id,
                    type(exc).__name__,
                )
                raise DeviceLockUnavailableError(
                    f"Redis 锁状态检测失败 ({type(exc).__name__})"
                ) from exc

        now = time.monotonic()
        with self._mem_lock:
            existing = self._mem_entries.get(key)
            if not existing:
                return False
            if existing[1] <= now:
                self._mem_entries.pop(key, None)
                return False
            return True

    def renew(self, device_id: int, token: str | None, ttl_seconds: float | None = None) -> bool:
        """带持有者身份校验的锁续期（非当前持有者或已过期返回 False）"""
        if not token:
            return False
        ttl = float(ttl_seconds if ttl_seconds is not None else settings.COLLECTION_DEVICE_LOCK_TTL)
        ttl_ms = max(100, int(round(ttl * 1000)))
        key = self._key(device_id)

        client = self._get_redis_client()
        if client is not None:
            try:
                if hasattr(client, "eval"):
                    return bool(client.eval(_LUA_RENEW_LOCK, 1, key, token, str(ttl_ms)))
                if client.get(key) == token:
                    if hasattr(client, "pexpire"):
                        return bool(client.pexpire(key, ttl_ms))
                    return bool(client.expire(key, max(1, int(ttl))))
                return False
            except Exception as exc:
                logger.error(
                    "续期 Redis 设备锁异常 (device_id=%s, err=%s)",
                    device_id,
                    type(exc).__name__,
                )
                raise DeviceLockUnavailableError(
                    f"Redis 锁续期失败 ({type(exc).__name__})"
                ) from exc

        now = time.monotonic()
        with self._mem_lock:
            existing = self._mem_entries.get(key)
            if not existing or existing[1] <= now or existing[0] != token:
                return False
            self._mem_entries[key] = (token, now + ttl)
            return True

    def release(self, device_id: int, token: str | None) -> bool:
        """带持有者身份校验的锁释放（绝不误删其他 Worker 持有的锁）"""
        if not token:
            return False
        key = self._key(device_id)

        client = self._get_redis_client()
        if client is not None:
            try:
                if hasattr(client, "eval"):
                    return bool(client.eval(_LUA_RELEASE_LOCK, 1, key, token))
                if client.get(key) == token:
                    client.delete(key)
                    return True
                return False
            except Exception as exc:
                logger.error(
                    "释放 Redis 设备锁异常 (device_id=%s, err=%s)",
                    device_id,
                    type(exc).__name__,
                )
                raise DeviceLockUnavailableError(
                    f"Redis 释放锁失败 ({type(exc).__name__})"
                ) from exc

        with self._mem_lock:
            existing = self._mem_entries.get(key)
            if existing and existing[0] == token:
                self._mem_entries.pop(key, None)
                return True
            return False

    def acquire_lease(
        self,
        device_id: int,
        *,
        timeout_seconds: int | None = None,
        retry_times: int = 0,
        ttl_seconds: float | None = None,
        renew_interval: float | None = None,
        max_hold_seconds: float | None = None,
        on_heartbeat: Callable[[], None] | None = None,
    ) -> DeviceLockLease | None:
        """获取带自动续期守护的设备锁租约；若锁被占用返回 None；若 Redis 故障抛 DeviceLockUnavailableError"""
        eff_ttl = (
            float(ttl_seconds)
            if ttl_seconds is not None
            else float(self.compute_ttl(timeout_seconds=timeout_seconds, retry_times=retry_times))
        )
        eff_interval = (
            float(renew_interval)
            if renew_interval is not None
            else min(float(settings.COLLECTION_LOCK_RENEW_INTERVAL), max(0.05, eff_ttl / 3.0))
        )
        eff_max_hold = (
            float(max_hold_seconds)
            if max_hold_seconds is not None
            else max(
                float(settings.COLLECTION_LOCK_MAX_HOLD_SECONDS),
                float((timeout_seconds or settings.COLLECTION_DEVICE_TIMEOUT) * (retry_times + 1) + 60),
            )
        )

        token = self.acquire(device_id, ttl_seconds=eff_ttl)
        if not token:
            return None
        return DeviceLockLease(
            self,
            device_id,
            token,
            ttl_seconds=eff_ttl,
            renew_interval=eff_interval,
            max_hold_seconds=eff_max_hold,
            on_heartbeat=on_heartbeat,
        )

    def reset_memory(self) -> None:
        with self._mem_lock:
            self._mem_entries.clear()


device_collection_lock = DeviceCollectionLock()
