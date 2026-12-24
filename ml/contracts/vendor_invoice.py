import pickle
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

import numpy as np
import pandas as pd
import xgboost as xgb


CONTRACT_VERSION = "vendor-invoice-1.0"

FEATURE_NAMES = [
    "amount",
    "hour",
    "weekday",
    "month",
    "is_weekend",
    "is_off_hours",
    "vendor_prior_count",
    "vendor_prior_avg_amount",
    "vendor_prior_max_amount",
    "vendor_prior_1h_count",
    "vendor_prior_1h_sum",
    "vendor_prior_24h_count",
    "vendor_prior_24h_sum",
    "vendor_prior_7d_count",
    "vendor_prior_7d_sum",
    "vendor_prior_30d_count",
    "vendor_prior_30d_sum",
    "vendor_prior_distinct_employees",
    "amount_vs_vendor_prior_avg",
    "duplicate_invoice_prior_count",
    "vendor_onboarding_age_days",
    "invoice_item_count",
    "invoice_total_quantity",
    "invoice_mean_unit_price",
    "vendor_prior_mean_unit_price",
    "invoice_unit_price_deviation_ratio",
    "invoice_amount_vs_vendor_prior_avg",
    "vendor_invoice_velocity_30d",
    "currency_CAD",
    "currency_EUR",
    "currency_GBP",
    "currency_INR",
    "currency_USD",
    "currency_nan",
    "category_vendor_invoice",
    "category_nan",
]

FEATURE_TYPES = [
    "float",
    "int",
    "int",
    "int",
    "int",
    "int",
    "int",
    "float",
    "float",
    "int",
    "float",
    "int",
    "float",
    "int",
    "float",
    "int",
    "float",
    "int",
    "float",
    "int",
    "float",
    "int",
    "int",
    "float",
    "float",
    "float",
    "float",
    "int",
    "int",
    "int",
    "int",
    "int",
    "int",
    "int",
    "int",
    "int",
]

CURRENCY_VOCABULARY = ("CAD", "EUR", "GBP", "INR", "USD")
CATEGORY_VOCABULARY = ("vendor_invoice",)

NULLABLE_FEATURES = frozenset(
    {
        "vendor_prior_avg_amount",
        "vendor_prior_max_amount",
        "amount_vs_vendor_prior_avg",
        "vendor_onboarding_age_days",
        "invoice_mean_unit_price",
        "vendor_prior_mean_unit_price",
        "invoice_unit_price_deviation_ratio",
        "invoice_amount_vs_vendor_prior_avg",
    }
)

CATEGORY_DUMMIES = [
    "currency_CAD",
    "currency_EUR",
    "currency_GBP",
    "currency_INR",
    "currency_USD",
    "currency_nan",
    "category_vendor_invoice",
    "category_nan",
]


class VendorInvoiceContractError(ValueError):
    pass


