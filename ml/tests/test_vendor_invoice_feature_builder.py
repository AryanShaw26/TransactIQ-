from datetime import UTC, datetime

import pytest

from transactiq_core.vendor_history import VendorHistory
from transactiq_core.vendor_invoice_features import (
    VendorInvoiceFeatureError,
    build_vendor_invoice_features,
)


def history(**overrides):
    values = dict(
        prior_count=0,
        prior_sum=0.0,
        prior_mean=None,
        prior_max=None,
        count_1h=0,
        sum_1h=0.0,
        count_24h=0,
        sum_24h=0.0,
        count_7d=0,
        sum_7d=0.0,
        count_30d=0,
        sum_30d=0.0,
        distinct_employees=0,
        unit_price_sum=0.0,
        unit_price_count=0,
        unit_price_mean=None,
        duplicate_invoice_count=0,
        onboarding_age_days=None,
    )
    values.update(overrides)
    return VendorHistory(**values)


def event(**overrides):
    values = dict(
        txn_id="11111111-1111-4111-8111-111111111111",
        company_id="acme-demo",
        vendor_id="V-001",
        amount="200.00",
        currency="USD",
        category="vendor_invoice",
        occurred_at="2026-01-31T12:30:00Z",
        invoice_number="INV-001",
        invoice_line_items=[
            {"quantity": "1", "unit_price": "100.00", "line_total": "100.00"},
            {"quantity": "2", "unit_price": "50.00", "line_total": "100.00"},
        ],
    )
    values.update(overrides)
    return values


def test_exact_36_feature_names_and_types() -> None:
    features = build_vendor_invoice_features(
        event(),
        history(),
        timezone_name="Asia/Kolkata",
    )
    assert len(features) == 36
    assert features["amount"] == 200.0
    assert features["hour"] == 18
    assert features["weekday"] == 5
    assert features["month"] == 1
    assert features["is_weekend"] == 1
    assert features["is_off_hours"] == 0
    assert features["invoice_item_count"] == 2
    assert features["invoice_total_quantity"] == 3
    assert features["invoice_mean_unit_price"] == 75.0
    assert features["vendor_prior_avg_amount"] is None
    assert features["vendor_prior_max_amount"] is None
    assert features["amount_vs_vendor_prior_avg"] is None
    assert features["currency_USD"] == 1
    assert features["category_vendor_invoice"] == 1


def test_existing_history_calculates_ratios() -> None:
    snapshot = history(
        prior_count=2,
        prior_sum=400.0,
        prior_mean=200.0,
        prior_max=300.0,
        count_30d=2,
        sum_30d=400.0,
        distinct_employees=2,
        unit_price_count=2,
        unit_price_sum=250.0,
        unit_price_mean=125.0,
        duplicate_invoice_count=1,
        onboarding_age_days=30.0,
    )
    features = build_vendor_invoice_features(
        event(amount="250.00"),
        snapshot,
        timezone_name="Asia/Kolkata",
    )
    assert features["amount_vs_vendor_prior_avg"] == 1.25
    assert features["invoice_amount_vs_vendor_prior_avg"] == 1.25
    assert features["vendor_prior_mean_unit_price"] == 125.0
    assert features["invoice_unit_price_deviation_ratio"] == 0.6
    assert features["vendor_invoice_velocity_30d"] == 2
    assert features["duplicate_invoice_prior_count"] == 1
    assert features["vendor_onboarding_age_days"] == 30.0


@pytest.mark.parametrize(
    "override",
    [
        {"amount": "0"},
        {"currency": "ZZZ"},
        {"invoice_line_items": []},
        {"invoice_line_items": [{"quantity": "1", "unit_price": "100", "line_total": "99"}]},
    ],
)
def test_invalid_values_are_rejected(override) -> None:
    raw = event(**override)
    with pytest.raises(VendorInvoiceFeatureError):
        build_vendor_invoice_features(raw, history(), timezone_name="Asia/Kolkata")


def test_missing_category_uses_category_nan() -> None:
    raw = event(category=None)
    features = build_vendor_invoice_features(
        raw,
        history(),
        timezone_name="Asia/Kolkata",
    )
    assert features["category_vendor_invoice"] == 0
    assert features["category_nan"] == 1


