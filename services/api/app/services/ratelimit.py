import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from typing import Any

from fastapi import Request

from app.config import get_settings
from app.errors import AppError, rate_limited


class SlidingWindowLimiter:
    """In-memory fallback limiter used strictly in ENVIRONMENT=test."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_s: int) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window_s:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window_s - (now - q[0])) + 1)
                return False, retry_after
            q.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


class RedisRateLimiter:
    """Shared fixed-window rate limiter backed by Redis (safe across API replicas)."""

    def __init__(self, redis_client: Any | None = None) -> None:
        self._redis = redis_client
        self._test_fallback = SlidingWindowLimiter()

    def set_redis_client(self, redis_client: Any | None) -> None:
        self._redis = redis_client

    def _get_client(self) -> Any | None:
        if self._redis is not None:
            return self._redis
        settings = get_settings()
        if settings.environment == "test":
            return None
        import redis

        self._redis = redis.Redis.from_url(
            settings.redis_url, decode_responses=True, socket_connect_timeout=1, socket_timeout=1
        )
        return self._redis

    def hit(self, key: str, limit: int, window_s: int, *, fail_closed: bool = False) -> tuple[bool, int]:
        settings = get_settings()
        try:
            rds = self._get_client()
        except Exception as exc:
            if fail_closed:
                raise AppError(503, "unavailable", "Rate limiting service unavailable.") from exc
            if settings.environment == "test":
                return self._test_fallback.hit(key, limit, window_s)
            return True, 0

        if rds is None:
            return self._test_fallback.hit(key, limit, window_s)

        rl_key = f"rl:{key}"
        try:
            n = int(rds.incr(rl_key))
            if n == 1:
                rds.expire(rl_key, window_s)
            ttl = int(rds.ttl(rl_key))
            retry_after = max(ttl, 1)
            return n <= limit, 0 if n <= limit else retry_after
        except Exception as exc:
            if fail_closed:
                raise AppError(503, "unavailable", "Rate limiting service unavailable.") from exc
            return True, 0

    def reset(self) -> None:
        self._test_fallback.reset()


limiter = RedisRateLimiter()


def client_ip(request: Request) -> str:
    settings = get_settings()
    if settings.trusted_proxy:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limit(
    name: str,
    limit: int,
    window_s: int,
    key_fn: Callable[[Request], str],
    *,
    fail_closed: bool = False,
) -> Callable[[Request], None]:
    def _dep(request: Request) -> None:
        key = f"{name}:{key_fn(request)}"
        ok, retry_after = limiter.hit(key, limit, window_s, fail_closed=fail_closed)
        if not ok:
            raise rate_limited(retry_after)

    return _dep
