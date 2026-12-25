"""Real Redpanda probe for invoice timestamp keys and worker redelivery."""
from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path

from confluent_kafka import Consumer, KafkaError, Producer
from confluent_kafka.admin import AdminClient, NewTopic


BROKER = os.environ.get("KAFKA", "redpanda:9092")


def create_topic(admin, topic):
    future = admin.create_topics([NewTopic(topic, num_partitions=6, replication_factor=1)])
    try:
        future[topic].result(20)
    except Exception as exc:
        if "already exists" not in str(exc).lower():
            raise


def assigned(consumer, deadline=15):
    end = time.monotonic() + deadline
    while time.monotonic() < end:
        consumer.poll(0.1)
        if consumer.assignment():
            return
    raise RuntimeError("consumer did not receive a partition assignment")


def main():
    run_id = uuid.uuid4().hex[:10]
    peer_topic = f"e6-peer-{run_id}"
    crash_topic = f"e6-crash-{run_id}"
    admin = AdminClient({"bootstrap.servers": BROKER})
    create_topic(admin, peer_topic)
    create_topic(admin, crash_topic)
    peer_group = f"e6-peer-workers-{run_id}"
    workers = [Consumer({"bootstrap.servers": BROKER, "group.id": peer_group, "auto.offset.reset": "earliest",
        "enable.auto.commit": False, "session.timeout.ms": 6000, "heartbeat.interval.ms": 1000}) for _ in range(2)]
    for worker in workers:
        worker.subscribe([peer_topic])
    for worker in workers:
        assigned(worker)

    key = b"CO0015:VE00482:2025-11-25T05:18:55+00:00"
    producer = Producer({"bootstrap.servers": BROKER, "acks": "all"})
    event_ids = [f"peer-{i}" for i in range(12)]
    delivered_partitions = []
    for event_id in event_ids:
        payload = json.dumps({"txn_id": event_id, "company_id": "CO0015", "vendor_id": "VE00482",
            "occurred_at": "2025-11-25T05:18:55+00:00"}).encode()
        producer.produce(peer_topic, key=key, value=payload,
            on_delivery=lambda error, message: delivered_partitions.append(message.partition()) if error is None else (_ for _ in ()).throw(error))
    if producer.flush(20):
        raise RuntimeError("peer messages did not flush")
    seen = []
    deadline = time.monotonic() + 20
    while len(seen) < len(event_ids) and time.monotonic() < deadline:
        for index, worker in enumerate(workers):
            message = worker.poll(0.1)
            if message is not None and message.error() is None:
                seen.append((index, message.partition(), message.key(), json.loads(message.value()), message))
    peer_single_partition = len({row[1] for row in seen}) == 1 and len(seen) == len(event_ids)
    peer_single_worker = len({row[0] for row in seen}) == 1 and len(seen) == len(event_ids)
    key_preserved = all(row[2] == key for row in seen)
    for index, worker in enumerate(workers):
        delivered = [row[4] for row in seen if row[0] == index]
        if delivered:
            worker.commit(message=delivered[-1], asynchronous=False)
        worker.close()

    crash_group = f"e6-crash-worker-{run_id}"
    first = Consumer({"bootstrap.servers": BROKER, "group.id": crash_group, "auto.offset.reset": "earliest",
        "enable.auto.commit": False, "session.timeout.ms": 6000, "heartbeat.interval.ms": 1000})
    first.subscribe([crash_topic])
    assigned(first)
    crash_id = f"redelivery-{run_id}"
    producer.produce(crash_topic, key=key, value=json.dumps({"txn_id": crash_id}).encode())
    producer.flush(20)
    first_message = None
    deadline = time.monotonic() + 15
    while first_message is None and time.monotonic() < deadline:
        message = first.poll(0.2)
        if message is not None and message.error() is None:
            first_message = message
    if first_message is None:
        raise RuntimeError("crash probe worker did not receive the test event")
    first_delivery = (first_message.partition(), first_message.offset(), json.loads(first_message.value())["txn_id"])
    first.close()  # Simulated worker crash before offset commit.

    replacement = Consumer({"bootstrap.servers": BROKER, "group.id": crash_group, "auto.offset.reset": "earliest",
        "enable.auto.commit": False, "session.timeout.ms": 6000, "heartbeat.interval.ms": 1000})
    replacement.subscribe([crash_topic])
    redelivery = None
    deadline = time.monotonic() + 20
    while redelivery is None and time.monotonic() < deadline:
        message = replacement.poll(0.2)
        if message is not None and message.error() is None:
            redelivery = message
    if redelivery is None:
        replacement.close()
        raise RuntimeError("replacement worker did not receive uncommitted event")
    second_delivery = (redelivery.partition(), redelivery.offset(), json.loads(redelivery.value())["txn_id"])
    replacement.commit(asynchronous=False)
    replacement.close()

    result = {"broker": BROKER, "peer_events": len(seen), "peer_partition_count": len({row[1] for row in seen}),
        "peer_worker_count": len({row[0] for row in seen}), "partition_key_exact": key_preserved,
        "same_timestamp_peer_partition_affinity": peer_single_partition,
        "single_worker_owned_peer_partition": peer_single_worker, "delivery_partitions": delivered_partitions,
        "crash_before_commit_redelivered_same_offset": first_delivery == second_delivery,
        "first_delivery": first_delivery, "replacement_delivery": second_delivery,
        "replacement_committed_offset": True,
        "status": "PASS" if peer_single_partition and peer_single_worker and key_preserved and first_delivery == second_delivery else "FAIL"}
    evidence_path = Path(__file__).resolve().parents[1] / "docs" / "results" / "experiment6_kafka_coordination.json"
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    evidence_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    for topic in (peer_topic, crash_topic):
        try:
            admin.delete_topics([topic])[topic].result(20)
        except Exception:
            pass
    if result["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
