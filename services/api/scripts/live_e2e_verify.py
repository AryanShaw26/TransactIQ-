import hashlib
import json
import os
import secrets
import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import orjson
import psycopg
import redis
from argon2 import PasswordHasher
from confluent_kafka import Consumer, Producer

TAG = secrets.token_hex(4)
CO_A = f"e2e-live-a-{TAG}"
CO_B = f"e2e-live-b-{TAG}"
INGEST_URL = "http://ingest:8000"
API_URL = "http://gateway:80"
KAFKA = os.environ.get("KAFKA", "redpanda:9092")
PG_URL = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
REDIS_URL = os.environ["REDIS_URL"]

KEY_A = f"tiq_e2e_a_{secrets.token_hex(16)}"
KEY_B = f"tiq_e2e_b_{secrets.token_hex(16)}"
HASH_A = hashlib.sha256(KEY_A.encode()).hexdigest()
HASH_B = hashlib.sha256(KEY_B.encode()).hexdigest()
EMAIL_A = f"e2e-a-{TAG}@example.com"
PW_A = f"E2e-Pass-{secrets.token_hex(8)}!"

RESULTS: list[tuple[str, str, str]] = []


def record(name: str, status: str, detail: str) -> None:
    RESULTS.append((name, status, detail))
    print(f"[{status}] {name}: {detail}", flush=True)