def test_missing_currency_uses_currency_nan() -> None:
    raw = event(currency=None)
    features = build_vendor_invoice_features(
        raw,
        history(),
        timezone_name="Asia/Kolkata",
    )
    assert sum(
        features[name]
        for name in (
            "currency_CAD",
            "currency_EUR",
            "currency_GBP",
            "currency_INR",
            "currency_USD",
        )
    ) == 0
    assert features["currency_nan"] == 1


@pytest.mark.parametrize(
    ("timezone_name", "timestamp", "expected_hour", "expected_weekday"),
    [
        ("UTC", "2026-01-01T00:30:00Z", 0, 3),
        ("Asia/Kolkata", "2026-01-01T00:30:00Z", 6, 3),
        ("America/New_York", "2026-07-01T00:30:00Z", 20, 1),
        ("Europe/London", "2026-07-01T23:30:00Z", 0, 3),
        ("Asia/Singapore", "2026-01-01T00:30:00Z", 8, 3),
    ],
)
def test_timezone_features(timezone_name, timestamp, expected_hour, expected_weekday) -> None:
    from transactiq_core.vendor_invoice_features import build_vendor_invoice_features

    features = build_vendor_invoice_features(
        event(occurred_at=timestamp),
        history(),
        timezone_name=timezone_name,
    )
    assert features["hour"] == expected_hour
    assert features["weekday"] == expected_weekday


def test_missing_or_invalid_timezone_is_rejected() -> None:
    from transactiq_core.vendor_invoice_features import (
        VendorInvoiceFeatureError,
        build_vendor_invoice_features,
    )

    with pytest.raises(VendorInvoiceFeatureError, match="tenant timezone"):
        build_vendor_invoice_features(event(), history(), timezone_name=None)
    with pytest.raises(VendorInvoiceFeatureError, match="invalid tenant timezone"):
        build_vendor_invoice_features(
            event(),
            history(),
            timezone_name="Not/A_Timezone",
        )


def test_builder_output_reaches_model_and_shadow_probability() -> None:
    from ml.inference.predictors import ModelRegistry

    features = build_vendor_invoice_features(
        event(),
        history(),
        timezone_name="Asia/Kolkata",
    )
    registry = ModelRegistry("ML_Model_Artifcats")
    predictor = registry.load("invoice")
    prediction = predictor.predict(features)

    assert len(features) == 36
    assert 0.0 <= prediction["fraud_probability"] <= 1.0
    assert prediction["classification_threshold"] == 0.172355517745018
    assert prediction["domain"] == "invoice"


def test_scorer_shadow_prediction_does_not_change_rules_decision() -> None:
    import importlib.util
    import sys
    from pathlib import Path

    import fakeredis
    import orjson

    from ml.inference.predictors import ModelRegistry

    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        "checkpoint5_scorer",
        root / "services" / "scorer" / "app" / "worker.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    class Producer:
        def __init__(self):
            self.messages = []

        def produce(self, topic, key, value):
            self.messages.append((topic, key, value))

        def flush(self, timeout=10):
            return 0

    features = build_vendor_invoice_features(
        event(),
        history(),
        timezone_name="Asia/Kolkata",
    )
    raw = event(
        txn_id="22222222-2222-4222-8222-222222222222",
        channel="invoice",
        domain="vendor_invoice",
        ml_features=features,
    )
    raw.pop("invoice_line_items")
    message = orjson.dumps(
        {
            "txn_id": raw["txn_id"],
            "company_id": raw["company_id"],
            "employee_id": "EMP-1",
            "vendor_id": raw["vendor_id"],
            "category": raw["category"],
            "amount": raw["amount"],
            "currency": raw["currency"],
            "country": "US",
            "channel": "invoice",
            "domain": "vendor_invoice",
            "occurred_at": raw["occurred_at"],
            "ml_features": features,
        }
    )
    producer = Producer()
    scored, dlq = module.process_message_batch(
        [message],
        rds=fakeredis.FakeRedis(),
        rules=[],
        producer=producer,
        model_registry=ModelRegistry("ML_Model_Artifcats"),
        database_url=None,
    )

    assert scored == 1
    assert dlq == 0
    scored_event = orjson.loads(producer.messages[0][2])
    assert scored_event["ml_score"] is None
    assert scored_event["decision"] == "APPROVE"
    assert 0.0 <= scored_event["shadow_score"] <= 1.0
