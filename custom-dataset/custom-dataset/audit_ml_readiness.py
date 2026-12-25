"""Audit saved generated CSV artifacts without regenerating or mutating them."""
from __future__ import annotations

import collections
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST_PATH = ROOT / "reports/generated/manifest.json"


def rows(path: Path):
    with path.open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def header(path: Path):
    with path.open(encoding="utf-8", newline="") as stream:
        return next(csv.reader(stream))


def audit() -> dict:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    checks = []

    def check(name, status, detail):
        checks.append({"name": name, "status": status, "detail": detail})

    start, end = manifest["config"]["period_start"], manifest["config"]["period_end"]
    payment_max = max(row["payment_date"] for row in rows(ROOT / "data/raw/payments.csv"))
    check("payment_timestamp_within_generation_period", "PASS" if start <= payment_max <= end else "FAIL",
          {"period_start": start, "period_end": end, "payment_max": payment_max})

    labels = list(rows(ROOT / "data/raw/fraud_labels.csv"))
    domain_results = {}
    for kind, feature_info in manifest["features"].items():
        folder = ROOT / "data/splits" / kind.lower()
        parts = ("train", "validation", "test")
        headers = {part: header(folder / f"{part}_features.csv") for part in parts}
        equal_headers = headers["train"] == headers["validation"] == headers["test"]
        forbidden = [col for col in headers["train"] if col not in ("event_id", "company_id", "event_type", "event_timestamp")
                     and any(token in col.lower() for token in ("fraud", "label", "scenario", "case_id", "investigation"))]
        check(f"{kind.lower()}_feature_order_and_columns", "PASS" if equal_headers and not forbidden else "FAIL",
              {"column_count": len(headers["train"]), "same_order_all_partitions": equal_headers, "forbidden": forbidden})
        numeric = feature_info["numeric_columns"]
        categorical = feature_info["categorical_columns"]
        type_ok = not set(numeric) & set(categorical) and set(numeric + categorical) == set(headers["train"]) - {"event_id", "company_id", "event_type", "event_timestamp"}
        observed_types_ok = True
        for part in parts:
            for record in rows(folder / f"{part}_features.csv"):
                for column in numeric:
                    value = record[column]
                    if value:
                        try:
                            float(value)
                        except ValueError:
                            observed_types_ok = False
                            break
                if not observed_types_ok:
                    break
        type_ok = type_ok and observed_types_ok
        check(f"{kind.lower()}_numeric_categorical_contract", "PASS" if type_ok else "FAIL",
              {"numeric_count": len(numeric), "categorical": categorical, "manifest_complete": type_ok,
               "observed_numeric_values_parse": observed_types_ok})
        matrices = {part: header(folder / f"isolation_forest_{part}_numeric.csv") for part in ("train_normal", "validation", "test")}
        matrix_order_ok = all(cols == ["event_id"] + numeric for cols in matrices.values())
        check(f"{kind.lower()}_isolation_forest_numeric_order", "PASS" if matrix_order_ok else "FAIL",
              {"columns_match_manifest_numeric_order": matrix_order_ok, "numeric_count": len(numeric)})
        train_target = {r["event_id"]: r["is_fraud"] for r in rows(folder / "train_targets.csv")}
        normal_ids = [r["event_id"] for r in rows(folder / "isolation_forest_train_normal_numeric.csv")]
        normal_ok = all(train_target.get(event_id) == "0" for event_id in normal_ids)
        check(f"{kind.lower()}_isolation_forest_train_legitimate_only", "PASS" if normal_ok else "FAIL",
              {"normal_rows": len(normal_ids), "all_target_zero": normal_ok})
        assignment_rows = list(rows(ROOT / "data/splits/company_holdout_assignments.csv"))
        assignments = {r["event_id"]: (r["split"], r["company_id"]) for r in assignment_rows}
        companies_by_split = {part: {a["company_id"] for a in assignment_rows if a["split"] == part} for part in ("train", "test")}
        holdout_ok = True
        for part in ("train", "test"):
            for row in rows(ROOT / "data/splits/company_holdout" / kind.lower() / f"{part}_features.csv"):
                if assignments.get(row["event_id"]) != (part, row["company_id"]) or row["company_id"] not in companies_by_split[part]:
                    holdout_ok = False
        check(f"{kind.lower()}_company_isolation", "PASS" if holdout_ok else "FAIL",
              {"company_count": len({r["company_id"] for r in assignment_rows}), "all_rows_match_assignment": holdout_ok})
        holdout_headers = {part: header(ROOT / "data/splits/company_holdout" / kind.lower() / f"{part}_features.csv") for part in ("train", "test")}
        check(f"{kind.lower()}_company_holdout_feature_order", "PASS" if holdout_headers["train"] == holdout_headers["test"] == headers["train"] else "FAIL",
              {"matches_chronological_feature_contract": holdout_headers["train"] == holdout_headers["test"] == headers["train"]})
        target_split = {}
        for part in ("train", "validation", "test"):
            for row in rows(folder / f"{part}_targets.csv"):
                target_split[row["event_id"]] = part
        case_splits = collections.defaultdict(set)
        for label in labels:
            event_id = f"{kind}:{label['record_id']}"
            if label["record_type"] == kind and event_id in target_split:
                case_splits[label["fraud_case_id"]].add(target_split[event_id])
        crossing = [parts for parts in case_splits.values() if len(parts) > 1]
        domain_results[kind] = {"cases_audited": len(case_splits), "crossing_cases": len(crossing)}
        check(f"{kind.lower()}_fraud_case_partition_boundary", "PASS" if not crossing else "WARNING",
              domain_results[kind] | {"crossings_by_boundary": {
                  f"{a}/{b}": sum(a in p and b in p for p in crossing)
                  for a, b in (("train", "validation"), ("train", "test"), ("validation", "test"))}})

    approval_features = manifest["features"]["CARD_TRANSACTION"]["features"]
    approval_ok = "approval_limit_before" in approval_features and "approval_limit" in approval_features and not any(
        col in approval_features for col in ("approval_limit_after", "approval_limit_change_ratio"))
    check("approval_limit_scoring_time_availability", "PASS" if approval_ok else "FAIL",
          {"before_and_current_present": "approval_limit_before" in approval_features and "approval_limit" in approval_features,
           "after_or_change_ratio_excluded": not any(col in approval_features for col in ("approval_limit_after", "approval_limit_change_ratio"))})

    fail_count = sum(item["status"] == "FAIL" for item in checks)
    warning_count = sum(item["status"] == "WARNING" for item in checks)
    result = {"audit_version": "1.2", "source_manifest_version": manifest.get("generator_version"),
              "source_feature_contract_version": manifest.get("feature_contract_version"),
              "checks": checks, "summary": {"pass": len(checks) - fail_count - warning_count,
                                             "fail": fail_count, "warning": warning_count},
              "fraud_case_partitions": domain_results,
              "limitations": ["Saved Parquet files could not be opened by this runtime; CSV schemas and source manifest contracts were audited.",
                              "No model training or dynamic taint analysis was performed."]}
    return result


