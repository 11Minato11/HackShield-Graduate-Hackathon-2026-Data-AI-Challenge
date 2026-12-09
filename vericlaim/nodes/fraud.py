"""Node 3b - Explainable fraud-risk score (PLAN 7.7).

score = min(1, sum of the weights of the triggered signals). Every signal
keeps its weight, the evidence it is based on and a plain explanation.
Wording: always "signal de risque", never "fraude averee". A signal is not
proof (C-04); a high score only routes the claim to a human investigator.
"""

from __future__ import annotations

from .. import config
from ..schemas import ConsistencyBlock, EvidenceStore, FraudBlock, FraudSignal

RULE_TO_SIGNAL = {
    "R1": "amount_mismatch",
    "R2": "estimate_before_incident",
    "R4": "type_mismatch",
    "R5": "zone_mismatch",
    "R6": "severity_amount_mismatch",
    "R7": "photo_shows_no_damage",
}


def score(store: EvidenceStore, consistency: ConsistencyBlock) -> FraudBlock:
    signals: list[FraudSignal] = []
    for issue in consistency.details:
        name = RULE_TO_SIGNAL.get(issue.rule)
        if name:
            signals.append(FraudSignal(name=name, weight=config.FRAUD_WEIGHTS[name],
                                       evidence_ids=issue.evidence_ids, explanation=issue.explanation))

    desc = store.get("ev-form-description")
    if desc and desc.attributes.get("vague") is True:
        signals.append(FraudSignal(
            name="vague_narrative", weight=config.FRAUD_WEIGHTS["vague_narrative"],
            evidence_ids=["ev-form-description"],
            explanation=f"Recit vague ou non confirme (probabilite {desc.attributes.get('vague_prob', 0):.2f})."))

    total = round(min(1.0, sum(s.weight for s in signals)), 3)
    return FraudBlock(score=total,
                      signals=[f"Signal de risque '{s.name}' (+{s.weight:.2f}) : {s.explanation}" for s in signals],
                      details=signals)


def risk_level(score_value: float) -> str:
    if score_value < config.FRAUD_RISK_BANDS["low"]:
        return "low"
    if score_value < config.FRAUD_RISK_BANDS["medium"]:
        return "medium"
    return "high"
