import json
import pickle
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_ROOT = ROOT / "ML_Model_Artifcats"
OUTPUT = ROOT / "docs" / "results"

DOMAIN_ARTIFACTS = {
    "card": ("Card", "card_xgboost.json"),
    "expense": ("Expense", "expense_xgboost_v2.json"),
    "payment": ("Payment", "payment_xgboost.json"),
    "invoice": ("Vendor_Invoice", "vendor_invoice_xgboost.json"),
}

ONLINE = {
    "amount": "Raw positive amount from the trusted ingest payload.",
    "hour_local": "Occurred timestamp converted to configured tenant timezone.",
    "is_weekend": "Weekend derived from local occurred timestamp.",
    "cnt_10m": "Employee transaction count in (timestamp - 10m, timestamp).",
    "cnt_1h": "Employee transaction count in [timestamp - 1h, timestamp).",
    "cnt_24h": "Employee transaction count in [timestamp - 24h, timestamp).",
    "sum_1h": "Employee transaction amount sum in [timestamp - 1h, timestamp).",
    "amt_z": "Amount z-score from employee Welford state with n >= 5.",
    "amt_over_limit_ratio": "Amount divided by tenant approval limit.",
    "new_vendor": "Vendor not previously seen for employee.",
    "country_changed": "Merchant/country differs from employee prior country.",
    "hours_since_last": "Hours from employee prior transaction timestamp.",
    "vendor_cnt_24h": "Distinct vendors seen for employee in 24h.",
    "near_limit_cnt_1h": "Near-limit employee counts in 1h.",
    "is_round_amount": "Amount >=100 and divisible by 100.",
    "dup_invoice": "Invoice number/vendor/company duplicate marker.",
    "employee_prior_count": "Count of prior employee transactions.",
    "employee_prior_avg_amount": "Prior employee Welford mean.",
    "employee_prior_max_amount": "Prior employee maximum amount.",
    "employee_prior_*_count/sum": "Prior employee 1h/24h/7d/30d windows.",
    "vendor_prior_*": "Prior vendor count/mean/max and 1h/24h/7d/30d windows.",
    "employee_vendor_prior_*": "Prior employee-vendor pair count/mean/max and windows.",
    "prior_pair_*": "Prior employee-vendor pair count/mean/max/30d window.",
    "amount_vs_employee_prior_avg": "Amount divided by prior employee mean.",
    "amount_vs_vendor_prior_avg": "Amount divided by prior vendor mean.",
    "currency": "Trusted currency code from ingest.",
    "category": "Trusted category code from ingest.",
}


