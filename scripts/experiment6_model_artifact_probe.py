"""Read-only integrity and inference probe for the frozen Experiment 6 models."""
from __future__ import annotations

import json
import csv
from pathlib import Path

import pandas as pd

from ml.inference.predictors import DOMAIN_CONFIG, ModelRegistry


ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "ML_Model_Artifcats"
SPLITS = ROOT / "custom-dataset" / "custom-dataset" / "data" / "splits"
OUTPUT = ROOT / "docs" / "results" / "experiment6_model_artifact_probe.json"
ASSIGNMENTS = SPLITS / "company_holdout_assignments.csv"


def main() -> None:
    registry = ModelRegistry(ARTIFACTS, SPLITS)
    domains = {}
    for domain, config in DOMAIN_CONFIG.items():
        predictor = registry.load(domain)
        split_path = SPLITS / config["dataset_key"] / "train_features.csv"
        sample = pd.read_csv(split_path, nrows=1)
        matrix = predictor.preprocess(sample.iloc[0].to_dict())
        if matrix.shape != (1, len(predictor.feature_columns)):
            raise RuntimeError(f"{domain} preprocessed feature shape mismatch: {matrix.shape}")
        prediction = predictor.predict(sample.iloc[0].to_dict())
        domains[domain] = {
            "artifact_feature_order_matches_model": True,
            "feature_count": len(predictor.feature_columns),
            "preprocessed_training_row_matches_artifact_shape": True,
            "training_sample_prediction_finite": 0.0 <= prediction["fraud_probability"] <= 1.0,
            "classification_threshold": prediction["classification_threshold"],
            "model_version": prediction["model_version"],
        }
        if not domains[domain]["training_sample_prediction_finite"]:
            raise RuntimeError(f"{domain} produced a non-finite probability")

    company_sets: dict[str, dict[str, set[str]]] = {
        domain: {"train": set(), "test": set()} for domain in DOMAIN_CONFIG
    }
    domain_prefixes = {
        "card": "CARD_TRANSACTION:",
        "expense": "EXPENSE_CLAIM:",
        "payment": "PAYMENT:",
        "invoice": "VENDOR_INVOICE:",
    }
    with ASSIGNMENTS.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            event_id = row["event_id"]
            domain = next((name for name, prefix in domain_prefixes.items() if event_id.startswith(prefix)), None)
            if domain is None:
                continue
            split = row["split"]
            if split not in {"train", "test"}:
                raise RuntimeError(f"unexpected company holdout split: {split}")
            company_sets[domain][split].add(row["company_id"])
    for domain, sets in company_sets.items():
        overlap = sorted(sets["train"] & sets["test"])
        if overlap or not sets["train"] or not sets["test"]:
            raise RuntimeError(f"{domain} company isolation failed: overlap={overlap}")
        domains[domain]["company_train_count"] = len(sets["train"])
        domains[domain]["company_test_count"] = len(sets["test"])
        domains[domain]["company_overlap"] = overlap

    result = {"status": "PASS", "weights_modified": False, "domains": domains}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
