import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAPPING = ROOT / "docs" / "results" / "feature_parity_mapping.csv"
OUTPUT = ROOT / "docs" / "results"


def data_type(feature: str) -> str:
    if feature.startswith(("currency_", "category_", "merchant_country_", "home_country_")):
        return "categorical"
    if feature.endswith(("_flag", "_mismatch", "_authorized", "_change", "_weekend", "_hours")):
        return "boolean"
    if "country" in feature or "amount" in feature or "count" in feature or "sum" in feature or "ratio" in feature or "speed" in feature or "distance" in feature or "age" in feature or "limit" in feature or "quantity" in feature or "price" in feature or "velocity" in feature or "hour" in feature or "month" in feature or "weekday" in feature:
        return "numeric"
    return "numeric"


def offline_definition(feature: str, domain: str) -> str:
    if feature == "amount":
        return "The event amount after the dataset generator parsed the raw event amount as float; no post-event correction."
    if feature in {"hour", "weekday", "month", "is_weekend", "is_off_hours"}:
        return {
            "hour": "Hour component of event_timestamp.",
            "weekday": "Weekday component of event_timestamp (Python weekday, Monday=0).",
            "month": "Month component of event_timestamp.",
            "is_weekend": "1 if event_timestamp weekday is Saturday or Sunday; otherwise 0.",
            "is_off_hours": "1 if hour < 6 or hour >= 22; otherwise 0.",
        }[feature]
    if feature.startswith("employee_prior_"):
        suffix = feature[len("employee_prior_"):]
        if suffix == "count":
            return "Count of prior employee-owned events before the current event."
        if suffix == "avg_amount":
            return "Sum of prior employee event amounts divided by prior employee event count; null when count is zero."
        if suffix == "max_amount":
            return "Maximum prior employee event amount; null when count is zero."
        label, kind = suffix.rsplit("_", 1)
        return f"Number of prior employee events in the {label} window before event_timestamp; sum of their amounts for *_sum." if kind == "count" else f"Sum of prior employee event amounts in the {label} window before event_timestamp."
    if feature.startswith("vendor_prior_"):
        suffix = feature[len("vendor_prior_"):]
        if suffix == "count":
            return "Count of prior vendor events for the same company before the current event."
        if suffix == "avg_amount":
            return "Sum of prior same-company/vendor event amounts divided by prior vendor event count; null when count is zero."
        if suffix == "max_amount":
            return "Maximum prior same-company/vendor event amount; null when count is zero."
        if suffix == "distinct_employees":
            return "Distinct employees seen for the same company/vendor before the current event."
        label, kind = suffix.rsplit("_", 1)
        return f"Number of prior same-company/vendor events in the {label} window before event_timestamp; *_sum is their amount sum."
    if feature.startswith("employee_vendor_prior_"):
        suffix = feature[len("employee_vendor_prior_"):]
        if suffix == "count":
            return "Count of prior events sharing both employee and vendor, plus company isolation, before the current event."
        if suffix == "avg_amount":
            return "Prior employee-vendor pair amount mean; null when count is zero."
        if suffix == "max_amount":
            return "Prior employee-vendor pair maximum amount; null when count is zero."
        label, kind = suffix.rsplit("_", 1)
        return f"Prior employee-vendor pair event count in the {label} window; *_sum is that window's amount sum."
    if feature.startswith("card_prior_"):
        suffix = feature[len("card_prior_"):]
        if suffix == "count":
            return "Count of prior events for the same card before the current event."
        if suffix == "avg_amount":
            return "Prior card amount mean; null when count is zero."
        if suffix == "max_amount":
            return "Prior card maximum amount; null when count is zero."
        label, kind = suffix.rsplit("_", 1)
        return f"Prior card event count in the {label} window; *_sum is the amount sum."
    if feature in {"prior_pair_count", "prior_pair_avg_amount", "prior_pair_max_amount", "prior_30d_count", "prior_30d_sum"}:
        if feature == "prior_pair_count":
            return "Count of prior events sharing employee and vendor in the pair state."
        if feature == "prior_pair_avg_amount":
            return "Prior employee-vendor pair amount mean; null when count is zero."
        if feature == "prior_pair_max_amount":
            return "Prior employee-vendor pair maximum amount; null when count is zero."
        if feature == "prior_30d_count":
            return "Count of prior employee-vendor pair events in the 30-day window before event_timestamp."
        return "Sum of prior employee-vendor pair amounts in the 30-day window before event_timestamp."
    if feature == "amount_vs_employee_prior_avg":
        return "current amount divided by prior employee amount mean; null when no prior employee history or mean is not positive."
    if feature == "amount_vs_vendor_prior_avg":
        return "current amount divided by prior same-company/vendor amount mean; null when no prior vendor history or mean is not positive."
    if feature == "card_limit":
        return "Card-level approved spending limit supplied for the event."
    if feature == "approval_limit":
        return "Employee/card approval limit supplied for the event."
    if feature == "amount_to_card_limit":
        return "Current amount divided by card_limit; null if card_limit is absent or zero."
    if feature == "amount_to_approval_limit":
        return "Current amount divided by approval limit; null if approval limit is absent or zero."
    if feature == "approval_limit_before":
        return "Approval limit value recorded before scoring; no post-event policy change is included."
    if feature == "cardholder_mismatch":
        return "1 if the transaction employee/cardholder relationship does not match; otherwise 0."
    if feature == "vendor_authorized":
        return "1 if the vendor is authorized for the card/company; otherwise 0."
    if feature.startswith("employee_velocity_"):
        window = feature.rsplit("_", 1)[1]
        return f"Count of prior employee events in the {window} window before event_timestamp."
    if feature.startswith("card_velocity_"):
        window = feature.rsplit("_", 1)[1]
        return f"Count of prior card events in the {window} window before event_timestamp."
    if feature == "vendor_velocity_24h":
        return "Count of prior same-company/vendor events in the 24-hour window before event_timestamp."
    if feature == "vendor_onboarding_age_days":
        return "Maximum(0, event_timestamp - vendor_onboarding_date) in days."
    if feature == "home_to_merchant_distance_km":
        return "Haversine distance between home country coordinates and merchant country coordinates, rounded to 2 decimals; null if source is unknown."
    if feature == "prior_location_distance_km":
        return "Haversine distance between the prior employee card country and current merchant country; null before prior card location exists."
    if feature == "hours_since_prior_employee_card_event":
        return "Hours between prior employee card event timestamp and current event timestamp; rounded to 3 decimals."
    if feature == "implied_travel_speed_kmh":
        return "prior_location_distance_km divided by positive hours_since_prior_employee_card_event; null when not computable."
    if feature == "impossible_travel_speed_flag":
        return "1 if implied travel speed is > 900 km/h; otherwise 0."
    if feature == "expense_item_count":
        return "Number of item rows attached to the expense claim."
    if feature == "duplicate_receipt_count":
        return "Count of prior employee occurrences of each receipt reference in the expense claim."
    if feature == "claimed_amount_per_item":
        return "Claim amount divided by expense_item_count; null when item_count is zero or absent."
    if feature == "employee_claim_velocity_30d":
        return "Count of prior employee expense claims in the 30-day window."
    if feature == "duplicate_invoice_prior_count":
        return "Count of prior invoices for the same company/vendor/invoice number before the current event."
    if feature == "invoice_item_count":
        return "Count of invoice line items in the current invoice."
    if feature == "invoice_total_quantity":
        return "Sum of quantities across current invoice line items."
    if feature == "invoice_mean_unit_price":
        return "Mean unit price across current invoice line items; null if none."
    if feature == "vendor_prior_mean_unit_price":
        return "Mean of all prior unit prices for the same company/vendor; 0 count produces null."
    if feature == "invoice_unit_price_deviation_ratio":
        return "invoice_mean_unit_price divided by vendor_prior_mean_unit_price; null if either mean is absent or vendor mean <= 0."
    if feature == "invoice_amount_vs_vendor_prior_avg":
        return "Invoice amount divided by prior same-company/vendor amount mean; null if unavailable."
    if feature == "vendor_invoice_velocity_30d":
        return "Count of prior same-company/vendor invoices in the 30-day window."
    if feature == "payment_velocity_24h":
        return "Count of prior employee payment events in the 24-hour window."
    if feature == "payment_velocity_7d":
        return "Count of prior employee payment events in the 7-day window."
    if feature == "duplicate_payment_reference_count":
        return "Count of prior payment references matching company, beneficiary, reference type, reference ID, and rounded amount."
    if feature == "beneficiary_change":
        return "1 if the employee's prior beneficiary differs from the current beneficiary; otherwise 0."
    if feature == "beneficiary_authorized":
        return "1 if beneficiary is authorized for the employee/company; otherwise 0."
    if feature == "payment_to_invoice_ratio":
        return "Payment amount divided by referenced invoice total; null if invoice total is absent or zero."
    if feature == "invoice_outstanding_before":
        return "max(0, referenced invoice total - amount already paid before this event)."
    if feature == "amount_to_outstanding_ratio":
        return "Payment amount divided by invoice outstanding before payment; null if invoice or outstanding denominator is unavailable."
    if feature == "beneficiary_prior_count":
        return "Count of prior payments to the same beneficiary/vendor key."
    if feature == "beneficiary_prior_avg_amount":
        return "Mean amount of prior payments to the same beneficiary/vendor key; null when count is zero."
    if feature.startswith("currency_"):
        return "One-hot indicator for raw currency equal to the suffix; missing currency produces currency_nan."
    if feature.startswith("category_"):
        return "One-hot indicator for raw category equal to the suffix; missing category produces category_nan."
    if feature.startswith("merchant_country_"):
        return "One-hot indicator for merchant_country equal to the suffix; missing/unknown produces merchant_country_nan."
    if feature.startswith("home_country_"):
        return "One-hot indicator for home_country equal to the suffix; missing/unknown produces home_country_nan."
    return "Offline definition is not directly stated in the locally available feature contract and requires verification against the dataset generation source."


