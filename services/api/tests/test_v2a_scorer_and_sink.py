import importlib.util
import random
import sys
from pathlib import Path

import fakeredis
import orjson
from prometheus_client import generate_latest

from tests.root_helper import find_repo_root

ROOT = find_repo_root(__file__)
sys.path.insert(0, str(ROOT / "packages"))

from transactiq_core import load_rules_from_yaml


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


scorer_worker = _load_module("scorer_worker", ROOT / "services" / "scorer" / "app" / "worker.py")
pg_sink_mod = _load_module("pg_sink_mod", ROOT / "services" / "sinks" / "app" / "pg_sink.py")
sim_gen = _load_module("sim_gen", ROOT / "services" / "simulator" / "app" / "generators.py")


class FakeMsg:
    def __init__(self, val: bytes) -> None:
        self._val = val

    def value(self) -> bytes:
        return self._val

    def error(self):
        return None


class FakeProducer:
    def __init__(self) -> None:
        self.messages: list[tuple[str, bytes, bytes]] = []
        self.flushed = 0

    def produce(self, topic: str, key: bytes, value: bytes) -> None:
        self.messages.append((topic, key, value))

    def flush(self, timeout: float = 10.0) -> int:
        self.flushed += 1
        return 0


def test_scorer_dlq_flush_and_four_attacks() -> None:
    rds = fakeredis.FakeRedis()
    rules = load_rules_from_yaml(ROOT / "services" / "scorer" / "rules.yaml")
    prod = FakeProducer()

    rng = random.Random(42)
    msgs = [FakeMsg(b"{not-valid-json")]
    msgs.append(FakeMsg(orjson.dumps({"txn_id": "bad"})))

    attack_expected = {
        "split": "R2_split_purchase",
        "duplicate": "R1_duplicate_invoice",
        "travel": "R5_impossible_travel",
        "burst": "R3_velocity_burst",
    }
    for atk in attack_expected:
        _, events = sim_gen.build_attack_events(atk, rng, approval_limit=10000.0)
        for ev in events:
            ev["company_id"] = "acme-demo"
            msgs.append(FakeMsg(orjson.dumps(ev)))

    scored_cnt, dlq_cnt = scorer_worker.process_message_batch(msgs, rds=rds, rules=rules, producer=prod)
    assert dlq_cnt == 2
    assert scored_cnt > 0
    assert prod.flushed == 1

    dlq_msgs = [m for m in prod.messages if m[0] == "txn.dlq"]
    scored_msgs = [orjson.loads(m[2]) for m in prod.messages if m[0] == "txn.scored"]
    assert len(dlq_msgs) == 2

    all_codes = {r["code"] for ev in scored_msgs for r in ev["reasons"]}
    for expected_code in attack_expected.values():
        assert expected_code in all_codes

    for ev in scored_msgs:
        assert ev["ml_score"] is None
        assert ev["model_version"] == "rules-only"
        assert ev["score_revision"] == 1

    metrics_txt = generate_latest().decode("utf-8")
    assert "txn_scored_total" in metrics_txt
    assert "dlq_total" in metrics_txt
    assert 'company_id="' not in metrics_txt


class FakeCursor:
    def __init__(self) -> None:
        self.calls: list[tuple[str, list]] = []

    def executemany(self, sql: str, rows: list) -> None:
        self.calls.append((sql, rows))

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeConn:
    def __init__(self) -> None:
        self.cur = FakeCursor()
        self.committed = 0

    def cursor(self) -> FakeCursor:
        return self.cur

    def commit(self) -> None:
        self.committed += 1


def test_pg_sink_upsert_and_alert_creation() -> None:
    conn = FakeConn()
    events = [
        {
            "txn_id": "11111111-1111-1111-1111-111111111111",
            "company_id": "acme-demo",
            "employee_id": "E-0001",
            "vendor_id": "V-0001",
            "category": "office",
            "amount": "9500.00",
            "occurred_at": "2026-12-16T06:00:00Z",
            "scored_at": 1765864801.0,
            "decision": "APPROVE",
            "risk_score": 0.10,
            "score_revision": 1,
        },
        {
            "txn_id": "22222222-2222-2222-2222-222222222222",
            "company_id": "acme-demo",
            "employee_id": "E-0001",
            "vendor_id": "V-0001",
            "category": "vendor_invoice",
            "amount": "55000.00",
            "occurred_at": "2026-12-16T06:00:00Z",
            "scored_at": 1765864801.0,
            "decision": "BLOCK",
            "risk_score": 0.85,
            "score_revision": 1,
        },
    ]

    t_cnt, a_cnt = pg_sink_mod.write_batch(conn, events)
    assert t_cnt == 2
    assert a_cnt == 1
    assert conn.committed == 1
    assert "EXCLUDED.score_revision > transactions.score_revision" in conn.cur.calls[0][0]
    assert "ON CONFLICT (txn_id) DO NOTHING" in conn.cur.calls[1][0]
    assert conn.cur.calls[1][1][0]["severity"] == "HIGH"


def test_pg_sink_persists_vendor_invoice_idempotently() -> None:
    conn = FakeConn()
    event = {
        "txn_id": "33333333-3333-3333-3333-333333333333",
        "company_id": "acme-demo",
        "employee_id": "E-0001",
        "vendor_id": "V-INV-001",
        "category": "vendor_invoice",
        "amount": "200.00",
        "currency": "USD",
        "country": "US",
        "channel": "invoice",
        "domain": "vendor_invoice",
        "invoice_id": "INV-001",
        "invoice_number": "SYN-INV-00000001",
        "vendor_onboarding_date": "2025-12-01T00:00:00Z",
        "invoice_total": "200.00",
        "invoice_line_items": [
            {
                "quantity": "1",
                "unit_price": "100.00",
                "line_total": "100.00",
            },
            {
                "quantity": "2",
                "unit_price": "50.00",
                "line_total": "100.00",
            },
        ],
        "occurred_at": "2026-12-16T06:00:00Z",
        "scored_at": 1765864801.0,
        "decision": "APPROVE",
        "risk_score": 0.10,
        "score_revision": 1,
    }

    t_cnt, a_cnt = pg_sink_mod.write_batch(conn, [event])
    assert t_cnt == 1
    assert a_cnt == 0
    sql_text = "\n".join(sql for sql, _ in conn.cur.calls)
    assert "INSERT INTO vendors" in sql_text
    assert "INSERT INTO vendor_invoices" in sql_text
    assert "INSERT INTO vendor_invoice_items" in sql_text
    assert "ON CONFLICT (invoice_id, company_id) DO NOTHING" in sql_text

    item_calls = [rows for sql, rows in conn.cur.calls if "INSERT INTO vendor_invoice_items" in sql]
    assert len(item_calls) == 1
    assert len(item_calls[0]) == 2