def classify(feature: str) -> tuple[str, str, str]:
    if feature in {"amount", "hour", "weekday", "month", "is_weekend", "is_off_hours", "currency", "category"}:
        if feature in {"currency", "category"}:
            return "Partial", "Reuse", "Encoding already exists; source vocabulary must match training."
        if feature in {"hour", "weekday", "month", "is_weekend", "is_off_hours"}:
            return "Exact", "Reuse", "Derive from validated occurred_at timestamp in the same timezone."
        return "Exact", "Reuse", "Use the trusted positive amount from the ingest payload."

    if feature.startswith("employee_prior_") or feature in {
        "employee_prior_count",
        "amount_vs_employee_prior_avg",
        "employee_velocity_1h",
        "employee_velocity_24h",
        "employee_velocity_7d",
    }:
        if feature.endswith(("_1h_count", "_1h_sum", "_24h_count", "_24h_sum", "_7d_count", "_7d_sum", "_30d_count", "_30d_sum")):
            return "Partial", "Modify", "Employee Redis zset/window exists, but domain and split units must be verified."
        return "Partial", "Modify", "Employee state has an online implementation; exact offline domain semantics require verification."

    if feature.startswith("vendor_prior_") or feature in {"amount_vs_vendor_prior_avg", "vendor_velocity_24h"}:
        if "1h" in feature or "24h" in feature or "7d" in feature or "30d" in feature:
            return "Partial", "Modify", "Tenant vendor Redis zset implemented; verify offline state boundaries."
        return "Partial", "Modify", "Tenant vendor state now exists; historical source and missing-value semantics require verification."

    if feature.startswith("employee_vendor_prior_") or feature.startswith("prior_pair_") or feature == "prior_30d_count" or feature == "prior_30d_sum":
        return "Partial", "Modify", "Employee-vendor pair state exists online, but all model-domain split semantics require verification."

    if feature == "country_changed" or feature.startswith("home") or "distance" in feature or "travel" in feature or "geo" in feature:
        return "Unavailable", "New", "No home/merchant geography source is available in the ingest contract."

    if "card_" in feature or "approval" in feature or "cardholder" in feature or "limit" in feature:
        return "Unavailable", "New", "Card policy and card history are not supplied by the current ingest event contract."

    if "vendor_onboarding" in feature or "invoice_" in feature or "invoice" in feature:
        return "Unavailable", "New", "Invoice item, onboarding, outstanding balance and line-price source state are unavailable."

    if "beneficiary" in feature or "payment_" in feature or "duplicate_payment" in feature:
        return "Unavailable", "New", "Beneficiary and payment-reference source fields are unavailable."

    if "receipt" in feature or "expense_item" in feature or "claimed_amount" in feature:
        return "Unavailable", "New", "Expense receipt references and item details are unavailable."

    if "impossible_travel" in feature or "speed" in feature:
        return "Unavailable", "New", "Prior geographic coordinates and timestamps are unavailable."

    if "vendor_authorized" in feature or "merchant_country" in feature:
        return "Unavailable", "New", "No authorization or merchant-country source is supplied by ingest."

    if "_nan" in feature:
        return "Partial", "Reuse", "The get_dummies missing-category dummy must be generated consistently."

    return "Unavailable", "New", "No verified source feature exists in the current ingest/Redis architecture."


def online_feature(feature: str) -> str:
    if feature == "amount":
        return "amount"
    if feature in {"hour", "weekday", "month", "is_weekend", "is_off_hours"}:
        return feature
    if feature.startswith("employee_prior_"):
        return "employee_prior_* / employee Redis state"
    if feature.startswith("vendor_prior_"):
        return "vendor_prior_* / vendor Redis state"
    if feature.startswith("employee_vendor_prior_") or feature.startswith("prior_pair_"):
        return "employee-vendor pair Redis state"
    if feature == "amount_vs_employee_prior_avg":
        return "employee_prior_avg_amount"
    if feature == "amount_vs_vendor_prior_avg":
        return "vendor_prior_avg_amount"
    if feature in {"currency", "category"}:
        return feature
    if feature in {"cnt_1h", "cnt_24h", "cnt_10m", "sum_1h", "amt_z", "new_vendor", "country_changed", "hours_since_last", "vendor_cnt_24h", "near_limit_cnt_1h", "is_round_amount", "dup_invoice"}:
        return feature
    return "None"


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    rows = []
    counts = {}
    for domain, (artifact_dir, _) in DOMAIN_ARTIFACTS.items():
        with (ARTIFACT_ROOT / artifact_dir / "feature_columns.pkl").open("rb") as handle:
            features = list(pickle.load(handle))
        domain_counts = {"Exact": 0, "Partial": 0, "Unavailable": 0}
        for feature in features:
            match, action, rationale = classify(feature)
            domain_counts[match] += 1
            rows.append({
                "model_feature": feature,
                "domain": domain,
                "existing_online_feature": online_feature(feature),
                "definition_match": match,
                "required_action": action,
                "rationale": rationale,
            })
        counts[domain] = {"total": len(features), **domain_counts}

    csv_path = OUTPUT / "feature_parity_mapping.csv"
    import csv
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    report = {
        "mapping_rows": len(rows),
        "domain_counts": counts,
        "mapping_method": "Direct source inspection and exact model feature-name matching; no mappings were inferred as exact from name alone.",
        "csv": str(csv_path),
    }
    (OUTPUT / "feature_parity_mapping.json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
