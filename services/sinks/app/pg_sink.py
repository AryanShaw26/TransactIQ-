import json
import os
import signal
import time
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import orjson
import structlog
from prometheus_client import Counter, start_http_server

log = structlog.get_logger()

PG_SINK_TXNS_TOTAL = Counter("pg_sink_txns_total", "Total scored transactions processed by pg-sink")
PG_SINK_ALERTS_TOTAL = Counter("pg_sink_alerts_total", "Total alerts inserted by pg-sink")

MAX_BATCH = 1000
MAX_WAIT_S = 0.5

UPSERT_TXN_SQL = """
INSERT INTO transactions (
    txn_id, company_id, employee_id, vendor_id, category, amount, currency, country,
    channel, invoice_no, occurred_at, approver_id, vendor_gstin, vendor_account_hash,
    receipt_id, ingested_at, risk_score, rule_score, ml_score, decision, reasons,
    model_version, scored_at, latency_ms, score_revision, shadow_score
) VALUES (
    %(txn_id)s, %(company_id)s, %(employee_id)s, %(vendor_id)s, %(category)s, %(amount)s, %(currency)s, %(country)s,
    %(channel)s, %(invoice_no)s, %(occurred_at)s, %(approver_id)s, %(vendor_gstin)s, %(vendor_account_hash)s,
    %(receipt_id)s, %(ingested_at)s, %(risk_score)s, %(rule_score)s, %(ml_score)s, %(decision)s, %(reasons)s::jsonb,
    %(model_version)s, %(scored_at)s, %(latency_ms)s, %(score_revision)s, %(shadow_score)s
)
ON CONFLICT (txn_id) DO UPDATE SET
    risk_score = EXCLUDED.risk_score,
    rule_score = EXCLUDED.rule_score,
    ml_score = EXCLUDED.ml_score,
    decision = EXCLUDED.decision,
    reasons = EXCLUDED.reasons,
    model_version = EXCLUDED.model_version,
    scored_at = EXCLUDED.scored_at,
    latency_ms = EXCLUDED.latency_ms,
    score_revision = EXCLUDED.score_revision,
    shadow_score = EXCLUDED.shadow_score
WHERE EXCLUDED.score_revision > transactions.score_revision
"""

INSERT_ALERT_SQL = """
INSERT INTO alerts (company_id, txn_id, severity, status, created_at)
VALUES (%(company_id)s, %(txn_id)s, %(severity)s, 'OPEN', %(created_at)s)
ON CONFLICT (txn_id) DO NOTHING
"""

UPSERT_VENDOR_SQL = """
INSERT INTO vendors (
    vendor_id, company_id, name, country, category, onboarding_date
) VALUES (
    %(vendor_id)s, %(company_id)s, %(name)s, %(country)s, %(category)s, %(onboarding_date)s
)
ON CONFLICT (vendor_id, company_id) DO UPDATE SET
    name = EXCLUDED.name,
    country = EXCLUDED.country,
    category = EXCLUDED.category,
    onboarding_date = LEAST(vendors.onboarding_date, EXCLUDED.onboarding_date)
"""

UPSERT_VENDOR_INVOICE_SQL = """
INSERT INTO vendor_invoices (
    invoice_id, company_id, vendor_id, invoice_number, occurred_at, due_at,
    total_amount, status, source_txn_id
) VALUES (
    %(invoice_id)s, %(company_id)s, %(vendor_id)s, %(invoice_number)s, %(occurred_at)s, %(due_at)s,
    %(total_amount)s, %(status)s, %(source_txn_id)s
)
ON CONFLICT (invoice_id, company_id) DO NOTHING
"""

UPSERT_VENDOR_INVOICE_ITEM_SQL = """
INSERT INTO vendor_invoice_items (
    invoice_item_id, company_id, invoice_id, quantity, unit_price, line_total
) VALUES (
    %(invoice_item_id)s, %(company_id)s, %(invoice_id)s, %(quantity)s, %(unit_price)s, %(line_total)s
)
ON CONFLICT (invoice_item_id, company_id) DO NOTHING
"""

INSERT_HISTORY_PROCESSED_SQL = """
INSERT INTO vendor_history_processed (
    company_id, txn_id, domain, pre_event_snapshot
) VALUES (
    %(company_id)s, %(txn_id)s, 'vendor_invoice', %(pre_event_snapshot)s::jsonb
)
ON CONFLICT (company_id, txn_id) DO NOTHING
"""


