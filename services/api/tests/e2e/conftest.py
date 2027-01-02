import hashlib
import os
import secrets
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
import psycopg
import pytest
import redis
from dotenv import dotenv_values

from tests.root_helper import find_repo_root


API_URL = "http://localhost:8001"
INGEST_URL = "http://localhost:8000"
FRONTEND_URL = "http://localhost:5173"
ROOT = find_repo_root(__file__)


def _load_env() -> dict[str, str]:
    values = dotenv_values(ROOT / ".env")
    return {key: str(value) for key, value in values.items() if value is not None}


@pytest.fixture(scope="session")
def e2e_env() -> dict[str, str]:
    return _load_env()


@pytest.fixture(scope="session")
def seeded_acme(e2e_env: dict[str, str]) -> dict[str, str]:
    return {
        "email": "asha@acme.demo",
        "password": e2e_env.get("SEED_PASSWORD", "ChangeMe-Seed-Passw0rd!"),
    }


@pytest.fixture(scope="session")
def postgres_conn(e2e_env: dict[str, str]):
    raw_url = e2e_env["DATABASE_URL"]
    url = raw_url.replace("postgresql+psycopg://", "postgresql://").replace(
        "host.docker.internal", "localhost"
    )
    with psycopg.connect(url, connect_timeout=5) as conn:
        yield conn


@pytest.fixture(scope="session")
def redis_client(e2e_env: dict[str, str]):
    raw_url = e2e_env["REDIS_URL"]
    url = raw_url.replace("redis://:", "redis://:").replace("@redis:", "@localhost:")
    client = redis.Redis.from_url(url, decode_responses=True, socket_connect_timeout=3)
    assert client.ping()
    yield client


@pytest.fixture(autouse=True)
def clear_e2e_rate_limits(redis_client):
    for pattern in ("rl:login:*", "rl:register_ip:*"):
        for key in redis_client.scan_iter(match=pattern, count=100):
            redis_client.delete(key)


@pytest.fixture
def synthetic_tenant(e2e_env: dict[str, str], postgres_conn, redis_client):
    tag = secrets.token_hex(5)
    company_name = f"E2E Browser {tag}"
    email = f"e2e-{tag}@example.com"
    password = f"E2e-Browser-{secrets.token_hex(8)}!"
    api_key = f"tiq_e2e_browser_{secrets.token_hex(16)}"
    company_id = ""

    with httpx.Client(timeout=10) as client:
        response = client.post(
            f"{API_URL}/v1/auth/register",
            json={"name": "E2E Browser Admin", "email": email, "company_name": company_name, "password": password},
            headers={"X-Requested-With": "TransactIQ"},
        )
        assert response.status_code == 201, f"registration returned {response.status_code}"
        company_id = response.json()["user"]["company"]["company_id"]
        key_hash = hashlib.sha256(api_key.encode()).hexdigest()

        with postgres_conn.cursor() as cur:
            cur.execute(
                "INSERT INTO api_keys (company_id, key_hash, name) VALUES (%s, %s, 'e2e-browser')",
                (company_id, key_hash),
            )
        postgres_conn.commit()
        redis_client.set(f"apikey:{key_hash}", company_id)

        yield {
            "company_id": company_id,
            "company_name": company_name,
            "email": email,
            "password": password,
            "api_key": api_key,
        }

    with postgres_conn.cursor() as cur:
        cur.execute("DELETE FROM companies WHERE company_id = %s", (company_id,))
    postgres_conn.commit()
    redis_client.delete(f"apikey:{hashlib.sha256(api_key.encode()).hexdigest()}")


def wait_for_transaction(
    postgres_conn,
    txn_id: str,
    timeout_s: float = 20,
) -> dict | None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        with postgres_conn.cursor() as cur:
            cur.execute(
                """
                SELECT txn_id::text, company_id, employee_id, vendor_id, amount,
                       decision, risk_score, reasons, model_version
                FROM transactions WHERE txn_id = %s::uuid
                """,
                (txn_id,),
            )
            row = cur.fetchone()
        if row:
            return {
                "txn_id": row[0],
                "company_id": row[1],
                "employee_id": row[2],
                "vendor_id": row[3],
                "amount": str(row[4]),
                "decision": row[5],
                "risk_score": row[6],
                "reasons": row[7],
                "model_version": row[8],
            }
        time.sleep(0.25)
    return None


@pytest.fixture
def synthetic_transaction(synthetic_tenant: dict[str, str], postgres_conn):
    txn_id = str(uuid4())
    occurred_at = datetime.now(UTC).isoformat()
    with httpx.Client(timeout=10) as client:
        response = client.post(
            f"{INGEST_URL}/v1/transactions",
            json={
                "txn_id": txn_id,
                "employee_id": f"E-PW-{secrets.token_hex(3)}",
                "vendor_id": f"V-PW-{secrets.token_hex(3)}",
                "category": "office",
                "amount": "1234.50",
                "currency": "INR",
                "country": "IN",
                "channel": "card",
                "occurred_at": occurred_at,
            },
            headers={"X-API-Key": synthetic_tenant["api_key"]},
        )
        assert response.status_code == 202

    row = wait_for_transaction(postgres_conn, txn_id)
    assert row is not None
    yield txn_id, row

    with postgres_conn.cursor() as cur:
        cur.execute("DELETE FROM transactions WHERE txn_id = %s::uuid", (txn_id,))
    postgres_conn.commit()
