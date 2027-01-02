from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.config import get_settings
from app.data.live_provider import LiveProvider
from app.data.mock_provider import MockProvider
from app.data.provider import TxnFilters, UserRef


@pytest.mark.asyncio
async def test_mock_determinism_and_tenant_isolation() -> None:
    settings = get_settings()
    p1 = MockProvider(settings)
    p2 = MockProvider(settings)

    page1_a = await p1.list_transactions("acme-corp", TxnFilters(), limit=50, cursor=None)
    page1_b = await p2.list_transactions("acme-corp", TxnFilters(), limit=50, cursor=None)
    assert [t.model_dump(mode="json") for t in page1_a.items] == [
        t.model_dump(mode="json") for t in page1_b.items
    ]

    other = await p1.list_transactions("globex-corp", TxnFilters(), limit=50, cursor=None)
    assert page1_a.items[0].txn_id != other.items[0].txn_id

    # Cross-tenant get returns None
    assert await p1.get_transaction("globex-corp", page1_a.items[0].txn_id) is None

    # Alert IDs are distinct across companies
    alerts_a = await p1.list_alerts("acme-corp", None, None, limit=50, cursor=None)
    alerts_b = await p1.list_alerts("globex-corp", None, None, limit=50, cursor=None)
    assert alerts_a.items[0].alert_id != alerts_b.items[0].alert_id
    assert alerts_a.items[0].alert_id < 2**53
    assert await p1.get_alert("globex-corp", alerts_a.items[0].alert_id) is None


@pytest.mark.asyncio
async def test_mock_pagination_complete_and_no_duplicates() -> None:
    p = MockProvider(get_settings())
    seen = []
    cursor = None
    while True:
        page = await p.list_transactions("acme-corp", TxnFilters(), limit=200, cursor=cursor)
        seen.extend(t.txn_id for t in page.items)
        if page.next_cursor is None:
            break
        cursor = page.next_cursor
    assert len(seen) == 5000
    assert len(set(seen)) == 5000


@pytest.mark.asyncio
async def test_mock_review_overlay_and_aggregations() -> None:
    p = MockProvider(get_settings())
    alerts = await p.list_alerts("acme-corp", "OPEN", None, limit=10, cursor=None)
    target = alerts.items[0]

    updated = await p.update_alert(
        "acme-corp",
        target.alert_id,
        "CONFIRMED_FRAUD",
        "Verified duplicate",
        UserRef(user_id=uuid4(), name="Asha Rao"),
    )
    assert updated is not None
    assert updated.status == "CONFIRMED_FRAUD"
    assert updated.note == "Verified duplicate"
    assert updated.resolved_at is not None

    summary = await p.summary("acme-corp", "24h")
    assert (
        summary.decision_mix.APPROVE + summary.decision_mix.REVIEW + summary.decision_mix.BLOCK
        == summary.events
    )

    ts = await p.timeseries("acme-corp", "1h")
    assert ts.bucket == "5m"
    assert len(ts.points) == 12

    ts_7d = await p.timeseries("acme-corp", "7d")
    assert ts_7d.bucket == "6h"
    assert len(ts_7d.points) == 28

    cats = await p.by_category("acme-corp", "7d")
    assert len(cats.items) == 8

    top = await p.top_risk("acme-corp", "employee", "7d")
    assert len(top.items) <= 10

    stats = await p.system_stats("acme-corp")
    assert stats.model_version == "demo"


@pytest.mark.asyncio
async def test_live_provider_source_and_unavailable_telemetry() -> None:
    live = LiveProvider()
    assert live.source == "live"
    stats = await live.system_stats("acme-corp")
    assert stats.model_version == "rules-only"
    assert isinstance(stats.stats_available, bool)
    assert isinstance(stats.lag_available, bool)
    assert isinstance(stats.heartbeat_age_s, float | int) or stats.heartbeat_age_s is None
    assert datetime.now(UTC) is not None