def _epoch_or_iso(val: Any) -> datetime | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.astimezone(UTC) if val.tzinfo else val.replace(tzinfo=UTC)
    if isinstance(val, (int, float)):
        return datetime.fromtimestamp(float(val), tz=UTC)
    dt = datetime.fromisoformat(str(val).replace("Z", "+00:00"))
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


def normalize_scored_event(ev: dict[str, Any]) -> dict[str, Any]:
    return {
        "txn_id": str(ev["txn_id"]),
        "company_id": str(ev["company_id"]),
        "employee_id": str(ev["employee_id"]),
        "vendor_id": str(ev["vendor_id"]),
        "category": str(ev["category"]),
        "amount": Decimal(str(ev["amount"])),
        "currency": str(ev.get("currency") or "INR"),
        "country": str(ev.get("country") or "IN"),
        "channel": str(ev.get("channel") or "card"),
        "invoice_no": ev.get("invoice_no"),
        "occurred_at": _epoch_or_iso(ev["occurred_at"]),
        "approver_id": ev.get("approver_id"),
        "vendor_gstin": ev.get("vendor_gstin"),
        "vendor_account_hash": ev.get("vendor_account_hash"),
        "receipt_id": ev.get("receipt_id"),
        "ingested_at": _epoch_or_iso(ev.get("ingested_at")),
        "risk_score": ev.get("risk_score"),
        "rule_score": ev.get("rule_score"),
        "ml_score": ev.get("ml_score"),
        "decision": ev.get("decision"),
        "reasons": json.dumps(ev.get("reasons") or []),
        "model_version": ev.get("model_version"),
        "scored_at": _epoch_or_iso(ev.get("scored_at")),
        "latency_ms": ev.get("latency_ms"),
        "score_revision": int(ev.get("score_revision") or 1),
        "shadow_score": ev.get("shadow_score"),
    }


def write_batch(conn: Any, events: list[dict[str, Any]]) -> tuple[int, int]:
    """Persist a batch of scored events and alerts inside one DB transaction."""
    txn_rows = [normalize_scored_event(ev) for ev in events]
    alert_rows = []
    vendor_rows = []
    invoice_rows = []
    item_rows = []
    processed_rows = []
    for row in txn_rows:
        decision = row["decision"]
        if decision in ("REVIEW", "BLOCK"):
            alert_rows.append(
                {
                    "company_id": row["company_id"],
                    "txn_id": row["txn_id"],
                    "severity": "HIGH" if decision == "BLOCK" else "MEDIUM",
                    "created_at": row["scored_at"] or datetime.now(UTC),
                }
            )

    for ev in events:
        domain = str(ev.get("domain") or "").lower()
        if domain != "vendor_invoice" and str(ev.get("channel") or "").lower() != "invoice":
            continue
        invoice_id = ev.get("invoice_id")
        invoice_number = ev.get("invoice_number")
        invoice_total = ev.get("invoice_total")
        onboarding = ev.get("vendor_onboarding_date")
        line_items = ev.get("invoice_line_items") or []
        if not invoice_id or not invoice_number or invoice_total is None or not onboarding:
            continue

        company_id = str(ev["company_id"])
        vendor_id = str(ev["vendor_id"])
        vendor_rows.append(
            {
                "vendor_id": vendor_id,
                "company_id": company_id,
                "name": f"Vendor {vendor_id}",
                "country": ev.get("country"),
                "category": ev.get("category"),
                "onboarding_date": _epoch_or_iso(onboarding),
            }
        )
        invoice_rows.append(
            {
                "invoice_id": invoice_id,
                "company_id": company_id,
                "vendor_id": vendor_id,
                "invoice_number": invoice_number,
                "occurred_at": _epoch_or_iso(ev["occurred_at"]),
                "due_at": _epoch_or_iso(ev.get("due_at")),
                "total_amount": Decimal(str(invoice_total)),
                "status": "submitted",
                "source_txn_id": ev["txn_id"],
            }
        )
        for index, item in enumerate(line_items, start=1):
            item_rows.append(
                {
                    "invoice_item_id": f"{invoice_id}-{index:04d}",
                    "company_id": company_id,
                    "invoice_id": invoice_id,
                    "quantity": Decimal(str(item["quantity"])),
                    "unit_price": Decimal(str(item["unit_price"])),
                    "line_total": Decimal(str(item["line_total"])),
                }
            )
        processed_rows.append(
            {
                "company_id": company_id,
                "txn_id": ev["txn_id"],
                "pre_event_snapshot": json.dumps(
                    {
                        "invoice_id": invoice_id,
                        "invoice_number": invoice_number,
                        "occurred_at": ev["occurred_at"],
                    },
                    sort_keys=True,
                ),
            }
        )

    with conn.cursor() as cur:
        cur.executemany(UPSERT_TXN_SQL, txn_rows)
        if vendor_rows:
            cur.executemany(UPSERT_VENDOR_SQL, vendor_rows)
        if invoice_rows:
            cur.executemany(UPSERT_VENDOR_INVOICE_SQL, invoice_rows)
        if item_rows:
            cur.executemany(UPSERT_VENDOR_INVOICE_ITEM_SQL, item_rows)
        if processed_rows:
            cur.executemany(INSERT_HISTORY_PROCESSED_SQL, processed_rows)
        if alert_rows:
            cur.executemany(INSERT_ALERT_SQL, alert_rows)
    conn.commit()

    if invoice_rows:
        try:
            import redis

            from transactiq_core.vendor_history import VendorHistoryStore

            redis_url = os.environ.get("REDIS_URL", "redis://redis:6379")
            database_url = os.environ.get("DATABASE_URL")
            rds = redis.Redis.from_url(redis_url, decode_responses=False)
            store = VendorHistoryStore(rds, database_url)
            seen_vendors = {
                (row["company_id"], row["vendor_id"], row["invoice_number"], row["occurred_at"])
                for row in invoice_rows
            }
            for company_id, vendor_id, invoice_number, occurred_at in seen_vendors:
                occurred_dt = _epoch_or_iso(occurred_at)
                if occurred_dt is not None:
                    store.get_history(
                        company_id,
                        vendor_id,
                        occurred_dt,
                        invoice_number,
                    )
        except Exception as exc:
            log.warning(
                "pg_sink.invoice_history_cache_failed",
                error_type=type(exc).__name__,
            )

    PG_SINK_TXNS_TOTAL.inc(len(txn_rows))
    if alert_rows:
        PG_SINK_ALERTS_TOTAL.inc(len(alert_rows))
    return len(txn_rows), len(alert_rows)