if __name__ == "__main__":
    result = audit()
    output = ROOT / "reports/generated/ml_readiness_audit.json"
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["feature_contract_version"] = "1.2"
    manifest["ml_readiness_audit"] = {"report": "reports/generated/ml_readiness_audit.json",
                                      "summary": result["summary"],
                                      "fraud_case_partitions": result["fraud_case_partitions"]}
    for kind, audit_result in result["fraud_case_partitions"].items():
        manifest["splits"].setdefault(kind, {})["fraud_case_boundary_audit"] = audit_result
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    lines = ["# TransactIQ Custom Dataset V1.2 ML Readiness Audit", "",
             f"Saved artifact audit: **{result['summary']['pass']} PASS, {result['summary']['fail']} FAIL, {result['summary']['warning']} WARNING**.",
             "", "## Results", "", "| Check | Status | Evidence |", "|---|---|---|"]
    for item in result["checks"]:
        lines.append(f"| `{item['name']}` | **{item['status']}** | `{json.dumps(item['detail'], sort_keys=True)}` |")
    lines += ["", "## Fraud case partition audit", "", "| Domain | Cases audited | Cases crossing train/validation/test |", "|---|---:|---:|"]
    for kind, detail in result["fraud_case_partitions"].items():
        lines.append(f"| {kind} | {detail['cases_audited']} | {detail['crossing_cases']} |")
    lines += ["", "## Approval policy timing", "", "`approval_limit_before` and the event-scoring `approval_limit` are retained. `approval_limit_after` and `approval_limit_change_ratio` are absent from predictors.",
              "", "## Limitations", ""] + [f"- {item}" for item in result["limitations"]]
    (ROOT / "reports/generated/ml_readiness_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))
    if result["summary"]["fail"]:
        raise SystemExit(1)
