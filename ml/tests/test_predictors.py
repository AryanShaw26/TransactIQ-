import pandas as pd
import pytest

from ml.inference.predictors import ModelRegistry, PredictionError


@pytest.fixture(scope="module")
def registry() -> ModelRegistry:
    return ModelRegistry(
        "ML_Model_Artifcats",
        "custom-dataset/custom-dataset/data/splits",
    )


def test_all_models_load(registry: ModelRegistry) -> None:
    predictors = registry.load_all()
    assert set(predictors) == {"card", "expense", "payment", "invoice"}
    for predictor in predictors.values():
        assert len(predictor.feature_columns) == predictor.model.n_features_in_
        assert predictor.model.get_booster().feature_names == predictor.feature_columns


@pytest.mark.parametrize(
    ("domain", "feature_file"),
    [
        ("card", "card_transaction/test_features.csv"),
        ("expense", "expense_claim/test_features.csv"),
        ("payment", "payment/test_features.csv"),
        ("invoice", "vendor_invoice/test_features.csv"),
    ],
)
def test_valid_dataset_prediction(
    registry: ModelRegistry,
    domain: str,
    feature_file: str,
) -> None:
    frame = pd.read_csv(
        f"custom-dataset/custom-dataset/data/splits/{feature_file}",
        nrows=1,
    )
    result = registry.load(domain).predict(frame)
    assert result["domain"] == domain
    assert 0.0 <= result["fraud_probability"] <= 1.0
    assert result["risk_level"] in {"LOW", "MEDIUM", "HIGH"}
    assert result["decision"] in {"ALLOW", "REVIEW", "BLOCK"}


def test_missing_required_feature_is_rejected(registry: ModelRegistry) -> None:
    predictor = registry.load("expense")
    with pytest.raises(PredictionError, match="missing required features"):
        predictor.predict({"amount": 100.0})


def test_unseen_category_is_safe(registry: ModelRegistry) -> None:
    frame = pd.read_csv(
        "custom-dataset/custom-dataset/data/splits/expense_claim/test_features.csv",
        nrows=1,
    )
    frame["currency"] = "ZZZ"
    matrix = registry.load("expense").preprocess(frame)
    assert matrix.shape[1] == 30
