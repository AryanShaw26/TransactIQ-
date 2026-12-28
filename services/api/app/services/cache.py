import json
from collections.abc import Awaitable, Callable
from typing import Any

import structlog

log = structlog.get_logger()

SETTINGS_CACHE_TTL = 60
ANALYTICS_CACHE_TTL = 15


def _decode(val: Any) -> str:
    if isinstance(val, bytes):
        return val.decode("utf-8")
    return str(val)


def cache_key(rds: Any, company_id: str, name: str, params: str = "") -> str:
    ver = "0"
    if rds is not None:
        try:
            raw = rds.get(f"cachever:{company_id}")
            if raw is not None:
                ver = _decode(raw)
        except Exception:
            pass
    return f"cache:{company_id}:{ver}:{name}:{params}"


async def cached(
    rds: Any,
    key: str,
    ttl: int,
    loader: Callable[[], Awaitable[Any]],
) -> Any:
    """Cache-aside helper that degrades gracefully to the loader if Redis is unavailable."""
    if rds is not None:
        try:
            hit = rds.get(key)
            if hit is not None:
                return json.loads(_decode(hit))
        except Exception:
            log.warning("cache.read_failed", key=key)

    value = await loader()

    if rds is not None:
        try:
            rds.set(key, json.dumps(value, default=str), ex=ttl)
        except Exception:
            log.warning("cache.write_failed", key=key)

    return value


def invalidate_company(rds: Any, company_id: str) -> None:
    """Bump per-company cache version so prior keys become unreachable immediately."""
    if rds is None:
        return
    try:
        rds.incr(f"cachever:{company_id}")
    except Exception:
        log.warning("cache.invalidate_failed", company_id=company_id)