@dataclass(frozen=True)
class VendorInvoiceContract:
    artifact_dir: Path
    model_file: str = "vendor_invoice_xgboost.json"

    def load_artifacts(self) -> tuple[xgb.XGBClassifier, list[str], list[str], dict]:
        with (self.artifact_dir / "feature_columns.pkl").open("rb") as handle:
            feature_columns = list(pickle.load(handle))
        with (self.artifact_dir / "categorical_columns.pkl").open("rb") as handle:
            categorical_columns = list(pickle.load(handle))
        with (self.artifact_dir / "metadata.json").open("r", encoding="utf-8") as handle:
            metadata = __import__("json").load(handle)

        model = xgb.XGBClassifier()
        model.load_model(self.artifact_dir / self.model_file)
        return model, feature_columns, categorical_columns, metadata

    def validate_artifacts(self) -> dict:
        model, feature_columns, categorical_columns, metadata = self.load_artifacts()
        embedded_names = model.get_booster().feature_names

        if len(feature_columns) != 36:
            raise VendorInvoiceContractError(
                f"expected 36 Vendor Invoice features, found {len(feature_columns)}"
            )
        if feature_columns != FEATURE_NAMES:
            raise VendorInvoiceContractError("feature_columns.pkl does not match the frozen order")
        if embedded_names is None or list(embedded_names) != FEATURE_NAMES:
            raise VendorInvoiceContractError("model embedded feature names do not match the frozen order")
        if categorical_columns != ["currency", "category"]:
            raise VendorInvoiceContractError("categorical_columns.pkl must be currency, category")
        if model.get_booster().num_features() != 36:
            raise VendorInvoiceContractError("model does not contain exactly 36 features")
        if metadata.get("features") != FEATURE_NAMES:
            raise VendorInvoiceContractError("metadata feature order does not match the frozen contract")
        return {
            "contract_version": CONTRACT_VERSION,
            "feature_count": 36,
            "feature_names": FEATURE_NAMES,
            "categorical_columns": categorical_columns,
            "currency_vocabulary": CURRENCY_VOCABULARY,
            "category_vocabulary": CATEGORY_VOCABULARY,
            "metadata": metadata,
        }

    def encode_raw_row(self, row: Mapping[str, object]) -> dict[str, object]:
        frame = pd.DataFrame([dict(row)])

        missing_raw = [name for name in ("currency", "category") if name not in frame.columns]
        if missing_raw:
            raise VendorInvoiceContractError(
                "missing required categorical values: " + ", ".join(missing_raw)
            )

        currency = frame.loc[0, "currency"]
        category = frame.loc[0, "category"]
        if pd.isna(currency):
            pass
        elif str(currency).upper() not in CURRENCY_VOCABULARY:
            raise VendorInvoiceContractError(f"unknown currency: {currency}")
        if pd.isna(category):
            pass
        elif str(category).lower() not in CATEGORY_VOCABULARY:
            raise VendorInvoiceContractError(f"unknown category: {category}")

        categorical = pd.DataFrame(index=frame.index)
        categorical["currency"] = frame["currency"]
        categorical["category"] = frame["category"]
        expanded = pd.get_dummies(
            categorical,
            columns=["currency", "category"],
            dummy_na=True,
            dtype=np.float64,
        )

        numeric_names = [
            name
            for name in FEATURE_NAMES
            if name not in CATEGORY_DUMMIES
        ]
        missing_numeric = [name for name in numeric_names if name not in frame.columns]
        if missing_numeric:
            raise VendorInvoiceContractError(
                "missing required numeric features: " + ", ".join(missing_numeric)
            )

        result = {name: frame.loc[0, name] for name in numeric_names}
        for name in FEATURE_NAMES:
            if name in CATEGORY_DUMMIES:
                result[name] = float(expanded.loc[0, name]) if name in expanded.columns else 0.0
        return result

    def validate_vector(self, vector: Mapping[str, object]) -> dict[str, object]:
        missing = [name for name in FEATURE_NAMES if name not in vector]
        if missing:
            raise VendorInvoiceContractError(
                "missing required features: " + ", ".join(missing)
            )

        unknown = sorted(set(vector) - set(FEATURE_NAMES))
        if unknown:
            raise VendorInvoiceContractError(
                "unsupported features: " + ", ".join(unknown)
            )

        result: dict[str, object] = {}
        for name in FEATURE_NAMES:
            value = vector[name]
            if pd.isna(value):
                if name not in NULLABLE_FEATURES:
                    raise VendorInvoiceContractError(
                        f"required numeric feature is missing: {name}"
                    )
                result[name] = None
                continue
            if isinstance(value, (bool, np.bool_)):
                raise VendorInvoiceContractError(f"invalid numeric type: {name}")
            try:
                numeric = float(value)
            except (TypeError, ValueError):
                raise VendorInvoiceContractError(f"invalid numeric type: {name}")
            if not np.isfinite(numeric):
                raise VendorInvoiceContractError(f"non-finite numeric value: {name}")
            if name in CATEGORY_DUMMIES:
                if numeric not in (0.0, 1.0):
                    raise VendorInvoiceContractError(
                        f"dummy feature must be 0 or 1: {name}"
                    )
            result[name] = numeric
        return result
