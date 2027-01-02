import sys

import fakeredis

from tests.root_helper import find_repo_root

ROOT = find_repo_root(__file__)
sys.path.insert(0, str(ROOT / "packages"))

from transactiq_core import (
    FEATURE_ORDER,
    REASON_DICTIONARY,
    build_features,
    get_company_p95,
    load_rules_from_yaml,
    score_event_rules_only,
)
from transactiq_core.rules import (
    AmountOutlierRule,
    DuplicateInvoiceRule,
    ImpossibleTravelRule,
    NewVendorBigAmountRule,
    OffHoursRule,
    RoundAmountsRule,
    SplitPurchaseRule,
    VelocityBurstRule,
)

RULES_YAML = ROOT / "services" / "scorer" / "rules.yaml"


def _base_event(**overrides):
    ev = {
        "txn_id": "11111111-1111-1111-1111-111111111111",
        "company_id": "acme-demo",
        "employee_id": "E-0001",
        "vendor_id": "V-0001",
        "category": "office",
        "amount": "1234.50",
        "currency": "INR",
        "country": "IN",
        "channel": "card",
        "occurred_at": "2026-12-16T06:00:00Z",  # 11:30 IST Wednesday
    }
    ev.update(overrides)
    return ev


def test_feature_order_exact() -> None:
    assert FEATURE_ORDER == (
        "cnt_10m",
        "cnt_1h",
        "cnt_24h",
        "sum_1h",
        "amt_z",
        "amt_over_limit_ratio",
        "new_vendor",
        "country_changed",
        "hours_since_last",
        "hour_local",
        "is_weekend",
        "vendor_cnt_24h",
        "near_limit_cnt_1h",
        "is_round_amount",
        "dup_invoice",
    )


def test_build_features_idempotent_on_replay_and_amt_z_warmup() -> None:
    rds = fakeredis.FakeRedis()
    ev = _base_event(txn_id="00000000-0000-0000-0000-000000000001", amount="1000.00")

    first = build_features(rds, ev, approval_limit=10000.0)
    assert first["duplicate_event"] is False
    assert len(first["vector"]) == 15
    assert first["features"]["amt_z"] == 0.0

    # Replay same txn_id: must NOT mutate counts or stats (remains 1, never increments to 2)
    replay1 = build_features(rds, ev, approval_limit=10000.0)
    assert replay1["duplicate_event"] is True
    assert replay1["features"]["cnt_10m"] == 1.0
    assert replay1["features"]["cnt_1h"] == 1.0

    replay2 = build_features(rds, ev, approval_limit=10000.0)
    assert replay2["duplicate_event"] is True
    assert replay2["features"]["cnt_10m"] == 1.0
    assert replay2["features"]["cnt_1h"] == 1.0

    # Feed 4 more distinct events (total 5) then 6th event should have non-zero amt_z for outlier
    for i in range(2, 6):
        e = _base_event(
            txn_id=f"00000000-0000-0000-0000-00000000000{i}",
            amount=str(1000.0 + i * 10),
            occurred_at=f"2026-12-16T06:0{i}:00Z",
        )
        res = build_features(rds, e, approval_limit=10000.0)
        assert res["features"]["amt_z"] == 0.0  # n_prev < 5

    outlier = _base_event(
        txn_id="00000000-0000-0000-0000-000000000006",
        amount="9000.00",
        occurred_at="2026-12-16T06:10:00Z",
    )
    out_res = build_features(rds, outlier, approval_limit=10000.0)
    assert out_res["features"]["amt_z"] > 3.5


def test_reservoir_fallback_and_p95() -> None:
    rds = fakeredis.FakeRedis()
    for i in range(10):
        get_company_p95(rds, "co-small", float(100 * (i + 1)), update=True)
    # Expire 60s cache to trigger refresh: 10 samples (<200) -> 3 * median([100..1000]) = 1650
    rds.delete("p95cache:co-small")
    val = get_company_p95(rds, "co-small", update=False)
    assert val == 1650.0

    rds2 = fakeredis.FakeRedis()
    for i in range(200):
        get_company_p95(rds2, "co-big", float(i + 1), update=True)
    rds2.delete("p95cache:co-big")
    p95 = get_company_p95(rds2, "co-big", update=False)
    assert p95 == 190.0


