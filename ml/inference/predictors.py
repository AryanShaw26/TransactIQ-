import json
import os
import pickle
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd
import xgboost as xgb


class PredictionError(ValueError):
    pass


@dataclass(frozen=True)
class RiskPolicy:
    low_threshold: float = 0.45
    block_threshold: float = 0.80

    def validate(self) -> None:
        if not 0.0 <= self.low_threshold <= 1.0:
            raise PredictionError("low_threshold must be within [0, 1]")
        if not 0.0 <= self.block_threshold <= 1.0:
            raise PredictionError("block_threshold must be within [0, 1]")
        if self.low_threshold >= self.block_threshold:
            raise PredictionError("low_threshold must be below block_threshold")

    def decide(self, probability: float) -> tuple[str, str]:
        if probability < self.low_threshold:
            return "LOW", "ALLOW"
        if probability < self.block_threshold:
            return "MEDIUM", "REVIEW"
        return "HIGH", "BLOCK"


DOMAIN_CONFIG = {
    "card": {
        "artifact_dir": "Card",
        "model_file": "card_xgboost.json",
        "model_name": "card_xgboost",
        "dataset_key": "card_transaction",
    },
    "expense": {
        "artifact_dir": "Expense",
        "model_file": "expense_xgboost_v2.json",
        "model_name": "expense_xgboost_v2",
        "dataset_key": "expense_claim",
    },
    "payment": {
        "artifact_dir": "Payment",
        "model_file": "payment_xgboost.json",
        "model_name": "payment_xgboost",
        "dataset_key": "payment",
    },
    "invoice": {
        "artifact_dir": "Vendor_Invoice",
        "model_file": "vendor_invoice_xgboost.json",
        "model_name": "vendor_invoice_xgboost",
        "dataset_key": "vendor_invoice",
    },
}

IDENTIFIER_AND_LABEL_COLUMNS = {
    "event_id",
    "company_id",
    "event_type",
    "event_timestamp",
    "is_fraud",
    "fraud_case_id",
    "scenario_id",
}


