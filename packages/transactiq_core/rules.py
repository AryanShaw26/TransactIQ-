from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

REASON_DICTIONARY: dict[str, str] = {
    "R1_duplicate_invoice": "This vendor and invoice number were already paid in the last 30 days.",
    "R2_split_purchase": "Several payments to one vendor just under the approval limit in an hour.",
    "R3_velocity_burst": "Unusually many transactions by one employee in ten minutes.",
    "R4_amount_outlier": "Amount is far above this employee's normal spend.",
    "R5_impossible_travel": "Card used in a different country within two hours.",
    "R6_new_vendor_big_amount": "First payment to this vendor and the amount is unusually large.",
    "R7_off_hours": "Spend at night or at a weekend in a category that is normally weekday.",
    "R8_round_amounts": "Repeated round-number payments in 24 hours.",
}

WEEKDAY_CATEGORIES = {"office", "software", "vendor_invoice", "utilities", "training", "marketing"}


@dataclass
class RuleHit:
    code: str
    detail: str
    weight: float

    def to_reason(self) -> dict[str, Any]:
        return {
            "type": "rule",
            "code": self.code,
            "detail": self.detail,
            "weight": round(self.weight, 4),
        }


class Rule:
    name: str
    code: str

    def __init__(self, weight: float) -> None:
        self.weight = float(weight)

    def check(self, event: dict[str, Any], features: dict[str, float], ctx: dict[str, Any] | None = None) -> RuleHit | None:
        raise NotImplementedError


class DuplicateInvoiceRule(Rule):
    name = "R1"
    code = "R1_duplicate_invoice"

    def check(self, event: dict[str, Any], features: dict[str, float], ctx: dict[str, Any] | None = None) -> RuleHit | None:
        if features.get("dup_invoice", 0.0) >= 1.0:
            return RuleHit(code=self.code, detail=REASON_DICTIONARY[self.code], weight=self.weight)
        return None


class SplitPurchaseRule(Rule):
    name = "R2"
    code = "R2_split_purchase"

    def check(self, event: dict[str, Any], features: dict[str, float], ctx: dict[str, Any] | None = None) -> RuleHit | None:
        ratio = features.get("amt_over_limit_ratio", 0.0)
        near_cnt = features.get("near_limit_cnt_1h", 0.0)
        if near_cnt >= 2 or (0.80 <= ratio < 1.0 and near_cnt >= 1):
            return RuleHit(code=self.code, detail=REASON_DICTIONARY[self.code], weight=self.weight)
        return None


class VelocityBurstRule(Rule):
    name = "R3"
    code = "R3_velocity_burst"

    def check(self, event: dict[str, Any], features: dict[str, float], ctx: dict[str, Any] | None = None) -> RuleHit | None:
        if features.get("cnt_10m", 0.0) >= 5:
            return RuleHit(code=self.code, detail=REASON_DICTIONARY[self.code], weight=self.weight)
        return None


class AmountOutlierRule(Rule):
    name = "R4"
    code = "R4_amount_outlier"

    def check(self, event: dict[str, Any], features: dict[str, float], ctx: dict[str, Any] | None = None) -> RuleHit | None:
        if features.get("amt_z", 0.0) >= 3.5:
            return RuleHit(code=self.code, detail=REASON_DICTIONARY[self.code], weight=self.weight)
        return None


class ImpossibleTravelRule(Rule):
    name = "R5"
    code = "R5_impossible_travel"

    def check(self, event: dict[str, Any], features: dict[str, float], ctx: dict[str, Any] | None = None) -> RuleHit | None:
        hrs = features.get("hours_since_last", -1.0)
        if features.get("country_changed", 0.0) >= 1.0 and 0.0 <= hrs <= 2.0:
            return RuleHit(code=self.code, detail=REASON_DICTIONARY[self.code], weight=self.weight)
        return None


class NewVendorBigAmountRule(Rule):
    name = "R6"
    code = "R6_new_vendor_big_amount"

    def check(self, event: dict[str, Any], features: dict[str, float], ctx: dict[str, Any] | None = None) -> RuleHit | None:
        if features.get("new_vendor", 0.0) < 1.0:
            return None
        amount = float(event.get("amount", 0.0))
        company_p95 = (ctx or {}).get("company_p95")
        if company_p95 is not None and amount >= float(company_p95):
            return RuleHit(code=self.code, detail=REASON_DICTIONARY[self.code], weight=self.weight)
        if company_p95 is None and features.get("amt_over_limit_ratio", 0.0) >= 2.0:
            return RuleHit(code=self.code, detail=REASON_DICTIONARY[self.code], weight=self.weight)
        return None


class OffHoursRule(Rule):
    name = "R7"
    code = "R7_off_hours"

    def check(self, event: dict[str, Any], features: dict[str, float], ctx: dict[str, Any] | None = None) -> RuleHit | None:
        category = str(event.get("category", "")).lower()
        if category not in WEEKDAY_CATEGORIES:
            return None
        hour = features.get("hour_local", 12.0)
        is_weekend = features.get("is_weekend", 0.0) >= 1.0
        if is_weekend or hour < 7.0 or hour >= 22.0:
            return RuleHit(code=self.code, detail=REASON_DICTIONARY[self.code], weight=self.weight)
        return None


class RoundAmountsRule(Rule):
    name = "R8"
    code = "R8_round_amounts"

    def check(self, event: dict[str, Any], features: dict[str, float], ctx: dict[str, Any] | None = None) -> RuleHit | None:
        if features.get("is_round_amount", 0.0) >= 1.0 and features.get("cnt_24h", 0.0) >= 2:
            return RuleHit(code=self.code, detail=REASON_DICTIONARY[self.code], weight=self.weight)
        return None


RULE_CLASSES: dict[str, type[Rule]] = {
    "R1": DuplicateInvoiceRule,
    "R2": SplitPurchaseRule,
    "R3": VelocityBurstRule,
    "R4": AmountOutlierRule,
    "R5": ImpossibleTravelRule,
    "R6": NewVendorBigAmountRule,
    "R7": OffHoursRule,
    "R8": RoundAmountsRule,
}


def load_rules_from_yaml(path: str | Path) -> list[Rule]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    weights = data.get("weights", {}) if isinstance(data, dict) else {}
    return [cls(float(weights.get(name, 0.2))) for name, cls in RULE_CLASSES.items()]