def test_rules_positive_and_negative_and_dictionary() -> None:
    ev = _base_event()
    assert DuplicateInvoiceRule(0.85).check(ev, {"dup_invoice": 1.0}).code == "R1_duplicate_invoice"
    assert DuplicateInvoiceRule(0.85).check(ev, {"dup_invoice": 0.0}) is None

    assert SplitPurchaseRule(0.55).check(ev, {"near_limit_cnt_1h": 2}).code == "R2_split_purchase"
    assert SplitPurchaseRule(0.55).check(ev, {"near_limit_cnt_1h": 0, "amt_over_limit_ratio": 0.2}) is None

    assert VelocityBurstRule(0.50).check(ev, {"cnt_10m": 5}).code == "R3_velocity_burst"
    assert VelocityBurstRule(0.50).check(ev, {"cnt_10m": 2}) is None

    assert AmountOutlierRule(0.55).check(ev, {"amt_z": 4.0}).code == "R4_amount_outlier"
    assert AmountOutlierRule(0.55).check(ev, {"amt_z": 1.2}) is None

    assert ImpossibleTravelRule(0.82).check(ev, {"country_changed": 1.0, "hours_since_last": 1.0}).code == "R5_impossible_travel"
    assert ImpossibleTravelRule(0.82).check(ev, {"country_changed": 1.0, "hours_since_last": 5.0}) is None

    assert NewVendorBigAmountRule(0.48).check(_base_event(amount="50000"), {"new_vendor": 1.0}, {"company_p95": 20000.0}).code == "R6_new_vendor_big_amount"
    assert NewVendorBigAmountRule(0.48).check(_base_event(amount="5000"), {"new_vendor": 1.0}, {"company_p95": 20000.0}) is None

    assert OffHoursRule(0.25).check(_base_event(category="office"), {"hour_local": 23.0, "is_weekend": 0.0}).code == "R7_off_hours"
    assert OffHoursRule(0.25).check(_base_event(category="office"), {"hour_local": 11.0, "is_weekend": 0.0}) is None
    assert OffHoursRule(0.25).check(_base_event(category="meals"), {"hour_local": 23.0, "is_weekend": 1.0}) is None

    assert RoundAmountsRule(0.25).check(ev, {"is_round_amount": 1.0, "cnt_24h": 2}).code == "R8_round_amounts"
    assert RoundAmountsRule(0.25).check(ev, {"is_round_amount": 0.0, "cnt_24h": 5}) is None

    assert len(REASON_DICTIONARY) == 8


def test_rules_only_scoring_boundaries_and_r1_floor() -> None:
    rules = load_rules_from_yaml(RULES_YAML)
    ev = _base_event()

    # Clean event -> APPROVE
    clean = score_event_rules_only(ev, {"dup_invoice": 0.0, "hour_local": 11.0}, rules)
    assert clean.decision == "APPROVE"
    assert clean.ml_score is None
    assert clean.model_version == "rules-only"
    assert clean.score_revision == 1

    # Boundary == 0.45 -> REVIEW
    rev_rule = [SplitPurchaseRule(0.45)]
    exact_rev = score_event_rules_only(ev, {"near_limit_cnt_1h": 2}, rev_rule, review_threshold=0.45, block_threshold=0.80)
    assert exact_rev.decision == "REVIEW"

    # Boundary == 0.80 -> BLOCK
    blk_rule = [SplitPurchaseRule(0.80)]
    exact_blk = score_event_rules_only(ev, {"near_limit_cnt_1h": 2}, blk_rule, review_threshold=0.45, block_threshold=0.80)
    assert exact_blk.decision == "BLOCK"

    # R1 floor forces >= 0.80 even if YAML weight were low
    low_r1 = [DuplicateInvoiceRule(0.10)]
    floored = score_event_rules_only(ev, {"dup_invoice": 1.0}, low_r1)
    assert floored.risk_score >= 0.80
    assert floored.decision == "BLOCK"


def test_r1_canonicalization_blank_invoice_and_tenant_isolation() -> None:
    import pytest

    assert "paid" not in REASON_DICTIONARY["R1_duplicate_invoice"].lower()
    assert "seen" in REASON_DICTIONARY["R1_duplicate_invoice"].lower()

    rds = fakeredis.FakeRedis()
    # Blank/whitespace invoice numbers must NOT collide as duplicates
    b1 = build_features(rds, _base_event(txn_id="a1", invoice_no="   ", occurred_at="2026-12-16T06:00:00Z"))
    b2 = build_features(rds, _base_event(txn_id="a2", invoice_no="", occurred_at="2026-12-16T06:05:00Z"))
    assert b1["features"]["dup_invoice"] == 0.0
    assert b2["features"]["dup_invoice"] == 0.0

    # Canonical match (trim + uppercase) within same tenant+vendor triggers R1
    c1 = build_features(rds, _base_event(txn_id="a3", invoice_no=" inv-999 ", occurred_at="2026-12-16T06:10:00Z"))
    c2 = build_features(rds, _base_event(txn_id="a4", invoice_no="INV-999", occurred_at="2026-12-16T06:15:00Z"))
    assert c1["features"]["dup_invoice"] == 0.0
    assert c2["features"]["dup_invoice"] == 1.0

    # Different tenant with identical vendor + invoice_no must NOT collide
    other_tenant = build_features(
        rds,
        _base_event(company_id="globex-corp", txn_id="a5", invoice_no="INV-999", occurred_at="2026-12-16T06:20:00Z"),
    )
    assert other_tenant["features"]["dup_invoice"] == 0.0

    # Invalid thresholds must be rejected explicitly
    with pytest.raises(ValueError):
        score_event_rules_only(_base_event(), {}, [], review_threshold=0.80, block_threshold=0.45)
    with pytest.raises(ValueError):
        score_event_rules_only(_base_event(), {}, [], review_threshold=0.0, block_threshold=0.80)
    with pytest.raises(ValueError):
        score_event_rules_only(_base_event(), {}, [], review_threshold=0.45, block_threshold=1.5)


