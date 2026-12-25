import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
import redis

from transactiq_core.vendor_history import VendorHistoryStore


DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://transactiq:transactiq@localhost:5432/transactiq",
)


def _psycopg_available() -> bool:
    try:
        import psycopg

        with psycopg.connect(DATABASE_URL, connect_timeout=1):
            return True
    except Exception:
        return False


def _redis_available() -> bool:
    try:
        client = redis.Redis.from_url(
            os.environ.get("REDIS_URL", "redis://localhost:6379"),
            decode_responses=False,
        )
        return client.ping()
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _psycopg_available(),
    reason="PostgreSQL integration environment is unavailable",
)


@pytest.fixture
def vendor_history():
    import psycopg

    company = "acme-cp2"
    vendor = "V-CP2"
    invoice = "INV-CP2"
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO companies (company_id, name) "
                "VALUES (%s, %s) ON CONFLICT (company_id) DO NOTHING",
                (company, "Checkpoint Test"),
            )
            cur.execute(
                "INSERT INTO vendors "
                "(vendor_id, company_id, name, onboarding_date) "
                "VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (vendor_id, company_id) DO UPDATE "
                "SET onboarding_date = EXCLUDED.onboarding_date",
                (vendor, company, "Test Vendor", datetime(2025, 12, 1, tzinfo=UTC)),
            )
        conn.commit()

    rds = redis.Redis.from_url(
        os.environ.get("REDIS_URL", "redis://localhost:6379"),
        decode_responses=False,
    )
    yield company, vendor, invoice, rds

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM transactions WHERE company_id = %s",
                (company,),
            )
            cur.execute(
                "DELETE FROM vendor_history_processed WHERE company_id = %s",
                (company,),
            )
            cur.execute(
                "DELETE FROM vendor_invoices WHERE company_id = %s",
                (company,),
            )
            cur.execute(
                "DELETE FROM vendors WHERE company_id = %s",
                (company,),
            )
        conn.commit()
    for pattern in (
        f"invoice_seen:{company}:*",
        f"invoice_vendor:{company}:{vendor}:30d",
        f"invoice_vendor_stats:{company}:{vendor}",
        f"invoice_vendor_unit_price:{company}:{vendor}",
        f"invoice_recovered_at:{company}:{vendor}",
        f"invoice_duplicate:{company}:{vendor}:*",
    ):
        keys = rds.keys(pattern)
        if keys:
            rds.delete(*keys)


def test_cross_domain_vendor_history_boundaries(vendor_history):
    import psycopg

    company, vendor, invoice, rds = vendor_history
    ts = datetime(2026, 1, 31, 12, 0, tzinfo=UTC)

    records = [
        (ts - timedelta(days=30), "EMP-0", 25.0),
        (ts - timedelta(hours=2), "EMP-1", 100.0),
        (ts - timedelta(hours=1), "EMP-BOUNDARY", 50.0),
        (ts - timedelta(days=5), "EMP-2", 300.0),
        (ts, "EMP-PEER", 999.0),
        (ts + timedelta(hours=1), "EMP-FUTURE", 2000.0),
    ]

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO companies "
                "(company_id, name) VALUES (%s, %s) "
                "ON CONFLICT (company_id) DO NOTHING",
                (company, "Checkpoint Test"),
            )
            cur.execute(
                "DELETE FROM vendors WHERE company_id = %s",
                (company,),
            )
            cur.execute(
                "INSERT INTO vendors "
                "(vendor_id, company_id, name, onboarding_date) "
                "VALUES (%s, %s, %s, %s)",
                (vendor, company, "Test Vendor", datetime(2025, 12, 1, tzinfo=UTC)),
            )
            for index, (occurred_at, employee, amount) in enumerate(records):
                cur.execute(
                    "INSERT INTO transactions "
                    "(txn_id, company_id, employee_id, vendor_id, category, amount, "
                    "currency, country, channel, occurred_at, ingested_at, score_revision) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (
                        str(uuid.uuid4()),
                        company,
                        employee,
                        vendor,
                        "vendor_invoice",
                        amount,
                        "USD",
                        "US",
                        "invoice",
                        occurred_at,
                        occurred_at,
                        1,
                    ),
                )
        conn.commit()

    store = VendorHistoryStore(rds, DATABASE_URL)
    history = store.get_history(company, vendor, ts, "DUP-001")

    assert history.prior_count == 4
    assert history.prior_sum == 475.0
    assert history.prior_mean == 118.75
    assert history.prior_max == 300.0
    assert history.count_1h == 1
    assert history.sum_1h == 50.0
    assert history.count_24h == 2
    assert history.sum_24h == 150.0
    assert history.count_7d == 3
    assert history.count_30d == 4
    assert history.distinct_employees == 4
    assert history.onboarding_age_days is not None
    assert history.onboarding_age_days >= 61.0


def test_duplicate_invoice_and_durable_replay(vendor_history):
    import psycopg

    company, vendor, invoice, rds = vendor_history
    ts = datetime(2026, 1, 31, 12, 0, tzinfo=UTC)

    store = VendorHistoryStore(rds, DATABASE_URL)
    txn_id = str(uuid.uuid4())
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO vendor_invoices "
                "(invoice_id, company_id, vendor_id, invoice_number, occurred_at, total_amount, status) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (invoice, company, vendor, "DUP-001", ts - timedelta(hours=1), 250.0, "submitted"),
            )
            cur.execute(
                "INSERT INTO vendor_invoice_items "
                "(invoice_item_id, company_id, invoice_id, quantity, unit_price, line_total) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                ("ITEM-CP2-1", company, invoice, 2, 125.0, 250.0),
            )
        conn.commit()

    history = store.get_history(company, vendor, ts, "DUP-001")
    assert history.duplicate_invoice_count == 1
    assert history.unit_price_count == 1
    assert history.unit_price_mean == 125.0

    created = store.mark_replayed(
        company,
        txn_id,
        {"invoice_number": "DUP-001", "occurred_at": ts.isoformat()},
    )
    assert created is True
    assert store.replayed(company, txn_id) is True