def offline_source(feature: str, domain: str) -> str:
    if feature in {"amount", "hour", "weekday", "month", "is_weekend", "is_off_hours"}:
        return "Unified event or domain feature row: amount/event_timestamp."
    if feature.startswith("employee_"):
        return "Domain event stream: company_id, employee_id, event_timestamp, amount."
    if feature.startswith("vendor_") or "vendor" in feature:
        return "Domain event stream: company_id, vendor_id, event_timestamp, amount, plus domain-specific vendor master/onboarding fields."
    if feature.startswith("card_") or "card" in feature:
        return "Raw card transaction entities: card_id, employee_id, merchant/home countries, card limit, approval limit, authorization, vendor authorization."
    if "invoice" in feature:
        return "Vendor invoice and payment entities: invoice number, vendor, invoice lines, totals, paid amounts, and invoice timestamps."
    if "beneficiary" in feature or "payment" in feature:
        return "Payment entities: employee_id, beneficiary_id, reference type/ID, amount, status, and beneficiary authorization."
    if "expense" in feature or "receipt" in feature or "claimed_" in feature:
        return "Expense claim and expense-item entities: employee_id, item_count, line items, receipt references."
    if feature.startswith(("currency_", "category_", "merchant_country_", "home_country_")):
        return "Raw domain row categorical column."
    if "location" in feature or "distance" in feature or "travel" in feature or "speed" in feature or "geography" in feature:
        return "Raw card event merchant_country, employee home_country, prior employee card location and timestamps."
    if "_prior_" in feature or feature.startswith("prior_") or "amount_vs_" in feature:
        return "Ordered domain events: company_id, employee_id, vendor_id, card_id where applicable, event_timestamp, amount."
    return "Domain feature-generation entities and event rows."