def test_r4_zero_variance_and_r5_same_timestamp_missing_country() -> None:
    rds = fakeredis.FakeRedis()
    # 6 identical amounts -> variance is 0, amt_z must safely remain 0.0
    for i in range(1, 7):
        res = build_features(
            rds,
            _base_event(
                txn_id=f"zv-{i}",
                employee_id="E-ZV",
                amount="500.00",
                occurred_at=f"2026-12-16T06:0{i}:00Z",
            ),
        )
        assert res["features"]["amt_z"] == 0.0

    # R5: same-timestamp peer must NOT be treated as prior event
    rds_r5 = fakeredis.FakeRedis()
    build_features(
        rds_r5,
        _base_event(txn_id="r5-1", employee_id="E-R5", country="IN", occurred_at="2026-12-16T06:00:00Z"),
    )
    same_ts = build_features(
        rds_r5,
        _base_event(txn_id="r5-2", employee_id="E-R5", country="SG", occurred_at="2026-12-16T06:00:00Z"),
    )
    assert same_ts["features"]["hours_since_last"] == -1.0
    assert same_ts["features"]["country_changed"] == 0.0

    # Missing/blank country must NOT trigger false travel hit
    missing_c = build_features(
        rds_r5,
        _base_event(txn_id="r5-3", employee_id="E-R5", country="", occurred_at="2026-12-16T06:30:00Z"),
    )
    assert missing_c["features"]["country_changed"] == 0.0

    # Valid different country within 2h DOES trigger travel hit
    valid_travel = build_features(
        rds_r5,
        _base_event(txn_id="r5-4", employee_id="E-R5", country="US", occurred_at="2026-12-16T07:00:00Z"),
    )
    assert valid_travel["features"]["country_changed"] == 1.0
    assert 0.0 < valid_travel["features"]["hours_since_last"] <= 2.0

    # Future event already stored must NOT trigger travel hit on an earlier out-of-order event
    earlier = build_features(
        rds_r5,
        _base_event(txn_id="r5-5", employee_id="E-R5", country="GB", occurred_at="2026-12-16T06:45:00Z"),
    )
    assert earlier["features"]["hours_since_last"] == -1.0
    assert earlier["features"]["country_changed"] == 0.0


def test_r7_timezone_and_scoring_cap_and_exact_boundaries() -> None:
    rds = fakeredis.FakeRedis()
    # 2026-12-16T18:30:00Z is 00:00 IST (off-hours) in Asia/Kolkata, but 18:30 UTC (normal) in UTC
    ev = _base_event(txn_id="tz-1", category="office", occurred_at="2026-12-16T18:30:00Z")
    ist = build_features(rds, ev, timezone_name="Asia/Kolkata")
    assert ist["features"]["hour_local"] == 0.0
    assert OffHoursRule(0.25).check(ev, ist["features"]) is not None

    rds2 = fakeredis.FakeRedis()
    utc = build_features(rds2, ev, timezone_name="UTC")
    assert utc["features"]["hour_local"] == 18.0
    assert OffHoursRule(0.25).check(ev, utc["features"]) is None

    # Exact score boundaries and 1.0 cap
    assert score_event_rules_only(ev, {"near_limit_cnt_1h": 2}, [SplitPurchaseRule(0.4499)]).decision == "APPROVE"
    assert score_event_rules_only(ev, {"near_limit_cnt_1h": 2}, [SplitPurchaseRule(0.45)]).decision == "REVIEW"
    assert score_event_rules_only(ev, {"near_limit_cnt_1h": 2}, [SplitPurchaseRule(0.7999)]).decision == "REVIEW"
    assert score_event_rules_only(ev, {"near_limit_cnt_1h": 2}, [SplitPurchaseRule(0.80)]).decision == "BLOCK"
    capped = score_event_rules_only(
        ev,
        {"dup_invoice": 1.0, "country_changed": 1.0, "hours_since_last": 1.0},
        [DuplicateInvoiceRule(0.85), ImpossibleTravelRule(0.82)],
    )
    assert capped.rule_score == 1.0
    assert capped.risk_score == 1.0
    assert capped.ml_score is None
    assert capped.model_version == "rules-only"
    assert capped.score_revision == 1


def test_yaml_weights_loaded_without_modification() -> None:
    rules = load_rules_from_yaml(RULES_YAML)
    assert [r.name for r in rules] == ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"]
    weights = {r.name: r.weight for r in rules}
    assert weights == {
        "R1": 0.85,
        "R2": 0.55,
        "R3": 0.50,
        "R4": 0.55,
        "R5": 0.82,
        "R6": 0.48,
        "R7": 0.25,
        "R8": 0.25,
    }
