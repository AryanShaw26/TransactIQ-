"""Full Vendor Invoice replay against a dedicated real PostgreSQL schema.

Run this file in two separate processes: ``--phase interrupt`` then
``--phase resume``. The first writes a durable prefix checkpoint and exits;
the second resumes the whole held-out test split, proving durable idempotency.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
import redis

from transactiq_core.vendor_history import VendorHistoryStore
from transactiq_core.vendor_invoice_features import build_vendor_invoice_features

ROOT = Path(os.environ.get("REPLAY_ROOT", str(Path(__file__).resolve().parents[1])))
SPLIT = ROOT / "custom-dataset" / "custom-dataset" / "data" / "splits" / "vendor_invoice"
RAW = ROOT / "custom-dataset" / "custom-dataset" / "data" / "raw"
OUT = ROOT / "docs" / "results"
SCHEMA = "experiment6_vendor_history_replay"
NAMESPACE = uuid.UUID("bd46f6d6-6de8-40c9-82b1-a42274ad5189")
PREFIX = "e6v12-"
TOLERANCE = 1e-6
INTERRUPT_AFTER = 100


def rows(path: Path):
    with path.open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def company(value: str) -> str:
    return PREFIX + value.lower()


def transaction_id(event_id: str) -> str:
    return str(uuid.uuid5(NAMESPACE, event_id))


def number(value: Any) -> float | None:
    if value is None or value == "" or str(value).lower() == "nan":
        return None
    return float(value)


def equal(expected: Any, actual: Any) -> bool:
    left = number(expected)
    if left is None:
        return actual is None
    return actual is not None and math.isclose(left, float(actual), rel_tol=TOLERANCE, abs_tol=TOLERANCE)


def store_for(rds: Any, database_url: str) -> VendorHistoryStore:
    class IsolatedStore(VendorHistoryStore):
        def _connect(self):
            return psycopg.connect(database_url, connect_timeout=5, options=f"-c search_path={SCHEMA}")
    return IsolatedStore(rds, database_url)


def prepare_schema(database_url: str) -> None:
    with psycopg.connect(database_url, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute(f'CREATE SCHEMA IF NOT EXISTS "{SCHEMA}"')
            cur.execute(f'SET search_path TO "{SCHEMA}"')
            cur.execute("CREATE TABLE IF NOT EXISTS companies(company_id text PRIMARY KEY,name text NOT NULL)")
            cur.execute("""CREATE TABLE IF NOT EXISTS transactions(
                txn_id uuid PRIMARY KEY,company_id text NOT NULL,employee_id text NOT NULL,
                vendor_id text NOT NULL,category text NOT NULL,amount numeric(14,2) NOT NULL,
                channel text NOT NULL,occurred_at timestamptz NOT NULL)""")
            cur.execute("CREATE INDEX IF NOT EXISTS e6_tx_vendor_time ON transactions(company_id,vendor_id,occurred_at)")
            cur.execute("""CREATE TABLE IF NOT EXISTS vendors(vendor_id text NOT NULL,company_id text NOT NULL,
                name text NOT NULL,onboarding_date timestamptz NOT NULL,PRIMARY KEY(company_id,vendor_id))""")
            # No vendor/invoice_number unique key: injected duplicate invoices
            # must remain visible to the historical duplicate counter.
            cur.execute("""CREATE TABLE IF NOT EXISTS vendor_invoices(invoice_id text NOT NULL,company_id text NOT NULL,
                vendor_id text NOT NULL,invoice_number text NOT NULL,occurred_at timestamptz NOT NULL,
                PRIMARY KEY(company_id,invoice_id))""")
            cur.execute("""CREATE TABLE IF NOT EXISTS vendor_invoice_items(invoice_item_id text NOT NULL,
                company_id text NOT NULL,invoice_id text NOT NULL,unit_price numeric(14,2) NOT NULL,
                PRIMARY KEY(company_id,invoice_id,invoice_item_id))""")
            cur.execute("""CREATE TABLE IF NOT EXISTS vendor_history_processed(company_id text NOT NULL,
                txn_id uuid NOT NULL,domain text NOT NULL,pre_event_snapshot jsonb NOT NULL DEFAULT '{}'::jsonb,
                PRIMARY KEY(company_id,txn_id))""")
        conn.commit()


def load_fixture():
    offline = list(rows(SPLIT / "test_features.csv"))
    target_ids = {row["event_id"] for row in offline}
    target_invoice_ids = {event_id.split(":", 1)[1] for event_id in target_ids}
    all_invoices = list(rows(RAW / "vendor_invoices.csv"))
    targets = {row["invoice_id"]: row for row in all_invoices if row["invoice_id"] in target_invoice_ids}
    if len(targets) != len(target_invoice_ids):
        raise RuntimeError("held-out invoice IDs are missing from raw invoices")
    pairs = {(row["company_id"], row["vendor_id"]) for row in targets.values()}
    invoices = {row["invoice_id"]: row for row in all_invoices if (row["company_id"], row["vendor_id"]) in pairs}
    events = [row for row in rows(RAW / "unified_events.csv") if (row["company_id"], row["vendor_id"]) in pairs]
    sources = {row["event_id"]: row for row in events if row["event_id"] in target_ids}
    if len(sources) != len(target_ids):
        raise RuntimeError("held-out events are missing from unified events")
    items: dict[str, list[dict[str, str]]] = {}
    wanted = set(invoices)
    for row in rows(RAW / "invoice_items.csv"):
        if row["invoice_id"] in wanted:
            items.setdefault(row["invoice_id"], []).append(row)
    return offline, sources, invoices, items, events, pairs


def seed(database_url: str, pairs, invoices, items, events) -> dict[str, Any]:
    vendors = {}
    for inv in invoices.values():
        vendors[(inv["company_id"], inv["vendor_id"])] = inv["vendor_onboarding_date"]
    channel = {"CARD_TRANSACTION": "card", "EXPENSE_CLAIM": "reimbursement", "VENDOR_INVOICE": "invoice", "PAYMENT": "payroll"}
    with psycopg.connect(database_url, connect_timeout=5, options=f"-c search_path={SCHEMA}") as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM transactions"); before_tx = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM vendor_invoices"); before_inv = cur.fetchone()[0]
            cur.executemany("INSERT INTO companies VALUES(%s,%s) ON CONFLICT DO NOTHING",
                [(company(co), f"Experiment 6 replay {company(co)}") for co, _ in pairs])
            cur.executemany("""INSERT INTO vendors VALUES(%s,%s,%s,%s) ON CONFLICT(company_id,vendor_id)
                DO UPDATE SET onboarding_date=excluded.onboarding_date""",
                [(v, company(co), f"Replay vendor {v}", timestamp(onboard)) for (co, v), onboard in vendors.items()])
            tx_rows = [(transaction_id(e["event_id"]), company(e["company_id"]), e.get("employee_id") or "", e["vendor_id"],
                e.get("category") or e["event_type"].lower(), float(e["amount"]), channel[e["event_type"]], timestamp(e["event_timestamp"])) for e in events]
            cur.executemany("""INSERT INTO transactions VALUES(%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(txn_id)
                DO UPDATE SET company_id=excluded.company_id,employee_id=excluded.employee_id,vendor_id=excluded.vendor_id,
                category=excluded.category,amount=excluded.amount,channel=excluded.channel,occurred_at=excluded.occurred_at""", tx_rows)
            inv_rows = [(i, company(v["company_id"]), v["vendor_id"], v["invoice_number"], timestamp(v["invoice_date"])) for i, v in invoices.items()]
            cur.executemany("""INSERT INTO vendor_invoices VALUES(%s,%s,%s,%s,%s) ON CONFLICT(company_id,invoice_id)
                DO UPDATE SET vendor_id=excluded.vendor_id,invoice_number=excluded.invoice_number,occurred_at=excluded.occurred_at""", inv_rows)
            item_rows = [(f"{i}-{n:04d}", company(invoices[i]["company_id"]), i, float(item["unit_price"]))
                for i, group in items.items() for n, item in enumerate(group, 1)]
            cur.executemany("""INSERT INTO vendor_invoice_items VALUES(%s,%s,%s,%s) ON CONFLICT(company_id,invoice_id,invoice_item_id)
                DO UPDATE SET unit_price=excluded.unit_price""", item_rows)
            cur.execute("SELECT count(*) FROM transactions"); after_tx = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM vendor_invoices"); after_inv = cur.fetchone()[0]
        conn.commit()
    stable_on_repeat = before_tx == after_tx and before_inv == after_inv
    return {"transaction_rows": after_tx, "invoice_rows": after_inv, "item_rows": len(item_rows),
        "rows_before_seed": {"transactions": before_tx, "invoices": before_inv},
        "row_counts_stable_on_repeat": stable_on_repeat}


def dummies(row):
    currency = (row.get("currency") or "").upper()
    category = (row.get("category") or "").lower()
    return {**{f"currency_{c}": int(currency == c) for c in ("CAD", "EUR", "GBP", "INR", "USD")},
        "currency_nan": int(not currency), "category_vendor_invoice": int(category == "vendor_invoice"), "category_nan": int(not category)}


def compare(off, source, line_items, store):
    co = company(source["company_id"])
    history = store.get_history(co, source["vendor_id"], timestamp(source["event_timestamp"]), source["invoice_number"])
    event = {"txn_id": transaction_id(source["event_id"]), "company_id": co, "vendor_id": source["vendor_id"],
        "amount": source["amount"], "currency": source.get("currency"), "category": source.get("category"),
        "occurred_at": source["event_timestamp"], "invoice_number": source["invoice_number"],
        "invoice_line_items": [{"quantity": x["quantity"], "unit_price": x["unit_price"], "line_total": x["line_total"]} for x in line_items]}
    actual = build_vendor_invoice_features(event, history, timezone_name="UTC")
    expected = {name: off.get(name) for name in actual if not name.startswith(("currency_", "category_"))}
    expected.update(dummies(off))
    mismatches = {name: {"offline": expected.get(name), "postgres_online": actual.get(name)} for name in actual if not equal(expected.get(name), actual[name])}
    return actual, {"event_id": source["event_id"], "company_id": source["company_id"], "vendor_id": source["vendor_id"],
        "timestamp": source["event_timestamp"], "feature_count": len(actual), "mismatches": mismatches, "history": asdict(history)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("interrupt", "resume", "diagnose"), required=True)
    phase = parser.parse_args().phase
    started = time.perf_counter()
    pg = os.environ.get("DATABASE_URL", "postgresql://transactiq:transactiq@postgres:5432/transactiq").replace("postgresql+psycopg://", "postgresql://")
    redis_url = os.environ.get("REDIS_URL", "redis://redis:6379")
    offline, sources, invoices, items, events, pairs = load_fixture()
    times = [timestamp(row["event_timestamp"]) for row in offline]
    if not offline or any(a > b for a, b in zip(times, times[1:])):
        raise RuntimeError("held-out invoice test split is empty or not chronological")
    prepare_schema(pg)
    seed_info = {} if phase == "diagnose" else seed(pg, pairs, invoices, items, events)
    if phase == "resume" and not seed_info["row_counts_stable_on_repeat"]:
        raise RuntimeError("repeated PostgreSQL seed changed durable row counts")
    rds = redis.Redis.from_url(redis_url, decode_responses=False, socket_connect_timeout=5, socket_timeout=10)
    rds.ping()
    store = store_for(rds, pg)
    OUT.mkdir(parents=True, exist_ok=True)
    checkpoint_path = OUT / "experiment6c_vendor_invoice_replay_checkpoint.json"

    if phase == "diagnose":
        previous = json.loads((OUT / "experiment6c_vendor_invoice_postgres_feature_comparisons.json").read_text(encoding="utf-8"))
        failed_ids = {item["event_id"] for item in previous if item["mismatches"]}
        offline_by_id = {item["event_id"]: item for item in offline}
        diagnosis = []
        for event_id in sorted(failed_ids):
            source = sources[event_id]
            _, result = compare(offline_by_id[event_id], source, items.get(source["source_record_id"], []), store)
            diagnosis.append(result)
        print(json.dumps({"events_checked": len(diagnosis), "feature_mismatches": sum(len(x["mismatches"]) for x in diagnosis),
            "mismatches": [{"event_id": x["event_id"], "features": x["mismatches"]} for x in diagnosis if x["mismatches"]]}, indent=2))
        return

    if phase == "interrupt":
        for off in offline[:INTERRUPT_AFTER]:
            source = sources[off["event_id"]]
            _, result = compare(off, source, items.get(source["source_record_id"], []), store)
            if result["mismatches"]:
                raise RuntimeError(f"prefix parity failed: {result}")
            store.mark_replayed(company(source["company_id"]), transaction_id(source["event_id"]), {"event_id": source["event_id"], "occurred_at": source["event_timestamp"]})
        checkpoint = {"phase": "controlled_interruption", "events_processed": INTERRUPT_AFTER,
            "event_ids": [row["event_id"] for row in offline[:INTERRUPT_AFTER]], "seed": seed_info,
            "stopped_at_utc": datetime.now(UTC).isoformat()}
        checkpoint_path.write_text(json.dumps(checkpoint, indent=2), encoding="utf-8")
        print(json.dumps(checkpoint, indent=2))
        return

    checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
    if checkpoint.get("events_processed") != INTERRUPT_AFTER:
        raise RuntimeError("resume requires the persisted interrupted-prefix checkpoint")
    durable_prefix = all(store.replayed(company(sources[event_id]["company_id"]), transaction_id(event_id)) for event_id in checkpoint["event_ids"])
    if not durable_prefix:
        raise RuntimeError("PostgreSQL replay markers did not survive process restart")

    comparisons = []
    duplicate_markers = 0
    replay_rows = []
    for off in offline:
        source = sources[off["event_id"]]
        _, result = compare(off, source, items.get(source["source_record_id"], []), store)
        comparisons.append(result)
        co, txn = company(source["company_id"]), transaction_id(source["event_id"])
        was_processed = store.replayed(co, txn)
        duplicate_markers += int(was_processed)
        created = store.mark_replayed(co, txn, {"event_id": source["event_id"], "occurred_at": source["event_timestamp"]})
        if was_processed and created:
            raise RuntimeError("duplicate delivery recreated a durable replay marker")
        replay_rows.append({"Event ID": source["event_id"], "Company ID": co, "Vendor ID": source["vendor_id"],
            "Timestamp": source["event_timestamp"], "Replay Status": "SUCCESS" if not result["mismatches"] else "FAIL",
            "Feature Mismatches": len(result["mismatches"])})

    peer_groups: dict[tuple[str, str, str], list[dict[str, str]]] = {}
    for off in offline:
        source = sources[off["event_id"]]
        peer_groups.setdefault((company(source["company_id"]), source["vendor_id"], source["event_timestamp"]), []).append(source)
    peers = [group for group in peer_groups.values() if len(group) > 1]
    peer_ok = True
    for group in peers:
        co, vendor, stamp = company(group[0]["company_id"]), group[0]["vendor_id"], timestamp(group[0]["event_timestamp"])
        with ThreadPoolExecutor(max_workers=min(8, len(group))) as pool:
            snapshots = list(pool.map(lambda row: asdict(store.get_history(co, vendor, stamp, row["invoice_number"])), group))
        peer_ok &= all(snapshot == snapshots[0] for snapshot in snapshots[1:])

    # Force a real equal-timestamp peer group in PostgreSQL; the frozen test
    # split happens to contain no such vendor/timestamp collisions.
    peer_source = sources[offline[0]["event_id"]]
    peer_company = company(peer_source["company_id"])
    peer_vendor = peer_source["vendor_id"]
    peer_stamp = timestamp(peer_source["event_timestamp"])
    peer_number = "E6-SAME-TIMESTAMP-PEER"
    baseline = store.get_history(peer_company, peer_vendor, peer_stamp, peer_number)
    peer_ids = [transaction_id("E6_PEER_A"), transaction_id("E6_PEER_B")]
    with psycopg.connect(pg, connect_timeout=5, options=f"-c search_path={SCHEMA}") as conn:
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO transactions VALUES(%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                [(peer_ids[0], peer_company, "PEER-A", peer_vendor, "vendor_invoice", 999999.0, "invoice", peer_stamp),
                 (peer_ids[1], peer_company, "PEER-B", peer_vendor, "vendor_invoice", 888888.0, "invoice", peer_stamp)])
            cur.executemany("INSERT INTO vendor_invoices VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                [("E6-PEER-A", peer_company, peer_vendor, peer_number, peer_stamp),
                 ("E6-PEER-B", peer_company, peer_vendor, peer_number, peer_stamp)])
        conn.commit()
    with ThreadPoolExecutor(max_workers=2) as pool:
        synthetic_peer_snapshots = list(pool.map(lambda _: asdict(store.get_history(peer_company, peer_vendor, peer_stamp, peer_number)), range(2)))
    synthetic_peer_ok = all(snapshot == asdict(baseline) for snapshot in synthetic_peer_snapshots)
    with psycopg.connect(pg, connect_timeout=5, options=f"-c search_path={SCHEMA}") as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM transactions WHERE txn_id = ANY(%s)", ([uuid.UUID(value) for value in peer_ids],))
            cur.execute("DELETE FROM vendor_invoices WHERE company_id=%s AND invoice_id IN ('E6-PEER-A','E6-PEER-B')", (peer_company,))
        conn.commit()
    peer_ok = peer_ok and synthetic_peer_ok

    probe = sources[offline[-1]["event_id"]]
    co, vendor, stamp = company(probe["company_id"]), probe["vendor_id"], timestamp(probe["event_timestamp"])
    before = store.get_history(co, vendor, stamp, probe["invoice_number"])
    keys = (f"invoice_vendor:{co}:{vendor}:30d", f"invoice_vendor_stats:{co}:{vendor}",
        f"invoice_vendor_unit_price:{co}:{vendor}", f"invoice_recovered_at:{co}:{vendor}")
    rds.delete(*keys)
    recovered = store.recover(co, vendor, stamp, probe["invoice_number"])
    redis_recovery = asdict(before) == asdict(recovered) and bool(rds.get(keys[-1]))
    class BrokenRedis:
        def pipeline(self, *args, **kwargs): raise ConnectionError("intentional outage test")
        def get(self, *args, **kwargs): raise ConnectionError("intentional outage test")
    outage_history = store_for(BrokenRedis(), pg).get_history(co, vendor, stamp, probe["invoice_number"])
    redis_outage = asdict(before) == asdict(outage_history)
    mismatch_count = sum(len(row["mismatches"]) for row in comparisons)
    with (OUT / "experiment6c_vendor_invoice_chronological_replay.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["Event ID", "Company ID", "Vendor ID", "Timestamp", "Replay Status", "Feature Mismatches"])
        writer.writeheader(); writer.writerows(replay_rows)
    (OUT / "experiment6c_vendor_invoice_postgres_feature_comparisons.json").write_text(json.dumps(comparisons, indent=2), encoding="utf-8")
    summary = {"events_evaluated": len(offline), "feature_comparisons": sum(row["feature_count"] for row in comparisons),
        "feature_mismatches": mismatch_count, "failed_events": sum(bool(row["mismatches"]) for row in comparisons),
        "chronological_input": True, "database_seed": seed_info,
        "interrupted_process_resume": {"prefix_events": INTERRUPT_AFTER, "durable_prefix_markers_recovered": durable_prefix,
            "duplicate_markers_seen_on_resume": duplicate_markers},
        "same_timestamp_postgres_peer_test": {"frozen_split_peer_groups": len(peers), "synthetic_same_timestamp_peers": 2,
            "strict_cutoff_snapshot_unchanged": synthetic_peer_ok, "concurrent_snapshot_equality": peer_ok},
        "redis_recovery_from_postgres": redis_recovery, "postgres_history_available_during_redis_outage": redis_outage,
        "tenant_isolation": "dedicated e6v12-* IDs in isolated schema", "schema": SCHEMA,
        "tolerance": TOLERANCE, "execution_seconds": round(time.perf_counter() - started, 3),
        "status": "PASS" if mismatch_count == 0 and peer_ok and redis_recovery and redis_outage else "FAIL"}
    (OUT / "experiment6c_vendor_invoice_chronological_replay_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    if summary["status"] != "PASS": raise SystemExit(1)


if __name__ == "__main__":
    main()