class DomainPredictor:
    def __init__(
        self,
        domain: str,
        artifact_dir: str | Path,
        training_features_path: str | Path | None = None,
        policy: RiskPolicy | None = None,
    ) -> None:
        self.domain = domain
        self.artifact_dir = Path(artifact_dir)
        self.policy = policy or RiskPolicy()
        self.policy.validate()

        with (self.artifact_dir / "feature_columns.pkl").open("rb") as handle:
            self.feature_columns = list(pickle.load(handle))
        with (self.artifact_dir / "categorical_columns.pkl").open("rb") as handle:
            self.categorical_columns = list(pickle.load(handle))
        with (self.artifact_dir / "metadata.json").open("r", encoding="utf-8") as handle:
            self.metadata = json.load(handle)

        model_file = DOMAIN_CONFIG[domain]["model_file"]
        self.model = xgb.XGBClassifier()
        self.model.load_model(self.artifact_dir / model_file)
        names = self.model.get_booster().feature_names
        if names is None or list(names) != self.feature_columns:
            raise PredictionError(
                f"{domain}: saved model feature names do not match feature_columns.pkl"
            )

        threshold = self.metadata.get("best_threshold", self.metadata.get("threshold"))
        if threshold is None:
            raise PredictionError(f"{domain}: no classification threshold in metadata")
        self.classification_threshold = float(threshold)
        if not 0.0 <= self.classification_threshold <= 1.0:
            raise PredictionError(f"{domain}: invalid classification threshold")

        self.training_categorical_values: dict[str, set[Any]] = {}
        if training_features_path is not None:
            training = pd.read_csv(training_features_path, nrows=500_000)
            for column in self.categorical_columns:
                if column in training.columns:
                    self.training_categorical_values[column] = set(
                        training[column].dropna().astype(str).unique().tolist()
                    )

        base_feature_columns = {
            column
            for column in self.feature_columns
            if not any(
                column.startswith(f"{categorical}_")
                for categorical in self.categorical_columns
            )
        }
        self.numeric_feature_columns = sorted(
            base_feature_columns,
            key=self.feature_columns.index,
        )

    def preprocess(self, features: Mapping[str, Any] | pd.DataFrame) -> np.ndarray:
        if isinstance(features, Mapping):
            frame = pd.DataFrame([dict(features)])
        elif isinstance(features, pd.DataFrame):
            frame = features.copy()
        else:
            raise PredictionError("features must be a mapping or pandas DataFrame")

        for forbidden in IDENTIFIER_AND_LABEL_COLUMNS & set(frame.columns):
            frame = frame.drop(columns=[forbidden])

        unknown = sorted(
            set(frame.columns)
            - set(self.feature_columns)
            - set(self.categorical_columns)
        )
        if unknown:
            raise PredictionError(
                f"{self.domain}: unsupported feature names: {', '.join(unknown)}"
            )

        expanded: pd.DataFrame
        if any(column in frame.columns for column in self.categorical_columns):
            raw = frame.copy()
            categorical_for_encoding = [
                column for column in self.categorical_columns if column in raw.columns
            ]
            expanded = pd.get_dummies(
                raw,
                columns=categorical_for_encoding,
                dummy_na=True,
                dtype=np.float64,
            )
        else:
            expanded = frame.copy()

        missing = [column for column in self.feature_columns if column not in expanded.columns]
        if missing:
            missing_numeric = [
                column for column in missing
                if not any(
                    column.startswith(f"{categorical}_")
                    for categorical in self.categorical_columns
                )
            ]
            if missing_numeric:
                raise PredictionError(
                    f"{self.domain}: missing required features: {', '.join(missing_numeric)}"
                )
            for column in missing:
                expanded[column] = 0.0

        try:
            matrix = expanded.reindex(columns=self.feature_columns).to_numpy(dtype=np.float64)
        except (TypeError, ValueError) as exc:
            raise PredictionError(f"{self.domain}: features must be numeric") from exc
        if np.isinf(matrix).any():
            raise PredictionError(f"{self.domain}: infinite feature values are not supported")
        return matrix

    def predict(self, features: Mapping[str, Any] | pd.DataFrame) -> dict[str, Any]:
        if isinstance(features, pd.DataFrame) and len(features) != 1:
            raise PredictionError("a single prediction requires exactly one feature row")
        matrix = self.preprocess(features)
        started = time.perf_counter()
        raw_probabilities = np.asarray(self.model.predict_proba(matrix), dtype=np.float64)
        latency_ms = (time.perf_counter() - started) * 1000.0
        classes = list(self.model.classes_)
        if classes != [0, 1] or raw_probabilities.shape != (1, 2):
            raise PredictionError(f"{self.domain}: model returned an invalid binary probability shape")
        if not np.isfinite(raw_probabilities).all():
            raise PredictionError(f"{self.domain}: model returned non-finite probabilities")
        if ((raw_probabilities < 0.0) | (raw_probabilities > 1.0)).any():
            raise PredictionError(f"{self.domain}: model probabilities are outside [0, 1]")
        probability = float(raw_probabilities[0, 1])
        risk_level, decision = self.policy.decide(probability)
        return {
            "domain": self.domain,
            "fraud_probability": probability,
            "risk_level": risk_level,
            "decision": decision,
            "model_name": DOMAIN_CONFIG[self.domain]["model_name"],
            "model_version": str(self.metadata.get("version", "1.0")),
            "classification_threshold": self.classification_threshold,
            "inference_latency_ms": latency_ms,
        }


class ModelRegistry:
    def __init__(
        self,
        artifact_root: str | Path,
        training_root: str | Path | None = None,
    ) -> None:
        self.artifact_root = Path(artifact_root)
        self.training_root = Path(training_root) if training_root is not None else None
        self._predictors: dict[str, DomainPredictor] = {}

    def load(self, domain: str) -> DomainPredictor:
        if domain not in DOMAIN_CONFIG:
            raise PredictionError(f"unknown domain: {domain}")
        if domain in self._predictors:
            return self._predictors[domain]
        config = DOMAIN_CONFIG[domain]
        training_path = None
        if self.training_root is not None:
            candidate = self.training_root / config["dataset_key"] / "train_features.csv"
            if candidate.exists():
                training_path = candidate
        predictor = DomainPredictor(
            domain,
            self.artifact_root / config["artifact_dir"],
            training_path,
        )
        self._predictors[domain] = predictor
        return predictor

    def load_all(self) -> dict[str, DomainPredictor]:
        return {domain: self.load(domain) for domain in DOMAIN_CONFIG}