def run_sink() -> None:
    import psycopg
    from confluent_kafka import Consumer

    structlog.configure(
        processors=[
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True, key="timestamp"),
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.PrintLoggerFactory(),
    )

    brokers = os.environ.get("KAFKA", "redpanda:9092")
    database_url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    metrics_port = int(os.environ.get("METRICS_PORT", "9103"))

    try:
        start_http_server(metrics_port)
    except Exception:
        log.warning("pg_sink.metrics_server_failed", port=metrics_port)

    kafka_security = os.environ.get("KAFKA_SECURITY_PROTOCOL", "PLAINTEXT").upper()
    kafka_config: dict[str, Any] = {
        "bootstrap.servers": brokers,
        "security.protocol": kafka_security,
    }
    if kafka_security != "PLAINTEXT":
        kafka_config.update(
            {
                "sasl.mechanism": os.environ.get("KAFKA_SASL_MECHANISM", "PLAIN"),
                "sasl.username": os.environ.get("KAFKA_SASL_USERNAME"),
                "sasl.password": os.environ.get("KAFKA_SASL_PASSWORD"),
            }
        )
        ca_location = os.environ.get("KAFKA_SSL_CA_LOCATION")
        if ca_location:
            kafka_config["ssl.ca.location"] = ca_location
    consumer = Consumer(
        {
            **kafka_config,
            "group.id": "pg",
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
        }
    )
    consumer.subscribe(["txn.scored"])

    stopping = False

    def _handle_sig(_sig, _frame) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, _handle_sig)
    signal.signal(signal.SIGINT, _handle_sig)

    log.info("pg_sink.started", broker=brokers)
    with psycopg.connect(database_url) as conn:
        batch: list[dict[str, Any]] = []
        last_flush = time.monotonic()
        try:
            while not stopping:
                msgs = consumer.consume(num_messages=MAX_BATCH, timeout=0.25)
                for m in msgs:
                    if m.error() is not None:
                        continue
                    raw = m.value()
                    if not raw:
                        continue
                    try:
                        batch.append(orjson.loads(raw))
                    except Exception:
                        log.warning("pg_sink.invalid_json")

                now = time.monotonic()
                if batch and (len(batch) >= MAX_BATCH or now - last_flush >= MAX_WAIT_S):
                    t_cnt, a_cnt = write_batch(conn, batch)
                    consumer.commit(asynchronous=False)
                    log.info("pg_sink.flushed", txns=t_cnt, alerts=a_cnt)
                    batch.clear()
                    last_flush = now
        finally:
            if batch:
                write_batch(conn, batch)
                consumer.commit(asynchronous=False)
            consumer.close()
            log.info("pg_sink.stopped")


if __name__ == "__main__":
    run_sink()
