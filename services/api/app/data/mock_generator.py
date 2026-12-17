import hashlib
import math
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from uuid import NAMESPACE_URL, UUID, uuid5

from app.schemas.alert import AlertOut, AlertReviewer, AlertTransactionSummary
from app.schemas.transaction import ModelReason, Reason, RuleReason, TransactionOut

CATEGORIES = [
    "travel",
    "meals",
    "software",
    "office",
    "vendor_invoice",
    "utilities",
    "training",
    "marketing",
]
CHANNELS = ["card", "card", "card", "card", "invoice", "reimbursement", "payroll"]
IST = timezone(timedelta(hours=5, minutes=30))

TOTAL_TXNS = 5000
FLAGGED_COUNT = 100


@dataclass
class CompanyDataset:
    transactions: list[TransactionOut]  # sorted descending by (scored_at, txn_id)
    txn_by_id: dict[UUID, TransactionOut]
    alerts: list[AlertOut]  # sorted descending by (created_at, txn_id)
    alert_by_id: dict[int, AlertOut]
    anchor: datetime


def _company_prefix(company_id: str) -> int:
    digest = hashlib.sha256(company_id.encode("utf-8")).hexdigest()
    return (int(digest[:8], 16) % 9_000_000_000) * 1000


def _build_reasons(
    pattern: str, vendor_id: str, amount: Decimal, rng: random.Random
) -> tuple[str, float, float, float, list[Reason]]:
    if pattern == "duplicate":
        risk = round(rng.uniform(0.82, 0.95), 2)
        rule = round(rng.uniform(0.75, 0.92), 2)
        ml = round(rng.uniform(0.70, 0.90), 2)
        reasons: list[Reason] = [
            RuleReason(
                code="R1_duplicate_invoice",
                detail=f"Invoice matches an earlier payment to {vendor_id} for {amount:.2f} INR",
                weight=rule,
            )
        ]
        return "BLOCK", risk, rule, ml, reasons

    if pattern == "split":
        risk = round(rng.uniform(0.55, 0.90), 2)
        decision = "BLOCK" if risk >= 0.80 else "REVIEW"
        rule = round(rng.uniform(0.60, 0.80), 2)
        ml = round(rng.uniform(0.50, 0.85), 2)
        contrib = round(rng.uniform(0.20, 0.38), 2)
        reasons = [
            RuleReason(
                code="R2_split_purchase",
                detail=f"4 payments to {vendor_id} in 38 min, each 92-99% of approval limit",
                weight=rule,
            ),
            ModelReason(feature="cnt_1h", contribution=contrib),
        ]
        return decision, risk, rule, ml, reasons

    if pattern == "velocity":
        risk = round(rng.uniform(0.47, 0.70), 2)
        rule = round(rng.uniform(0.45, 0.65), 2)
        ml = round(rng.uniform(0.40, 0.68), 2)
        reasons = [
            RuleReason(
                code="R3_velocity_burst",
                detail="7 card transactions within 14 minutes across 3 categories",
                weight=rule,
            )
        ]
        return "REVIEW", risk, rule, ml, reasons

    if pattern == "outlier":
        risk = round(rng.uniform(0.50, 0.80), 2)
        decision = "BLOCK" if risk >= 0.80 else "REVIEW"
        rule = round(rng.uniform(0.45, 0.70), 2)
        ml = round(rng.uniform(0.55, 0.82), 2)
        contrib = round(rng.uniform(0.22, 0.42), 2)
        reasons = [
            RuleReason(
                code="R4_amount_outlier",
                detail=f"Amount {amount:.2f} INR is 4.8x above employee baseline",
                weight=rule,
            ),
            ModelReason(feature="amt_z", contribution=contrib),
        ]
        return decision, risk, rule, ml, reasons

    if pattern == "travel":
        risk = round(rng.uniform(0.80, 0.93), 2)
        rule = round(rng.uniform(0.78, 0.92), 2)
        ml = round(rng.uniform(0.65, 0.88), 2)
        reasons = [
            RuleReason(
                code="R5_impossible_travel",
                detail="Card used in SG 45 min after an in-person spend in IN",
                weight=rule,
            )
        ]
        return "BLOCK", risk, rule, ml, reasons

    # new_vendor
    risk = round(rng.uniform(0.46, 0.65), 2)
    rule = round(rng.uniform(0.45, 0.65), 2)
    ml = round(rng.uniform(0.35, 0.60), 2)
    reasons = [
        RuleReason(
            code="R6_new_vendor_big_amount",
            detail=f"First transaction with {vendor_id} exceeds 25,000 INR threshold",
            weight=rule,
        )
    ]
    return "REVIEW", risk, rule, ml, reasons