def mapping_details(feature: str, domain: str, status: str) -> tuple[str, str, str, str, str, str]:
    if status == "EXACT":
        if feature == "amount":
            return "Ingest amount / transaction amount", "No positive amount revalidation mismatch identified.", "None", "None", "occurred_at-independent numeric source", "Compare ingest amount and dataset amount at 0.01 tolerance."
        return "occurred_at timestamp", "Timezone semantics must match for hour/weekend/off-hours.", "None", "None", "Event-time; no history", "Compare timestamp-derived values for UTC and tenant timezone."

    if status == "PARTIAL":
        if "currency_nan" in feature or "category_nan" in feature:
            return "Pandas get_dummies raw categorical column", "Training vocabulary and missing-category sentinel are known only from training data.", "Store the fitted training dummy vocabulary; add missing dummy fields as 0/1.", "None", "No history", "Offline/online one-hot compare on identical raw values and NaN."
        if feature.startswith("employee_prior_") or feature.startswith("employee_vendor_prior_") or feature.startswith("vendor_prior_") or feature.startswith("prior_pair") or feature.startswith("prior_30d") or "amount_vs_" in feature or "velocity" in feature or "vendor_prior_distinct" in feature:
            return "Redis historical zsets/hash state plus transaction payload", "Redis state is not reconstructed with Postgres on replay and no exact cross-domain train semantics is proven.", "Tenant-prefixed zsets, hashes and possibly materialized pair state", "PostgreSQL fallback/replay source for state recovery", "Strictly timestamp before current event; same-timestamp peers excluded", "Replay offline ordered event stream and compare exact counts/sums/means at tolerance."
        return "Existing Redis/API/database source", "Equivalent state or source fields are not proven.", "Domain-specific Redis state", "Durable relational fallback if required", "Occurred-time window", "Pairwise offline/online replay test."

    if "currency_" in feature or "category_" in feature or "merchant_country_" in feature or "home_country_" in feature:
        return "Not currently available or only raw currency/category/country source is partially available", "The exact dummy vocabulary and source fields are not guaranteed.", "Categorical encoder vocabulary", "Lookups/master records only if country/category is authoritative", "No history", "Encode against persisted training vocabulary and compare dummy vectors."

    if "card" in feature or "merchant" in feature or "home" in feature or "approval" in feature or "limit" in feature or "travel" in feature or "distance" in feature or "speed" in feature or "location" in feature:
        return "Not in current TransactionEventIn or Transaction DB model", "No card master, cardholder mapping, limit, geography or authorization data.", "Card zset/hash state; card history and prior geo state", "New card, cardholder and policy tables", "Current event and prior card transactions strictly before occurred_at", "Offline card event replay against database/Redis snapshot."

    if "invoice" in feature or "vendor_onboarding" in feature:
        return "Not in current TransactionEventIn or Transaction DB model", "No invoice master, line-item, outstanding or onboarding data.", "Invoice duplicate, vendor unit-price and 30d velocity state", "Authoritative invoice/vendor masters and line-item tables", "Occurred-time strict cutoff; same-timestamp peers excluded", "Reconcile line items, paid amounts and vendor history."

    if "payment" in feature or "beneficiary" in feature or "duplicate_payment" in feature:
        return "Not in current TransactionEventIn or Transaction DB model", "No payment beneficiary, authorization or reference invoice data.", "Payment zsets, reference counters, beneficiary relationship state", "Payment, beneficiary and invoice settlement tables", "Occurred-time strict cutoff; same-timestamp peers excluded", "Replay payment events and compare duplicate/reference/outstanding calculations."

    if "expense" in feature or "receipt" in feature or "claimed_" in feature:
        return "Not in current TransactionEventIn or Transaction DB model", "No expense item or receipt reference data.", "Employee claim 30d state and receipt counters", "Expense claim/item/receipt tables", "Occurred-time strict cutoff; same-timestamp peers excluded", "Reconcile claim items and receipt references against ordered offline events."

    return "Not currently represented in the ingest/scorer/DB contract", "Source entity or field is absent.", "Domain-specific historical state only if reconstruction is safe", "Relational source or durable entity required", "Occurred-time strict cutoff", "Add a deterministic parity fixture comparing offline and online values."


