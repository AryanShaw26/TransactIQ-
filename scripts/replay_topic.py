#!/usr/bin/env python3
"""Replay messages from txn.scored to verify PostgreSQL sink idempotency.

Usage:
  python scripts/replay_topic.py --broker localhost:19092 --topic txn.scored --database-url postgresql://...
"""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "services" / "sinks"))

import orjson
import psycopg
from confluent_kafka import Consumer

from app.pg_sink import write_batch


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--broker", default=os.environ.get("KAFKA", "redpanda:9092"))
    parser.add_argument("--topic", default="txn.scored")
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL", ""))
    parser.add_argument("--max-messages", type=int, default=5000)
    args = parser.parse_args()

    if not args.database_url:
        sys.exit("DATABASE_URL or --database-url is required")
    pg_url = args.database_url.replace("postgresql+psycopg://", "postgresql://")

    consumer = Consumer(
        {
            "bootstrap.servers": args.broker,
            "group.id": f"pg-replay-{os.getpid()}",
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
        }
    )
    consumer.subscribe([args.topic])

    events: list[dict] = []
    idle_polls = 0
    while len(events) < args.max_messages and idle_polls < 5:
        msgs = consumer.consume(num_messages=500, timeout=1.0)
        if not msgs:
            idle_polls += 1
            continue
        idle_polls = 0
        for m in msgs:
            if m.error() is None and m.value():
                events.append(orjson.loads(m.value()))
    consumer.close()

    with psycopg.connect(pg_url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM transactions")
            before_txns = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM alerts")
            before_alerts = cur.fetchone()[0]

        if events:
            write_batch(conn, events)

        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM transactions")
            after_txns = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM alerts")
            after_alerts = cur.fetchone()[0]

    print(f"Replayed {len(events)} messages from {args.topic}")
    print(f"transactions: before={before_txns} after={after_txns}")
    print(f"alerts      : before={before_alerts} after={after_alerts}")
    if before_txns != after_txns or before_alerts != after_alerts:
        sys.exit("FAIL: replay changed row counts!")
    print("PASS: replay is idempotent.")


if __name__ == "__main__":
    main()
