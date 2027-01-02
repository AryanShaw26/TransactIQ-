import argparse
import hashlib
import json
import secrets
import sys
from pathlib import Path

import httpx
import psycopg
import redis
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]


def load_env() -> dict[str, str]:
    values = dotenv_values(ROOT / ".env")
    return {key: str(value) for key, value in values.items() if value is not None}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--runtime-file", required=True)
    parser.add_argument("--cleanup", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    env = load_env()
    runtime_path = Path(args.runtime_file)

    database_url = env["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://").replace(
        "host.docker.internal", "localhost"
    )
    redis_url = env["REDIS_URL"].replace("@redis:", "@localhost:")

    if args.cleanup:
        runtime = json.loads(runtime_path.read_text(encoding="utf-8"))
        with psycopg.connect(database_url, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM companies WHERE company_id = %s", (runtime["tenant_id"],))
            conn.commit()
        rds = redis.Redis.from_url(redis_url, decode_responses=True)
        rds.delete(f"apikey:{runtime['key_hash']}")
        for key in rds.scan_iter(match=f"*{runtime['tenant_id']}*", count=100):
            rds.delete(key)
        return 0

    tag = secrets.token_hex(5)
    tenant_name = f"k6-load-{args.run_id}-{tag}"
    email = f"k6-{tag}@example.com"
    password = f"K6-Load-{secrets.token_hex(12)}!"
    api_key = f"tiq_k6_{secrets.token_hex(20)}"
    key_hash = hashlib.sha256(api_key.encode()).hexdigest()

    with httpx.Client(timeout=15) as client:
        response = client.post(
            "http://localhost:8001/v1/auth/register",
            json={"name": "k6 Synthetic Load", "email": email, "company_name": tenant_name, "password": password},
            headers={"X-Requested-With": "TransactIQ"},
        )
        if response.status_code != 201:
            print(f"Provisioning failed with status {response.status_code}", file=sys.stderr)
            return 1
        tenant_id = response.json()["user"]["company"]["company_id"]

    with psycopg.connect(database_url, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO api_keys (company_id, key_hash, name) VALUES (%s, %s, 'k6-load-test')",
                (tenant_id, key_hash),
            )
        conn.commit()

    rds = redis.Redis.from_url(redis_url, decode_responses=True)
    rds.set(f"apikey:{key_hash}", tenant_id)

    runtime_path.write_text(
        json.dumps({
            "tenant_id": tenant_id,
            "email": email,
            "password": password,
            "api_key": api_key,
            "key_hash": key_hash,
        }),
        encoding="utf-8",
    )
    print(tenant_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
