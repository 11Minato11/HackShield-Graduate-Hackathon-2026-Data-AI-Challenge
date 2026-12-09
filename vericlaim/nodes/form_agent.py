"""Node 2a - Form agent (PLAN 7.2). Direct reading of the structured fields of
the claim and of the policy: no AI, confidence 1.0 (0.95 for a policy only
embedded in the claim, which AXA has not confirmed from its own records)."""

from __future__ import annotations

from pathlib import Path

from ..schemas import Claim, Evidence, Policy


def _ref(claim: Claim, pointer: str) -> str:
    name = Path(claim.source_file).name if claim.source_file else "claim.json"
    return f"{name}#{claim.claim_id}{pointer}"


def form_evidences(claim: Claim, policy: Policy | None) -> list[Evidence]:
    ev: list[Evidence] = []
    if claim.incident_date:
        ev.append(Evidence(
            evidence_id="ev-form-incident-date", source_type="form", source_ref=_ref(claim, "/incident/date"),
            claim=f"La date du sinistre declaree est le {claim.incident_date.isoformat()}.",
            confidence=1.0, attributes={"incident_date": claim.incident_date.isoformat()}))
    if claim.incident_type:
        ev.append(Evidence(
            evidence_id="ev-form-incident-type", source_type="form", source_ref=_ref(claim, "/incident/type"),
            claim=f"Le type de sinistre declare est '{claim.incident_type}'.",
            confidence=1.0, attributes={"incident_type": claim.incident_type}))
    if claim.claimed_amount_eur is not None:
        ev.append(Evidence(
            evidence_id="ev-form-amount", source_type="form", source_ref=_ref(claim, "/estimated_amount_eur"),
            claim=f"Le montant reclame est de {claim.claimed_amount_eur:.0f} EUR.",
            confidence=1.0, attributes={"amount_eur": claim.claimed_amount_eur}))

    if policy is None:
        return ev
    conf = 1.0 if policy.source == "policies.json" else 0.95
    ref = f"policies.json#{policy.policy_id}" if policy.source == "policies.json" else _ref(claim, "/policy")
    if policy.effective_from and policy.effective_to:
        ev.append(Evidence(
            evidence_id="ev-policy-period", source_type="contract", source_ref=ref,
            claim=(f"La police {policy.policy_id} est valide du {policy.effective_from.isoformat()} "
                   f"au {policy.effective_to.isoformat()}."),
            confidence=conf, attributes={"effective_from": policy.effective_from.isoformat(),
                                         "effective_to": policy.effective_to.isoformat()}))
    else:
        ev.append(Evidence(
            evidence_id="ev-policy-period", source_type="contract", source_ref=ref,
            claim=f"La periode de validite de la police {policy.policy_id} n'est pas fournie.",
            confidence=0.0, attributes={"effective_from": None, "effective_to": None}))
    ev.append(Evidence(
        evidence_id="ev-policy-coverage", source_type="contract", source_ref=ref,
        claim=f"La police {policy.policy_id} couvre : {', '.join(policy.coverage) or 'aucune garantie'}.",
        confidence=conf, attributes={"coverage": policy.coverage, "product": policy.product}))
    if policy.deductible_eur is not None:
        ev.append(Evidence(
            evidence_id="ev-policy-deductible", source_type="contract", source_ref=ref,
            claim=f"La franchise de la police {policy.policy_id} est de {policy.deductible_eur:.0f} EUR.",
            confidence=conf, attributes={"deductible_eur": policy.deductible_eur}))
    return ev
