import math
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Mapping
from zoneinfo import ZoneInfo

from ml.contracts.vendor_invoice import (
    CATEGORY_VOCABULARY,
    CURRENCY_VOCABULARY,
    CONTRACT_VERSION,
    FEATURE_NAMES,
    VendorInvoiceContractError,
)
from transactiq_core.vendor_history import VendorHistory


class VendorInvoiceFeatureError(ValueError):
    pass


def _parse_timestamp(raw: str | datetime) -> datetime:
    if isinstance(raw, datetime):
        parsed = raw
    else:
        parsed = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def resolve_tenant_timezone(timezone_name: str | None) -> ZoneInfo:
    if timezone_name is None or not str(timezone_name).strip():
        raise VendorInvoiceFeatureError(
            "tenant timezone is unavailable; refusing Vendor Invoice inference"
        )
    try:
        return ZoneInfo(str(timezone_name))
    except Exception as exc:
        raise VendorInvoiceFeatureError(
            f"invalid tenant timezone: {timezone_name}"
        ) from exc


def build_vendor_invoice_features(
    event: Mapping[str, Any],
    history: VendorHistory,
    *,
    timezone_name: str | None,
) -> dict[str, Any]:
    required = (
        "txn_id",
        "company_id",
        "vendor_id",
        "amount",
        "occurred_at",
    )
    missing = [name for name in required if event.get(name) is None]
    if missing:
        raise VendorInvoiceFeatureError(
            "missing required Vendor Invoice fields: " + ", ".join(missing)
        )

    try:
        amount = float(event["amount"])
    except (TypeError, ValueError):
        raise VendorInvoiceFeatureError("amount must be numeric")
    if not math.isfinite(amount) or amount <= 0:
        raise VendorInvoiceFeatureError("amount must be a positive finite number")

    occurred = _parse_timestamp(event["occurred_at"])
    local = occurred.astimezone(resolve_tenant_timezone(timezone_name))
    hour = int(local.hour)
    weekday = int(local.weekday())
    month = int(local.month)
    is_weekend = int(weekday >= 5)
    is_off_hours = int(hour < 6 or hour >= 22)

    line_items = event.get("invoice_line_items")
    if line_items is None:
        raise VendorInvoiceFeatureError(
            "invoice_line_items are required for Vendor Invoice inference"
        )
    if not isinstance(line_items, list):
        raise VendorInvoiceFeatureError("invoice_line_items must be a list")
    if not line_items:
        raise VendorInvoiceFeatureError(
            "invoice_line_items must contain at least one line item"
        )

    quantities: list[float] = []
    unit_prices: list[float] = []
    for item in line_items:
        if not isinstance(item, Mapping):
            raise VendorInvoiceFeatureError("invoice line item must be an object")
        try:
            quantity = float(item["quantity"])
            unit_price = float(item["unit_price"])
            line_total = float(item["line_total"])
        except (KeyError, TypeError, ValueError):
            raise VendorInvoiceFeatureError("invoice line item contains invalid numeric values")
        if quantity <= 0 or unit_price <= 0 or line_total <= 0:
            raise VendorInvoiceFeatureError(
                "invoice line quantity, unit price and line total must be positive"
            )
        if not all(math.isfinite(value) for value in (quantity, unit_price, line_total)):
            raise VendorInvoiceFeatureError("invoice line item values must be finite")
        if abs(line_total - quantity * unit_price) > 0.01:
            raise VendorInvoiceFeatureError("invoice line total arithmetic mismatch")
        quantities.append(quantity)
        unit_prices.append(unit_price)

    invoice_total_quantity = sum(quantities)
    if not float(invoice_total_quantity).is_integer():
        raise VendorInvoiceFeatureError(
            "invoice_total_quantity must be an integer-valued sum"
        )
    invoice_total_quantity = int(invoice_total_quantity)
    invoice_item_count = len(line_items)
    if unit_prices:
        invoice_mean_unit_price_raw = sum(unit_prices) / len(unit_prices)
        invoice_mean_unit_price: float | None = round(
            invoice_mean_unit_price_raw,
            2,
        )
    else:
        invoice_mean_unit_price_raw = None
        invoice_mean_unit_price = None

    vendor_prior_mean_unit_price_raw = (
        history.unit_price_mean
        if history.unit_price_count and history.unit_price_mean is not None
        else None
    )
    if vendor_prior_mean_unit_price_raw is not None:
        vendor_prior_mean_unit_price = round(
            vendor_prior_mean_unit_price_raw,
            2,
        )
    else:
        vendor_prior_mean_unit_price = None
    if (
        invoice_mean_unit_price_raw is not None
        and vendor_prior_mean_unit_price_raw is not None
        and vendor_prior_mean_unit_price_raw > 0
    ):
        invoice_unit_price_deviation_ratio = round(
            invoice_mean_unit_price_raw / vendor_prior_mean_unit_price_raw,
            4,
        )
    else:
        invoice_unit_price_deviation_ratio = None

    amount_vs_vendor_prior_avg = (
        round(amount / history.prior_mean, 4)
        if history.prior_count and history.prior_mean and history.prior_mean > 0
        else None
    )
    invoice_amount_vs_vendor_prior_avg = amount_vs_vendor_prior_avg

    raw_currency = event.get("currency")
    raw_category = event.get("category")
    if raw_currency is not None:
        currency = str(raw_currency).upper()
        if currency not in CURRENCY_VOCABULARY:
            raise VendorInvoiceFeatureError(f"unsupported currency: {currency}")
    else:
        currency = None
    if raw_category is not None:
        category = str(raw_category).lower()
        if category not in CATEGORY_VOCABULARY:
            raise VendorInvoiceFeatureError(f"unsupported category: {category}")
    else:
        category = None

    features: dict[str, Any] = {
        "amount": amount,
        "hour": hour,
        "weekday": weekday,
        "month": month,
        "is_weekend": is_weekend,
        "is_off_hours": is_off_hours,
        "vendor_prior_count": history.prior_count,
        "vendor_prior_avg_amount": (
            round(history.prior_mean, 2)
            if history.prior_mean is not None
            else None
        ),
        "vendor_prior_max_amount": history.prior_max,
        "vendor_prior_1h_count": history.count_1h,
        "vendor_prior_1h_sum": history.sum_1h,
        "vendor_prior_24h_count": history.count_24h,
        "vendor_prior_24h_sum": history.sum_24h,
        "vendor_prior_7d_count": history.count_7d,
        "vendor_prior_7d_sum": history.sum_7d,
        "vendor_prior_30d_count": history.count_30d,
        "vendor_prior_30d_sum": history.sum_30d,
        "vendor_prior_distinct_employees": history.distinct_employees,
        "amount_vs_vendor_prior_avg": amount_vs_vendor_prior_avg,
        "duplicate_invoice_prior_count": history.duplicate_invoice_count,
        "vendor_onboarding_age_days": history.onboarding_age_days,
        "invoice_item_count": invoice_item_count,
        "invoice_total_quantity": invoice_total_quantity,
        "invoice_mean_unit_price": invoice_mean_unit_price,
        "vendor_prior_mean_unit_price": vendor_prior_mean_unit_price,
        "invoice_unit_price_deviation_ratio": invoice_unit_price_deviation_ratio,
        "invoice_amount_vs_vendor_prior_avg": invoice_amount_vs_vendor_prior_avg,
        "vendor_invoice_velocity_30d": history.count_30d,
        "currency_CAD": int(currency == "CAD"),
        "currency_EUR": int(currency == "EUR"),
        "currency_GBP": int(currency == "GBP"),
        "currency_INR": int(currency == "INR"),
        "currency_USD": int(currency == "USD"),
        "currency_nan": int(currency is None),
        "category_vendor_invoice": int(category == "vendor_invoice"),
        "category_nan": int(category is None),
    }

    if list(features.keys()) != FEATURE_NAMES:
        raise VendorInvoiceFeatureError(
            "feature names do not match vendor-invoice-1.0 contract"
        )
    if len(features) != 36:
        raise VendorInvoiceFeatureError(
            f"expected 36 features, generated {len(features)}"
        )
    return {name: features[name] for name in FEATURE_NAMES}
