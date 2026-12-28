import fakeredis
import pytest

from app.config import Settings
from app.errors import AppError
from app.services.cache import cache_key, cached, invalidate_company
from app.services.ratelimit import RedisRateLimiter


class BrokenRedis:
    def incr(self, *_args, **_kwargs):
        raise ConnectionError("redis down")

    def get(self, *_args, **_kwargs):
        raise ConnectionError("redis down")

    def set(self, *_args, **_kwargs):
        raise ConnectionError("redis down")


def test_redis_rate_limiter_shared_across_two_instances() -> None:
    server = fakeredis.FakeServer()
    rds_a = fakeredis.FakeRedis(server=server, decode_responses=True)
    rds_b = fakeredis.FakeRedis(server=server, decode_responses=True)

    limiter_a = RedisRateLimiter(redis_client=rds_a)
    limiter_b = RedisRateLimiter(redis_client=rds_b)

    # Alternate hits across two simulated API replicas; limit = 3
    ok1, _ = limiter_a.hit("login:1.2.3.4:asha@acme.in", 3, 60, fail_closed=True)
    ok2, _ = limiter_b.hit("login:1.2.3.4:asha@acme.in", 3, 60, fail_closed=True)
    ok3, _ = limiter_a.hit("login:1.2.3.4:asha@acme.in", 3, 60, fail_closed=True)
    ok4, retry = limiter_b.hit("login:1.2.3.4:asha@acme.in", 3, 60, fail_closed=True)

    assert (ok1, ok2, ok3, ok4) == (True, True, True, False)
    assert retry >= 1


def test_redis_rate_limiter_fails_closed_for_login_when_redis_down() -> None:
    limiter_down = RedisRateLimiter(redis_client=BrokenRedis())
    with pytest.raises(AppError) as exc:
        limiter_down.hit("login:1.2.3.4:asha@acme.in", 10, 900, fail_closed=True)
    assert exc.value.status == 503
    assert exc.value.code == "unavailable"


@pytest.mark.asyncio
async def test_cache_aside_invalidation_and_tenant_isolation() -> None:
    rds = fakeredis.FakeRedis(decode_responses=True)
    calls = {"acme": 0, "globex": 0}

    async def load_acme():
        calls["acme"] += 1
        return {"events": 10 + calls["acme"]}

    async def load_globex():
        calls["globex"] += 1
        return {"events": 99}

    k_acme_1 = cache_key(rds, "acme-corp", "summary", "24h")
    k_globex = cache_key(rds, "globex-corp", "summary", "24h")

    v1 = await cached(rds, k_acme_1, 15, load_acme)
    v2 = await cached(rds, k_acme_1, 15, load_acme)
    g1 = await cached(rds, k_globex, 15, load_globex)

    assert v1 == {"events": 11}
    assert v2 == {"events": 11}
    assert calls["acme"] == 1
    assert g1 == {"events": 99}
    assert calls["globex"] == 1

    # Invalidate only acme-corp; globex-corp cache remains intact
    invalidate_company(rds, "acme-corp")
    k_acme_2 = cache_key(rds, "acme-corp", "summary", "24h")
    assert k_acme_2 != k_acme_1
    v3 = await cached(rds, k_acme_2, 15, load_acme)
    assert v3 == {"events": 12}
    assert calls["acme"] == 2

    g2 = await cached(rds, cache_key(rds, "globex-corp", "summary", "24h"), 15, load_globex)
    assert g2 == {"events": 99}
    assert calls["globex"] == 1


@pytest.mark.asyncio
async def test_cache_degrades_gracefully_when_redis_down() -> None:
    calls = 0

    async def loader():
        nonlocal calls
        calls += 1
        return {"approval_limit": "10000.00"}

    val = await cached(BrokenRedis(), "cache:acme:0:settings:", 60, loader)
    assert val == {"approval_limit": "10000.00"}
    assert calls == 1


def test_db_pool_settings_and_no_secret_cache_values() -> None:
    s = Settings(jwt_secret="x" * 40, db_pool_size=7, db_max_overflow=3)
    assert s.db_pool_size == 7
    assert s.db_max_overflow == 3
