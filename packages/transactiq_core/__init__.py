from transactiq_core.features import FEATURE_ORDER, build_features, get_company_p95
from transactiq_core.rules import REASON_DICTIONARY, Rule, RuleHit, load_rules_from_yaml
from transactiq_core.scoring import (
    DEFAULT_BLOCK_THRESHOLD,
    DEFAULT_REVIEW_THRESHOLD,
    MODEL_VERSION_RULES_ONLY,
    ScoringResult,
    score_event_rules_only,
)
from transactiq_core.vendor_history import VendorHistory, VendorHistoryStore


def __getattr__(name: str):
    """Load optional ML-backed invoice features only when explicitly requested.

    The API and rules scorer share this package but do not need NumPy, pandas,
    or XGBoost just to import rule scoring primitives.
    """
    if name in {"VendorInvoiceFeatureError", "build_vendor_invoice_features"}:
        from transactiq_core import vendor_invoice_features

        return getattr(vendor_invoice_features, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

__all__ = [
    "DEFAULT_BLOCK_THRESHOLD",
    "DEFAULT_REVIEW_THRESHOLD",
    "FEATURE_ORDER",
    "MODEL_VERSION_RULES_ONLY",
    "REASON_DICTIONARY",
    "Rule",
    "RuleHit",
    "ScoringResult",
    "build_features",
    "VendorHistory",
    "VendorHistoryStore",
    "VendorInvoiceFeatureError",
    "build_vendor_invoice_features",
    "get_company_p95",
    "load_rules_from_yaml",
    "score_event_rules_only",
]