def required_fields(feature: str, domain: str) -> str:
    common = "company_id, employee_id, vendor_id, amount, occurred_at"
    if feature in {"amount", "hour", "weekday", "month", "is_weekend", "is_off_hours"}:
        return "amount, occurred_at" if feature == "amount" else "occurred_at"
    if "_prior_" in feature or feature.startswith("prior_") or "amount_vs_" in feature or "velocity" in feature:
        return common + ", event_id, currency/category if categorical"
    if feature.startswith(("currency_", "category_", "merchant_country_", "home_country_")):
        return feature.split("_", 1)[0]
    if "card" in feature or "merchant" in feature or "home" in feature or "travel" in feature or "distance" in feature or "speed" in feature or "location" in feature or "limit" in feature:
        return common + ", card_id, cardholder employee, card_limit, approval_limit, merchant_country, home_country, vendor_authorized"
    if "invoice" in feature or "vendor_onboarding" in feature:
        return common + ", invoice_number, vendor_onboarding_date, invoice line items, quantity, unit price, invoice total, paid amount"
    if "payment" in feature or "beneficiary" in feature or "duplicate_payment" in feature:
        return common + ", beneficiary_id, payment reference type/id, beneficiary_authorized, invoice reference/total"
    if "expense" in feature or "receipt" in feature or "claimed_" in feature:
        return common + ", item_count, expense line items, receipt references"
    return common