def wait_for_txns(conn, txn_ids: list[str], timeout_s: float = 20.0) -> dict[str, dict]:
    deadline = time.time() + timeout_s
    while True:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT txn_id::text, company_id, employee_id, vendor_id, amount,
                       risk_score, rule_score, ml_score, decision, reasons,
                       model_version, score_revision, latency_ms
                FROM transactions
                WHERE txn_id = ANY(%s::uuid[])
                """,
                (txn_ids,),
            )
            rows = cur.fetchall()
        found = {}
        for r in rows:
            reasons = r[9] if isinstance(r[9], list) else (json.loads(r[9]) if r[9] else [])
            found[r[0]] = {
                "txn_id": r[0],
                "company_id": r[1],
                "employee_id": r[2],
                "vendor_id": r[3],
                "amount": str(r[4]),
                "risk_score": r[5],
                "rule_score": r[6],
                "ml_score": r[7],
                "decision": r[8],
                "reasons": reasons,
                "model_version": r[10],
                "score_revision": r[11],
                "latency_ms": r[12],
            }
        if len(found) == len(txn_ids) or time.time() > deadline:
            return found
        time.sleep(0.5)


def main() -> None:
    rds = redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_connect_timeout=3)
    ph = PasswordHasher()
    pw_hash = ph.hash(PW_A)
    created_redis_keys: list[str] = [f"apikey:{HASH_A}", f"apikey:{HASH_B}"]

    with psycopg.connect(PG_URL) as conn:
        # Baseline counts
        baseline = {
            t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            for t in ("companies", "users", "api_keys", "transactions", "alerts")
        }
        print("BASELINE:", baseline, flush=True)

        try:
            # 1. Setup isolated test tenants
            with conn.cursor() as cur:
                for cid, cname, khash in ((CO_A, "E2E Live A", HASH_A), (CO_B, "E2E Live B", HASH_B)):
                    cur.execute("INSERT INTO companies (company_id, name) VALUES (%s, %s)", (cid, cname))
                    cur.execute(
                        "INSERT INTO company_settings (company_id, approval_limit, review_threshold, block_threshold, timezone) "
                        "VALUES (%s, 10000.00, 0.45, 0.80, 'Asia/Kolkata')",
                        (cid,),
                    )
                    cur.execute(
                        "INSERT INTO company_licenses (company_id, plan_name, status) VALUES (%s, 'v2_test', 'active')",
                        (cid,),
                    )
                    cur.execute(
                        "INSERT INTO api_keys (company_id, key_hash, name) VALUES (%s, %s, 'e2e-temp')",
                        (cid, khash),
                    )
                cur.execute(
                    "INSERT INTO users (company_id, email, password_hash, name, role, email_verified, is_active) "
                    "VALUES (%s, %s, %s, 'E2E Tester', 'org_admin', true, true)",
                    (CO_A, EMAIL_A, pw_hash),
                )
            conn.commit()
            rds.set(f"apikey:{HASH_A}", CO_A)
            rds.set(f"apikey:{HASH_B}", CO_B)

            # Check Redpanda direct smoke + DLQ test setup
            dlq_consumer = Consumer(
                {
                    "bootstrap.servers": KAFKA,
                    "group.id": f"e2e-dlq-{TAG}",
                    "auto.offset.reset": "latest",
                    "enable.auto.commit": False,
                }
            )
            dlq_consumer.subscribe(["txn.dlq"])
            dlq_consumer.poll(1.0)  # assign partitions

            # Publish malformed event directly to txn.raw
            marker = f"MALFORMED-E2E-{TAG}"
            raw_prod = Producer({"bootstrap.servers": KAFKA})
            raw_prod.produce("txn.raw", key=b"bad", value=f"{{invalid-json-{marker}".encode())
            raw_prod.flush(5.0)

            base_dt = datetime(2026, 12, 16, 6, 0, 0, tzinfo=UTC)  # 11:30 IST Wednesday
            client = httpx.Client(timeout=10.0)

            def ingest(api_key: str, ev: dict) -> httpx.Response:
                return client.post(f"{INGEST_URL}/v1/transactions", json=ev, headers={"X-API-Key": api_key})

            # E2E 1: Normal transaction
            t_norm = str(uuid4())
            r = ingest(
                KEY_A,
                {
                    "txn_id": t_norm,
                    "employee_id": "E-NORM",
                    "vendor_id": "V-NORM",
                    "category": "office",
                    "amount": "1234.50",
                    "currency": "INR",
                    "country": "IN",
                    "channel": "card",
                    "occurred_at": base_dt.isoformat(),
                },
            )
            assert r.status_code == 202, f"ingest normal returned {r.status_code}: {r.text}"

            # E2E 2: R1 duplicate invoice (canonical trim + case)
            inv_code = f"INV-E2E-{TAG.upper()}"
            t_r1_first = str(uuid4())
            t_r1_dup = str(uuid4())
            assert ingest(
                KEY_A,
                {
                    "txn_id": t_r1_first,
                    "employee_id": "E-R1",
                    "vendor_id": "V-R1",
                    "category": "office",
                    "amount": "2500.00",
                    "country": "IN",
                    "channel": "card",
                    "invoice_no": f"  {inv_code.lower()}  ",
                    "occurred_at": base_dt.isoformat(),
                },
            ).status_code == 202
            time.sleep(0.4)
            assert ingest(
                KEY_A,
                {
                    "txn_id": t_r1_dup,
                    "employee_id": "E-R1",
                    "vendor_id": "V-R1",
                    "category": "office",
                    "amount": "2500.00",
                    "country": "IN",
                    "channel": "card",
                    "invoice_no": inv_code,
                    "occurred_at": (base_dt + timedelta(minutes=5)).isoformat(),
                },
            ).status_code == 202

            # E2E 3: R3 velocity burst (6 rapid txns; 6th sees cnt_10m == 5 >= 5)
            r3_ids = []
            for i in range(6):
                tid = str(uuid4())
                r3_ids.append(tid)
                assert ingest(
                    KEY_A,
                    {
                        "txn_id": tid,
                        "employee_id": "E-VEL",
                        "vendor_id": f"V-VEL-{i}",
                        "category": "meals",
                        "amount": f"{400 + i * 10}.00",
                        "country": "IN",
                        "channel": "card",
                        "occurred_at": (base_dt + timedelta(seconds=i * 20)).isoformat(),
                    },
                ).status_code == 202
                time.sleep(0.25)

            # E2E 4: R5 impossible travel
            t_trv_1 = str(uuid4())
            t_trv_2 = str(uuid4())
            assert ingest(
                KEY_A,
                {
                    "txn_id": t_trv_1,
                    "employee_id": "E-TRV",
                    "vendor_id": "V-TRV-1",
                    "category": "travel",
                    "amount": "3200.00",
                    "country": "IN",
                    "channel": "card",
                    "occurred_at": base_dt.isoformat(),
                },
            ).status_code == 202
            time.sleep(0.4)
            assert ingest(
                KEY_A,
                {
                    "txn_id": t_trv_2,
                    "employee_id": "E-TRV",
                    "vendor_id": "V-TRV-2",
                    "category": "travel",
                    "amount": "3800.00",
                    "country": "SG",
                    "channel": "card",
                    "occurred_at": (base_dt + timedelta(minutes=45)).isoformat(),
                },
            ).status_code == 202
            time.sleep(0.4)

            # E2E 5: Duplicate event replay (exact same txn_id as t_norm)
            assert ingest(
                KEY_A,
                {
                    "txn_id": t_norm,
                    "employee_id": "E-NORM",
                    "vendor_id": "V-NORM",
                    "category": "office",
                    "amount": "1234.50",
                    "country": "IN",
                    "channel": "card",
                    "occurred_at": base_dt.isoformat(),
                },
            ).status_code == 202

            # E2E 6: Out-of-order older event for E-TRV (must NOT trigger R5)
            t_ooo = str(uuid4())
            assert ingest(
                KEY_A,
                {
                    "txn_id": t_ooo,
                    "employee_id": "E-TRV",
                    "vendor_id": "V-TRV-3",
                    "category": "travel",
                    "amount": "2100.00",
                    "country": "US",
                    "channel": "card",
                    "occurred_at": (base_dt + timedelta(minutes=20)).isoformat(),
                },
            ).status_code == 202

            # E2E 7: Multi-tenant isolation (tenant B uses identical vendor + invoice_no)
            t_b_inv = str(uuid4())
            assert ingest(
                KEY_B,
                {
                    "txn_id": t_b_inv,
                    "employee_id": "E-R1",
                    "vendor_id": "V-R1",
                    "category": "office",
                    "amount": "2500.00",
                    "country": "IN",
                    "channel": "card",
                    "invoice_no": inv_code,
                    "occurred_at": (base_dt + timedelta(minutes=10)).isoformat(),
                },
            ).status_code == 202

            # E2E 8: Invalid payload -> 422
            r_inv = ingest(KEY_A, {"txn_id": str(uuid4()), "amount": "-10.00"})
            record(
                "E2E Invalid Payload (422)",
                "PASS" if r_inv.status_code == 422 else "FAIL",
                f"status={r_inv.status_code}",
            )

            all_ids = [t_norm, t_r1_first, t_r1_dup, *r3_ids, t_trv_1, t_trv_2, t_ooo, t_b_inv]
            rows = wait_for_txns(conn, all_ids, timeout_s=25.0)
            print(f"PERSISTED {len(rows)}/{len(all_ids)} test transactions", flush=True)

            # Verify E2E 1
            n = rows.get(t_norm)
            if n and n["decision"] == "APPROVE" and n["ml_score"] is None and n["model_version"] == "rules-only" and n["score_revision"] == 1:
                record("E2E Normal Transaction", "PASS", f"decision={n['decision']} risk={n['risk_score']} latency_ms={n['latency_ms']}")
            else:
                record("E2E Normal Transaction", "FAIL", f"row={n}")

            # Verify E2E 2 (R1)
            r1 = rows.get(t_r1_dup)
            r1_codes = [x["code"] for x in (r1["reasons"] if r1 else [])]
            r1_details = " ".join(x.get("detail", "") for x in (r1["reasons"] if r1 else []))
            r1_alert = conn.execute("SELECT severity, status FROM alerts WHERE txn_id = %s::uuid", (t_r1_dup,)).fetchone()
            if r1 and r1["decision"] == "BLOCK" and r1["risk_score"] >= 0.80 and "R1_duplicate_invoice" in r1_codes and r1_alert == ("HIGH", "OPEN") and "already seen" in r1_details:
                record("E2E R1 Duplicate Invoice", "PASS", f"decision={r1['decision']} risk={r1['risk_score']} alert={r1_alert} detail='{r1_details}'")
            else:
                record("E2E R1 Duplicate Invoice", "FAIL", f"row={r1} alert={r1_alert}")

            # Verify E2E 3 (R3)
            r3 = rows.get(r3_ids[-1])
            r3_codes = [x["code"] for x in (r3["reasons"] if r3 else [])]
            r3_alert = conn.execute("SELECT severity, status FROM alerts WHERE txn_id = %s::uuid", (r3_ids[-1],)).fetchone()
            if r3 and "R3_velocity_burst" in r3_codes and r3["decision"] == "REVIEW" and r3_alert == ("MEDIUM", "OPEN"):
                record("E2E R3 Velocity Burst", "PASS", f"decision={r3['decision']} risk={r3['risk_score']} alert={r3_alert}")
            else:
                record("E2E R3 Velocity Burst", "FAIL", f"row={r3} alert={r3_alert}")

            # Verify E2E 4 (R5)
            r5 = rows.get(t_trv_2)
            r5_codes = [x["code"] for x in (r5["reasons"] if r5 else [])]
            r5_alert = conn.execute("SELECT severity, status FROM alerts WHERE txn_id = %s::uuid", (t_trv_2,)).fetchone()
            if r5 and "R5_impossible_travel" in r5_codes and r5["decision"] == "BLOCK" and r5_alert == ("HIGH", "OPEN"):
                record("E2E R5 Impossible Travel", "PASS", f"decision={r5['decision']} risk={r5['risk_score']} alert={r5_alert}")
            else:
                record("E2E R5 Impossible Travel", "FAIL", f"row={r5} alert={r5_alert}")

            # Verify E2E 5 (Replay & SET NX)
            norm_cnt = conn.execute("SELECT count(*) FROM transactions WHERE txn_id = %s::uuid", (t_norm,)).fetchone()[0]
            seen_exists = rds.exists(f"seen:{CO_A}:{t_norm}")
            vel_cnt = rds.zcard(f"vel:{CO_A}:E-NORM")
            if norm_cnt == 1 and seen_exists == 1 and vel_cnt == 1:
                record("Integration Replay / SET NX Dedupe", "PASS", f"db_rows={norm_cnt} seen_key={seen_exists} redis_vel_zcard={vel_cnt}")
            else:
                record("Integration Replay / SET NX Dedupe", "FAIL", f"db_rows={norm_cnt} seen_key={seen_exists} redis_vel_zcard={vel_cnt}")

            # Verify E2E 6 (Out-of-order event)
            ooo = rows.get(t_ooo)
            ooo_codes = [x["code"] for x in (ooo["reasons"] if ooo else [])]
            if ooo and "R5_impossible_travel" not in ooo_codes:
                record("E2E Out-of-Order Event (no false R5)", "PASS", f"decision={ooo['decision']} reasons={ooo_codes}")
            else:
                record("E2E Out-of-Order Event (no false R5)", "FAIL", f"row={ooo}")

            # Verify E2E 7 (Multi-tenant isolation in scoring & Redis)
            tb = rows.get(t_b_inv)
            tb_codes = [x["code"] for x in (tb["reasons"] if tb else [])]
            if tb and "R1_duplicate_invoice" not in tb_codes and tb["decision"] == "APPROVE":
                record("E2E Multi-Tenant Isolation (scoring)", "PASS", f"tenant_b decision={tb['decision']} reasons={tb_codes}")
            else:
                record("E2E Multi-Tenant Isolation (scoring)", "FAIL", f"row={tb}")

            # Verify DLQ routing
            dlq_hit = False
            dlq_deadline = time.time() + 10.0
            while time.time() < dlq_deadline:
                m = dlq_consumer.poll(1.0)
                if m is None or m.error():
                    continue
                txt = m.value().decode("utf-8", errors="replace")
                if marker in txt:
                    dlq_hit = True
                    break
            dlq_consumer.close()
            record("Integration Malformed Event -> DLQ", "PASS" if dlq_hit else "FAIL", f"marker_found={dlq_hit}")

            # Verify score_revision upsert guard directly on isolated txn
            with conn.cursor() as cur:
                upsert_sql = """
                    INSERT INTO transactions (
                        txn_id, company_id, employee_id, vendor_id, category, amount,
                        occurred_at, risk_score, rule_score, decision, score_revision
                    ) VALUES (%s::uuid, %s, 'E-NORM', 'V-NORM', 'office', 1234.50, %s, %s, %s, %s, %s)
                    ON CONFLICT (txn_id) DO UPDATE SET
                        risk_score = EXCLUDED.risk_score,
                        rule_score = EXCLUDED.rule_score,
                        decision = EXCLUDED.decision,
                        score_revision = EXCLUDED.score_revision
                    WHERE EXCLUDED.score_revision > transactions.score_revision
                """
                cur.execute(upsert_sql, (t_norm, CO_A, base_dt, 0.99, 0.99, "BLOCK", 1))
                rev1_check = conn.execute("SELECT score_revision, decision FROM transactions WHERE txn_id = %s::uuid", (t_norm,)).fetchone()
                cur.execute(upsert_sql, (t_norm, CO_A, base_dt, 0.55, 0.55, "REVIEW", 2))
                rev2_check = conn.execute("SELECT score_revision, decision FROM transactions WHERE txn_id = %s::uuid", (t_norm,)).fetchone()
            conn.commit()
            if rev1_check == (1, "APPROVE") and rev2_check == (2, "REVIEW"):
                record("Integration Postgres Upsert score_revision", "PASS", f"equal_rev={rev1_check} higher_rev={rev2_check}")
            else:
                record("Integration Postgres Upsert score_revision", "FAIL", f"equal_rev={rev1_check} higher_rev={rev2_check}")

            # Verify alert duplicate prevention
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO alerts (company_id, txn_id, severity, status) VALUES (%s, %s::uuid, 'HIGH', 'OPEN') ON CONFLICT (txn_id) DO NOTHING",
                    (CO_A, t_r1_dup),
                )
            conn.commit()
            alert_cnt = conn.execute("SELECT count(*) FROM alerts WHERE txn_id = %s::uuid", (t_r1_dup,)).fetchone()[0]
            record("Integration Alert Duplicate Prevention", "PASS" if alert_cnt == 1 else "FAIL", f"alert_count={alert_cnt}")

            # Verify API Gateway login + retrieval + X-Data-Source: live + cross-tenant 404
            r_login = client.post(f"{API_URL}/v1/auth/login", json={"email": EMAIL_A, "password": PW_A})
            if r_login.status_code == 200:
                tok = r_login.json()["access_token"]
                hdrs = {"Authorization": f"Bearer {tok}"}
                r_txn = client.get(f"{API_URL}/v1/transactions/{t_r1_dup}", headers=hdrs)
                r_other = client.get(f"{API_URL}/v1/transactions/{t_b_inv}", headers=hdrs)
                r_alerts = client.get(f"{API_URL}/v1/alerts?status=OPEN", headers=hdrs)
                r_stats = client.get(f"{API_URL}/v1/system/stats", headers=hdrs)
                ds = r_txn.headers.get("x-data-source")
                ok = (
                    r_txn.status_code == 200
                    and ds == "live"
                    and r_txn.json().get("model_version") == "rules-only"
                    and r_other.status_code == 404
                    and r_alerts.status_code == 200
                    and r_stats.status_code == 200
                )
                record(
                    "E2E API Gateway Retrieval & Live Header",
                    "PASS" if ok else "FAIL",
                    f"txn={r_txn.status_code} x-data-source={ds} cross_tenant={r_other.status_code} alerts={r_alerts.status_code} stats={r_stats.status_code}",
                )
            else:
                record("E2E API Gateway Retrieval & Live Header", "FAIL", f"login={r_login.status_code}")

        finally:
            # Cleanup ONLY records created for this E2E run
            with conn.cursor() as cur:
                cur.execute("DELETE FROM companies WHERE company_id IN (%s, %s)", (CO_A, CO_B))
            conn.commit()
            for pattern in (f"*{CO_A}*", f"*{CO_B}*"):
                for k in rds.scan_iter(match=pattern, count=100):
                    created_redis_keys.append(k)
            if created_redis_keys:
                rds.delete(*set(created_redis_keys))

            after = {
                t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                for t in ("companies", "users", "api_keys", "transactions", "alerts")
            }
            print("AFTER_CLEANUP:", after, flush=True)
            preserved = after == baseline
            record("Cleanup & Data Preservation", "PASS" if preserved else "FAIL", f"baseline={baseline} after={after}")

    print("\nSUMMARY:", json.dumps(RESULTS, indent=2))


if __name__ == "__main__":
    main()