def build_dataset(company_id: str, seed: int, anchor: datetime) -> CompanyDataset:
    if anchor.tzinfo is None:
        anchor = anchor.replace(tzinfo=UTC)
    else:
        anchor = anchor.astimezone(UTC)

    rng = random.Random(f"{seed}:{company_id}")

    employees = [f"E-{i:04d}" for i in range(1, 201)]
    vendors = [f"V-{i:04d}" for i in range(1, 61)]

    emp_profiles: dict[str, tuple[list[str], float, float]] = {}
    for emp in employees:
        fav_cats = rng.sample(CATEGORIES, 3)
        mu = rng.uniform(6.4, 8.2)
        sigma = rng.uniform(0.4, 0.9)
        emp_profiles[emp] = (fav_cats, mu, sigma)

    # Generate 5,000 timestamps over 30 days ending at anchor, weighted to business hours/weekdays
    timestamps: list[datetime] = []
    start_ts = anchor - timedelta(days=30)
    for _ in range(TOTAL_TXNS):
        while True:
            day_offset = rng.uniform(0, 30)
            candidate = start_ts + timedelta(days=day_offset)
            local_dt = candidate.astimezone(IST)
            weekday_ok = local_dt.weekday() < 5 or rng.random() < 0.25
            biz_hour_ok = 9 <= local_dt.hour <= 19 or rng.random() < 0.15
            if weekday_ok and biz_hour_ok:
                timestamps.append(candidate)
                break
    timestamps.sort()

    flagged_indices = set(rng.sample(range(TOTAL_TXNS), FLAGGED_COUNT))
    # Weighted patterns: ~20% BLOCK patterns, ~80% REVIEW/mixed
    patterns = ["duplicate", "split", "velocity", "outlier", "travel", "new_vendor"]
    pattern_weights = [12, 22, 22, 22, 8, 14]

    raw_txns: list[TransactionOut] = []
    raw_alerts: list[AlertOut] = []
    prefix = _company_prefix(company_id)
    alert_seq = 0

    for idx, occurred_at in enumerate(timestamps, start=1):
        emp = rng.choice(employees)
        fav_cats, mu, sigma = emp_profiles[emp]
        category = rng.choice(fav_cats) if rng.random() < 0.75 else rng.choice(CATEGORIES)
        vendor = rng.choice(vendors)
        channel = rng.choice(CHANNELS)
        country = "IN" if rng.random() < 0.94 else rng.choice(["US", "SG", "GB", "AE"])

        val = math.exp(rng.gauss(mu, sigma))
        amount = Decimal(f"{max(50.0, min(val, 450000.0)):.2f}")

        latency_ms = rng.randint(60, 260)
        ingested_at = occurred_at + timedelta(seconds=1)
        scored_at = ingested_at + timedelta(milliseconds=latency_ms)
        txn_id = uuid5(NAMESPACE_URL, f"transactiq:{company_id}:{idx}")

        if (idx - 1) in flagged_indices:
            pattern = rng.choices(patterns, weights=pattern_weights, k=1)[0]
            if pattern in ("duplicate", "new_vendor", "outlier"):
                amount = Decimal(f"{rng.uniform(26000.0, 145000.0):.2f}")
            elif pattern == "split":
                amount = Decimal(f"{rng.uniform(9200.0, 9950.0):.2f}")
            elif pattern == "travel":
                country = "SG"

            decision, risk_score, rule_score, ml_score, reasons = _build_reasons(pattern, vendor, amount, rng)
            invoice_no = f"INV-{1000 + idx}" if channel == "invoice" or pattern == "duplicate" else None

            txn = TransactionOut(
                txn_id=txn_id,
                company_id=company_id,
                employee_id=emp,
                vendor_id=vendor,
                category=category,
                amount=amount,
                currency="INR",
                country=country,
                channel=channel,
                invoice_no=invoice_no,
                occurred_at=occurred_at,
                ingested_at=ingested_at,
                risk_score=risk_score,
                rule_score=rule_score,
                ml_score=ml_score,
                decision=decision,
                reasons=reasons,
                model_version="demo",
                scored_at=scored_at,
                latency_ms=latency_ms,
                score_revision=1,
            )

            alert_seq += 1
            alert_id = prefix + alert_seq
            severity = "HIGH" if decision == "BLOCK" else "MEDIUM"
            roll = rng.random()
            if roll < 0.70:
                status = "OPEN"
                resolved_at = None
                reviewer = None
                note = None
            elif roll < 0.90:
                status = "CONFIRMED_FRAUD"
                resolved_at = scored_at + timedelta(minutes=rng.randint(15, 360))
                reviewer = AlertReviewer(
                    user_id=uuid5(NAMESPACE_URL, f"reviewer:{company_id}"), name="Demo Reviewer"
                )
                note = "Confirmed during demo review"
            else:
                status = "FALSE_POSITIVE"
                resolved_at = scored_at + timedelta(minutes=rng.randint(15, 360))
                reviewer = AlertReviewer(
                    user_id=uuid5(NAMESPACE_URL, f"reviewer:{company_id}"), name="Demo Reviewer"
                )
                note = "Expected business spend (demo)"

            alert = AlertOut(
                alert_id=alert_id,
                txn_id=txn_id,
                severity=severity,
                status=status,
                reviewer=reviewer,
                note=note,
                created_at=scored_at,
                resolved_at=resolved_at,
                transaction=AlertTransactionSummary(
                    employee_id=emp,
                    vendor_id=vendor,
                    category=category,
                    amount=amount,
                    currency="INR",
                    decision=decision,
                    risk_score=risk_score,
                    reasons=reasons,
                ),
            )
            raw_alerts.append(alert)
        else:
            risk_score = round(rng.uniform(0.02, 0.29), 2)
            rule_score = round(rng.uniform(0.00, 0.20), 2)
            ml_score = round(rng.uniform(0.02, 0.28), 2)
            txn = TransactionOut(
                txn_id=txn_id,
                company_id=company_id,
                employee_id=emp,
                vendor_id=vendor,
                category=category,
                amount=amount,
                currency="INR",
                country=country,
                channel=channel,
                invoice_no=f"INV-{1000 + idx}" if channel == "invoice" else None,
                occurred_at=occurred_at,
                ingested_at=ingested_at,
                risk_score=risk_score,
                rule_score=rule_score,
                ml_score=ml_score,
                decision="APPROVE",
                reasons=[],
                model_version="demo",
                scored_at=scored_at,
                latency_ms=latency_ms,
                score_revision=1,
            )

        raw_txns.append(txn)

    # Sort descending by (scored_at, txn_id)
    txns_desc = sorted(raw_txns, key=lambda t: (t.scored_at or t.occurred_at, str(t.txn_id)), reverse=True)
    alerts_desc = sorted(raw_alerts, key=lambda a: (a.created_at, str(a.txn_id)), reverse=True)

    return CompanyDataset(
        transactions=txns_desc,
        txn_by_id={t.txn_id: t for t in txns_desc},
        alerts=alerts_desc,
        alert_by_id={a.alert_id: a for a in alerts_desc},
        anchor=anchor,
    )