def missing_info(feature: str, status: str) -> str:
    if status == "EXACT":
        if feature == "amount":
            return "None identified for amount value; timezone not applicable."
        return "Tenant timezone definition must be fixed and consistently applied."
    if status == "PARTIAL":
        if "currency_nan" in feature or "category_nan" in feature:
            return "Training categorical vocabulary and exact handling of missing/unknown categories."
        return "PostgreSQL recovery source, exact state domain, stale-state policy and state snapshot at same timestamp."
    if "card" in feature or "merchant" in feature or "home" in feature or "limit" in feature or "travel" in feature or "distance" in feature or "speed" in feature or "location" in feature:
        return "Card master, cardholder relationship, policy limits, authorization and geography source fields."
    if "invoice" in feature or "vendor_onboarding" in feature:
        return "Invoice master/lines, vendor onboarding date, invoice totals and settlement state."
    if "payment" in feature or "beneficiary" in feature:
        return "Payment master, beneficiary ID/authorization, reference fields and invoice settlement history."
    if "expense" in feature or "receipt" in feature or "claimed_" in feature:
        return "Expense line items and receipt references in the ingestion contract/database."
    return "Authoritative source entity or field absent from the current API/DB/Redis contract."


def redis_requirement(feature: str, status: str) -> str:
    if status == "EXACT":
        return "None."
    if "employee_prior_" in feature or feature.startswith("employee_velocity"):
        return "Tenant/employee hash plus 1h/24h/7d/30d zset; strict upper bound and pruning."
    if "vendor_prior_" in feature or "vendor_velocity" in feature or "vendor_prior_distinct" in feature:
        return "Tenant/vendor zset/hash, distinct employee set, 1h/24h/7d/30d counters and mean/max."
    if "employee_vendor_" in feature or "prior_pair" in feature or feature.startswith("prior_30d"):
        return "Tenant/employee/vendor pair zset/hash for count, mean, max and rolling sums."
    if "_nan" in feature:
        return "No historical state; cache training dummy vocabulary if needed."
    if "card_" in feature or "card_velocity" in feature:
        return "Tenant/card zset/hash and prior card location; TTL 30d minimum plus durable PostgreSQL recovery."
    if "receipt" in feature or "expense" in feature:
        return "Tenant/employee 30d claim zset and receipt reference counter."
    if "invoice" in feature or "vendor_onboarding" in feature:
        return "Tenant/vendor invoice zset, duplicate invoice key, unit-price state and onboarding age lookup."
    if "payment" in feature or "beneficiary" in feature or "duplicate_payment" in feature:
        return "Tenant/employee 24h/7d zsets, payment reference counters, beneficiary change state and invoice-paid state."
    if "country" in feature or "distance" in feature or "speed" in feature or "travel" in feature or "location" in feature:
        return "Tenant/employee prior geo hash; no peer update."
    return "No current safe Redis requirement; identify durable source first."


def postgres_requirement(feature: str, status: str) -> str:
    if status == "EXACT":
        return "No additional table; transaction or ingestion payload is sufficient."
    if "_prior_" in feature or "prior_" in feature or "amount_vs_" in feature or "velocity" in feature:
        return "Optional durable event fallback/indexed transaction history; no schema change needed if transactions retain occurred_at and IDs."
    if "card" in feature or "merchant" in feature or "home" in feature or "approval" in feature or "limit" in feature or "travel" in feature or "distance" in feature or "speed" in feature or "location" in feature:
        return "Required new card, cardholder, card-policy and geography relationship records."
    if "invoice" in feature or "vendor_onboarding" in feature:
        return "Required vendor onboarding and invoice/header/line-item/payment tables."
    if "payment" in feature or "beneficiary" in feature:
        return "Required payment, beneficiary, payment reference and invoice settlement tables."
    if "expense" in feature or "receipt" in feature or "claimed_" in feature:
        return "Required expense claim, item and receipt-reference tables."
    if "_nan" in feature:
        return "No durable table change; persist categorical vocabulary/configuration."
    return "Use existing transaction table only if source field exists; otherwise a minimum new relational entity is required."


