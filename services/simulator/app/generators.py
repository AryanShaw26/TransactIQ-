import random
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import uuid4

AttackType = Literal["split", "duplicate", "travel", "burst"]

CATEGORIES = ["travel", "meals", "software", "office", "vendor_invoice", "utilities", "training", "marketing"]
EMPLOYEES = [f"E-{i:04d}" for i in range(1, 201)]
VENDORS = [f"V-{i:04d}" for i in range(1, 51)]


def build_normal_event(rng: random.Random, now: datetime | None = None) -> dict:
    ts = now or datetime.now(UTC)
    return {
        "txn_id": str(uuid4()),
        "employee_id": rng.choice(EMPLOYEES),
        "vendor_id": rng.choice(VENDORS),
        "category": rng.choice(CATEGORIES),
        "amount": f"{rng.uniform(150.0, 4500.0):.2f}",
        "currency": "INR",
        "country": "IN",
        "channel": rng.choice(["card", "card", "card", "invoice", "reimbursement"]),
        "occurred_at": ts.isoformat(),
    }


def build_attack_events(
    attack_type: AttackType,
    rng: random.Random,
    *,
    approval_limit: float = 10000.0,
    now: datetime | None = None,
) -> tuple[str, list[dict]]:
    base_ts = now or datetime.now(UTC)
    emp = rng.choice(EMPLOYEES)
    vendor = rng.choice(VENDORS)

    if attack_type == "split":
        events = []
        for i in range(4):
            amt = round(approval_limit * rng.uniform(0.92, 0.99), 2)
            events.append(
                {
                    "txn_id": str(uuid4()),
                    "employee_id": emp,
                    "vendor_id": vendor,
                    "category": "office",
                    "amount": f"{amt:.2f}",
                    "currency": "INR",
                    "country": "IN",
                    "channel": "card",
                    "occurred_at": (base_ts + timedelta(minutes=i * 8)).isoformat(),
                }
            )
        return emp, events

    if attack_type == "duplicate":
        inv_no = f"INV-SIM-{rng.randint(10000, 99999)}"
        amt = f"{rng.uniform(25000.0, 85000.0):.2f}"
        events = [
            {
                "txn_id": str(uuid4()),
                "employee_id": emp,
                "vendor_id": vendor,
                "category": "vendor_invoice",
                "amount": amt,
                "currency": "INR",
                "country": "IN",
                "channel": "invoice",
                "invoice_no": inv_no,
                "occurred_at": (base_ts + timedelta(minutes=i * 5)).isoformat(),
            }
            for i in range(2)
        ]
        return emp, events

    if attack_type == "travel":
        events = [
            {
                "txn_id": str(uuid4()),
                "employee_id": emp,
                "vendor_id": vendor,
                "category": "travel",
                "amount": f"{rng.uniform(3500.0, 12000.0):.2f}",
                "currency": "INR",
                "country": "IN",
                "channel": "card",
                "occurred_at": base_ts.isoformat(),
            },
            {
                "txn_id": str(uuid4()),
                "employee_id": emp,
                "vendor_id": rng.choice(VENDORS),
                "category": "travel",
                "amount": f"{rng.uniform(4500.0, 18000.0):.2f}",
                "currency": "INR",
                "country": "SG",
                "channel": "card",
                "occurred_at": (base_ts + timedelta(minutes=45)).isoformat(),
            },
        ]
        return emp, events

    # burst
    events = [
        {
            "txn_id": str(uuid4()),
            "employee_id": emp,
            "vendor_id": rng.choice(VENDORS),
            "category": rng.choice(CATEGORIES),
            "amount": f"{rng.uniform(800.0, 4200.0):.2f}",
            "currency": "INR",
            "country": "IN",
            "channel": "card",
            "occurred_at": (base_ts + timedelta(seconds=i * 30)).isoformat(),
        }
        for i in range(8)
    ]
    return emp, events
