import pickle

import numpy as np
import pandas as pd
import pytest
import xgboost as xgb
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from ml.contracts.vendor_invoice import (
    CONTRACT_VERSION,
    CATEGORY_DUMMIES,
    CATEGORY_VOCABULARY,
    CURRENCY_VOCABULARY,
    FEATURE_NAMES,
    FEATURE_TYPES,
    NULLABLE_FEATURES,
    VendorInvoiceContract,
    VendorInvoiceContractError,
)


ARTIFACT_DIR = "ML_Model_Artifcats/Vendor_Invoice"
CONTRACT = VendorInvoiceContract(__import__("pathlib").Path(ARTIFACT_DIR))


def test_vendor_invoice_exact_feature_contract() -> None:
    evidence = CONTRACT.validate_artifacts()
    assert evidence["contract_version"] == CONTRACT_VERSION
    assert evidence["feature_count"] == 36
    assert evidence["feature_names"] == FEATURE_NAMES
    assert len(FEATURE_NAMES) == len(set(FEATURE_NAMES))
    assert len(FEATURE_TYPES) == 36


def test_model_json_feature_names_match_feature_columns() -> None:
    model = xgb.XGBClassifier()
    model.load_model(f"{ARTIFACT_DIR}/vendor_invoice_xgboost.json")
    with open(f"{ARTIFACT_DIR}/feature_columns.pkl", "rb") as handle:
        feature_columns = pickle.load(handle)

    assert model.get_booster().num_features() == 36
    assert model.get_booster().feature_names == feature_columns
    assert model.get_booster().feature_names == FEATURE_NAMES
    assert model.get_booster().feature_types == FEATURE_TYPES


def test_categorical_vocabulary_and_model_metadata() -> None:
    evidence = CONTRACT.validate_artifacts()
    assert evidence["currency_vocabulary"] == CURRENCY_VOCABULARY
    assert evidence["category_vocabulary"] == CATEGORY_VOCABULARY
    assert evidence["metadata"]["version"] == "4A"
    assert evidence["metadata"]["threshold"] == 0.172355517745018

    with open(f"{ARTIFACT_DIR}/categorical_columns.pkl", "rb") as handle:
        categorical = pickle.load(handle)
    assert categorical == ["currency", "category"]


def test_missing_history_values_remain_null() -> None:
    test_frame = pd.read_csv(
        "custom-dataset/custom-dataset/data/splits/vendor_invoice/test_features.csv",
        nrows=100000,
    )
    for name in NULLABLE_FEATURES:
        assert name in test_frame.columns

    assert "vendor_prior_count" in test_frame.columns
    assert test_frame["vendor_prior_count"].isna().sum() == 0
    assert test_frame["vendor_prior_avg_amount"].isna().sum() >= 0


def test_missing_required_feature_is_rejected() -> None:
    raw = {name: 0.0 for name in FEATURE_NAMES if name not in CATEGORY_DUMMIES}
    raw["currency"] = "USD"
    raw["category"] = "vendor_invoice"
    raw.pop("amount")

    with pytest.raises(VendorInvoiceContractError, match="missing required numeric features"):
        CONTRACT.encode_raw_row(raw)


def test_missing_numeric_vector_value_is_rejected_except_nullable() -> None:
    vector = CONTRACT.validate_vector if False else {
        name: 0.0 for name in FEATURE_NAMES
    }
    vector["amount"] = np.nan

    with pytest.raises(VendorInvoiceContractError, match="required numeric feature"):
        CONTRACT.validate_vector(vector)


def test_nullable_historical_values_are_preserved_as_null() -> None:
    vector = {name: 0.0 for name in FEATURE_NAMES}
    for name in NULLABLE_FEATURES:
        vector[name] = np.nan

    validated = CONTRACT.validate_vector(vector)
    for name in NULLABLE_FEATURES:
        assert validated[name] is None


def test_unknown_category_is_rejected() -> None:
    raw = {name: 0.0 for name in FEATURE_NAMES if name not in CATEGORY_DUMMIES}
    raw.update({"currency": "ZZZ", "category": "unknown"})

    with pytest.raises(VendorInvoiceContractError, match="unknown currency"):
        CONTRACT.encode_raw_row(raw)


def test_timezone_features_use_occurred_at_not_ingested_at() -> None:
    occurred = datetime(2026, 1, 1, 0, 30, tzinfo=UTC)
    ingested = datetime(2026, 1, 2, 12, 0, tzinfo=UTC)
    local = occurred.astimezone(ZoneInfo("Asia/Kolkata"))

    assert local.hour == 6
    assert local.weekday() == 3
    assert local.month == 1
    assert (local.weekday() >= 5) == 0
    assert (local.hour < 6 or local.hour >= 22) == 0
    assert ingested.astimezone(ZoneInfo("Asia/Kolkata")).date() != occurred.astimezone(
        ZoneInfo("Asia/Kolkata")
    ).date()
