import fakeredis
import pytest
from pathlib import Path
from ml.inference.predictors import DomainPredictor, PredictionError

from transactiq_core.features import build_features


def event(txn_id: str, timestamp: str, amount: float = 100.0) -> dict:
    return {
        "txn_id": txn_id,
        "company_id": "CO-TEST",
        "employee_id": "EMP-1",
        "vendor_id": "VEN-1",
        "category": "software",
        "amount": amount,
        "currency": "INR",
        "country": "IN",
        "occurred_at": timestamp,
        "invoice_no": "INV-1",
    }


def test_tenant_and_same_timestamp_history() -> None:
    redis = fakeredis.FakeRedis(decode_responses=False)
    first = build_features(redis, event("TX1", "2026-01-01T10:00:00Z", 100.0))
    peer = build_features(redis, event("TX2", "2026-01-01T10:00:00Z", 200.0))
    assert first["features"]["employee_prior_count"] == 0
    assert peer["features"]["employee_prior_count"] == 0
    assert peer["features"]["cnt_24h"] == 0


def test_future_events_never_enter_features() -> None:
    redis = fakeredis.FakeRedis(decode_responses=False)
    build_features(redis, event("TX1", "2026-01-01T10:00:00Z", 100.0))
    future = build_features(redis, event("TX2", "2025-12-31T10:00:00Z", 999.0))
    assert future["features"]["employee_prior_count"] == 0


def test_window_and_duplicate_calculation() -> None:
    redis = fakeredis.FakeRedis(decode_responses=False)
    build_features(redis, event("TX1", "2026-01-01T10:00:00Z", 100.0))
    second = build_features(redis, event("TX2", "2026-01-01T10:30:00Z", 200.0))
    replay = build_features(redis, event("TX2", "2026-01-01T10:30:00Z", 200.0))
    assert second["features"]["cnt_1h"] == 1
    assert second["features"]["sum_1h"] == 100.0
    assert replay["features"]["employee_prior_count"] == 0
    assert replay["features"]["cnt_1h"] == 2


def test_tenant_isolation() -> None:
    redis = fakeredis.FakeRedis(decode_responses=False)
    first = event("TX1", "2026-01-01T10:00:00Z", 100.0)
    build_features(redis, first)
    other = dict(first, company_id="CO-OTHER", txn_id="TX2")
    result = build_features(redis, other)
    assert result["features"]["employee_prior_count"] == 0


def test_missing_model_file_fails_safely(tmp_path: Path) -> None:
    with pytest.raises((PredictionError, OSError)):
        DomainPredictor("expense", tmp_path)


def test_inference_exception_is_isolated(monkeypatch: pytest.MonkeyPatch) -> None:
    predictor = DomainPredictor(
        "expense",
        "ML_Model_Artifcats/Expense",
        "custom-dataset/custom-dataset/data/splits/expense_claim/train_features.csv",
    )

    def fail(_matrix):
        raise RuntimeError("model inference failed")

    monkeypatch.setattr(predictor.model, "predict_proba", fail)
    frame = __import__("pandas").read_csv(
        "custom-dataset/custom-dataset/data/splits/expense_claim/test_features.csv",
        nrows=1,
    )
    with pytest.raises(RuntimeError, match="model inference failed"):
        predictor.predict(frame)


def test_redis_unavailable_is_an_explicit_dependency_error() -> None:
    class UnavailableRedis:
        def set(self, *_args, **_kwargs):
            raise ConnectionError("redis unavailable")

    with pytest.raises(ConnectionError, match="redis unavailable"):
        build_features(UnavailableRedis(), event("TX1", "2026-01-01T10:00:00Z", 100.0))
