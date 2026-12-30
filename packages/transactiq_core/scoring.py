from dataclasses import dataclass
from typing import Any

from transactiq_core.rules import Rule

MODEL_VERSION_RULES_ONLY = "rules-only"
DEFAULT_REVIEW_THRESHOLD = 0.45
DEFAULT_BLOCK_THRESHOLD = 0.80


@dataclass
class ScoringResult:
    decision: str
    risk_score: float
    rule_score: float
    ml_score: None
    model_version: str
    reasons: list[dict[str, Any]]
    score_revision: int = 1


def score_event_rules_only(
    event: dict[str, Any],
    features: dict[str, float],
    rules: list[Rule],
    *,
    review_threshold: float = DEFAULT_REVIEW_THRESHOLD,
    block_threshold: float = DEFAULT_BLOCK_THRESHOLD,
    company_p95: float | None = None,
) -> ScoringResult:
    if not (0.0 < float(review_threshold) < float(block_threshold) <= 1.0):
        raise ValueError(
            f"Invalid thresholds: review={review_threshold}, block={block_threshold} "
            "(expected 0 < review < block <= 1)"
        )
    hits = []
    ctx = {"company_p95": company_p95}
    r1_hit = False

    for rule in rules:
        hit = rule.check(event, features, ctx)
        if hit is not None:
            hits.append(hit)
            if hit.code == "R1_duplicate_invoice":
                r1_hit = True

    raw_sum = sum(h.weight for h in hits)
    rule_score = round(min(1.0, max(0.0, raw_sum)), 4)
    if r1_hit and rule_score < 0.80:
        rule_score = 0.80

    risk_score = rule_score

    if risk_score >= block_threshold:
        decision = "BLOCK"
    elif risk_score >= review_threshold:
        decision = "REVIEW"
    else:
        decision = "APPROVE"

    return ScoringResult(
        decision=decision,
        risk_score=risk_score,
        rule_score=rule_score,
        ml_score=None,
        model_version=MODEL_VERSION_RULES_ONLY,
        reasons=[h.to_reason() for h in hits],
        score_revision=1,
    )
