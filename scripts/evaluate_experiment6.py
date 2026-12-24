import json
import platform
import statistics
import sys
import time
from pathlib import Path

import numpy
import pandas as pd
import psutil
import xgboost
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ml.inference.predictors import ModelRegistry

ARTIFACT_ROOT = ROOT / "ML_Model_Artifcats"
DATA_ROOT = ROOT / "custom-dataset" / "custom-dataset" / "data" / "splits"
OUTPUT_DIR = ROOT / "docs" / "results"


def evaluate_holdout() -> dict:
    registry = ModelRegistry(
        ARTIFACT_ROOT,
        ROOT / "custom-dataset" / "custom-dataset" / "data" / "splits",
    )
    results = {}
    chronological = {}
    for domain in ("card", "expense", "payment", "invoice"):
        predictor = registry.load(domain)
        dataset_key = predictor.domain
        config_key = {
            "card": "card_transaction",
            "expense": "expense_claim",
            "payment": "payment",
            "invoice": "vendor_invoice",
        }[domain]

        holdout_features = pd.read_csv(
            DATA_ROOT / "company_holdout" / config_key / "test_features.csv"
        )
        holdout_targets = pd.read_csv(
            DATA_ROOT / "company_holdout" / config_key / "test_targets.csv"
        )
        matrix = predictor.preprocess(holdout_features)
        probabilities = predictor.model.predict_proba(matrix)[:, 1]
        y_true = holdout_targets.set_index("event_id").loc[
            holdout_features["event_id"], "is_fraud"
        ].to_numpy()
        y_pred = (probabilities >= predictor.classification_threshold).astype(int)

        try:
            roc_auc = float(roc_auc_score(y_true, probabilities))
        except ValueError:
            roc_auc = None
        results[domain] = {
            "rows": int(len(y_true)),
            "pr_auc": float(average_precision_score(y_true, probabilities)),
            "roc_auc": roc_auc,
            "precision": float(precision_score(y_true, y_pred, zero_division=0)),
            "recall": float(recall_score(y_true, y_pred, zero_division=0)),
            "f1": float(f1_score(y_true, y_pred, zero_division=0)),
            "confusion_matrix": confusion_matrix(y_true, y_pred).tolist(),
            "threshold": predictor.classification_threshold,
        }

        chron_features = pd.read_csv(DATA_ROOT / config_key / "test_features.csv")
        chron_targets = pd.read_csv(DATA_ROOT / config_key / "test_targets.csv")
        chron_matrix = predictor.preprocess(chron_features)
        chron_probs = predictor.model.predict_proba(chron_matrix)[:, 1]
        chron_y = chron_targets.set_index("event_id").loc[
            chron_features["event_id"], "is_fraud"
        ].to_numpy()
        chronological[domain] = {
            "rows": int(len(chron_y)),
            "pr_auc": float(average_precision_score(chron_y, chron_probs)),
            "roc_auc": float(roc_auc_score(chron_y, chron_probs)),
        }

    assignments = pd.read_csv(DATA_ROOT / "company_holdout_assignments.csv")
    heldout_companies = sorted(
        assignments.loc[assignments["split"] == "test", "company_id"].dropna().unique().tolist()
    )
    train_companies = sorted(
        assignments.loc[assignments["split"] == "train", "company_id"].dropna().unique().tolist()
    )
    return {
        "environment": {
            "python": platform.python_version(),
            "pandas": pd.__version__,
            "numpy": numpy.__version__,
            "xgboost": xgboost.__version__,
            "platform": platform.platform(),
        },
        "holdout": results,
        "chronological": chronological,
        "company_separation": {
            "heldout_companies": heldout_companies,
            "training_companies": train_companies,
            "overlap": sorted(set(heldout_companies) & set(train_companies)),
        },
    }


def benchmark() -> dict:
    registry = ModelRegistry(
        ARTIFACT_ROOT,
        ROOT / "custom-dataset" / "custom-dataset" / "data" / "splits",
    )
    output = {}
    for domain in ("card", "expense", "payment", "invoice"):
        predictor = registry.load(domain)
        config_key = {
            "card": "card_transaction",
            "expense": "expense_claim",
            "payment": "payment",
            "invoice": "vendor_invoice",
        }[domain]
        frame = pd.read_csv(
            DATA_ROOT / config_key / "test_features.csv",
            nrows=100,
        )
        matrix = predictor.preprocess(frame)
        durations = []
        for _ in range(100):
            started = time.perf_counter()
            predictor.model.predict_proba(matrix)
            durations.append((time.perf_counter() - started) * 1000.0)
        batch_seconds = sum(durations) / 1000.0
        output[domain] = {
            "batch_rows": int(len(frame)),
            "average_ms": round(statistics.mean(durations), 4),
            "p50_ms": round(sorted(durations)[49], 4),
            "p95_ms": round(sorted(durations)[94], 4),
            "maximum_ms": round(max(durations), 4),
            "throughput_rows_per_second": round(
                (len(frame) * len(durations)) / batch_seconds, 2
            ),
            "rss_mb": round(psutil.Process().memory_info().rss / 1024 / 1024, 2),
        }
    return output


if __name__ == "__main__":
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "heldout_evaluation": evaluate_holdout(),
        "performance": benchmark(),
    }
    (OUTPUT_DIR / "experiment6_metrics.json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2))