def tenant_requirement(feature: str) -> str:
    return "Every lookup and key must include trusted company_id/API-key tenant; employee, vendor, card, pair and beneficiary IDs remain tenant-scoped."


def temporal_requirement(feature: str, status: str) -> str:
    if feature in {"amount", "hour", "weekday", "month", "is_weekend", "is_off_hours"}:
        return "No historical window; use occurred_at of the current event. Replay does not alter result."
    if "_nan" in feature or "_CAD" in feature or "_EUR" in feature or "_GBP" in feature or "_INR" in feature or "_USD" in feature or "category_" in feature or "merchant_country_" in feature or "home_country_" in feature:
        return "No history; encode current raw value against training vocabulary."
    return "Use transaction occurred_at, strictly earlier than the current event. Exclude same-timestamp peers unless the exact offline definition proves otherwise. Do not use ingestion/scoring completion time or future rows."


def verification(feature: str, status: str) -> str:
    base = "Create identical offline/online fixtures and compare with a documented tolerance."
    if status == "EXACT":
        if feature == "amount":
            return "Assert Decimal/float conversion and 0.01 numeric equality for the same event."
        return "Assert timezone-derived value equality across UTC and tenant-zone fixtures."
    if status == "PARTIAL":
        return base + " Replay ordered events with same-timestamp groups; verify tenant separation, replay idempotency and Redis recovery."
    return base + " First prove the source entity exists and reconcile it to dataset values before equivalence testing."


def calculation(feature: str) -> str:
    if feature in {"amount", "hour", "weekday", "month", "is_weekend", "is_off_hours"}:
        return offline_definition(feature, "")
    if "_nan" in feature:
        suffix = feature.rsplit("_", 1)[0].replace("_", "_")
        return "pandas.get_dummies with dummy_na=True: emit 1 for the raw missing-category dummy and 0 otherwise."
    if feature.startswith("currency_") or feature.startswith("category_") or feature.startswith("merchant_country_") or feature.startswith("home_country_"):
        return "Emit 1 when raw categorical value equals the suffix, otherwise 0; unknown training categories require the saved vocabulary."
    return offline_definition(feature, "")


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    audit = []
    with MAPPING.open("r", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            feature = row["model_feature"]
            domain = row["domain"]
            status = row["definition_match"].upper()
            current = row["existing_online_feature"]
            if current == "None":
                current = "No verified current mapping"
            audit.append({
                "Domain": domain,
                "Feature Name": feature,
                "Data Type": data_type(feature),
                "Offline Definition": offline_definition(feature, domain),
                "Offline Source": offline_source(feature, domain),
                "Current Online Mapping": current,
                "Mapping Status": status,
                "Required Source Fields": required_fields(feature, domain),
                "Missing Information": missing_info(feature, status),
                "Redis Requirement": redis_requirement(feature, status),
                "PostgreSQL Requirement": postgres_requirement(feature, status),
                "Calculation Logic": calculation(feature),
                "Temporal Requirement": temporal_requirement(feature, status),
                "Tenant Requirement": tenant_requirement(feature),
                "Verification Method": verification(feature, status),
            })

    fieldnames = list(audit[0])
    csv_path = OUTPUT / "experiment6c_complete_feature_audit.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(audit)

    counts = {}
    for domain in ("card", "expense", "payment", "invoice"):
        rows = [row for row in audit if row["Domain"] == domain]
        counts[domain] = {
            "total": len(rows),
            "EXACT": sum(row["Mapping Status"] == "EXACT" for row in rows),
            "PARTIAL": sum(row["Mapping Status"] == "PARTIAL" for row in rows),
            "UNAVAILABLE": sum(row["Mapping Status"] == "UNAVAILABLE" for row in rows),
        }

    json_path = OUTPUT / "experiment6c_complete_feature_audit.json"
    json_path.write_text(json.dumps({
        "total_features": len(audit),
        "domain_counts": counts,
        "mapping_basis": "Derived only from the saved 234-feature list, existing source code, Pydantic/PostgreSQL contracts and custom-dataset domain feature engine.",
        "stage_status": "BLOCKED",
        "features": audit,
    }, indent=2), encoding="utf-8")

    print(json.dumps({"total_features": len(audit), "domain_counts": counts, "csv": str(csv_path), "json": str(json_path)}, indent=2))


if __name__ == "__main__":
    main()
