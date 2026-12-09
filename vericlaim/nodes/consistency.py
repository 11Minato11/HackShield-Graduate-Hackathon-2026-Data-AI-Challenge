"""Node 3a - Consistency auditor (PLAN 7.6). Compares the pieces with each
other, reading only the EvidenceStore. Pure rules, no AI.

Rule of thumb: a value "unknown" (or a low-confidence evidence) never
creates an inconsistency, it can only lower confidence.

R1 amount      claimed vs estimate, > 10 %                         strong
R2 chronology  estimate dated before the incident                   strong
R4 type        declared type vs type described in the text          medium
R5 zone        description vs estimate vs damaged photos            medium
R6 severity    severity described vs amount claimed                 weak
R7 intact      all analysed photos show no damage, event declared   medium
(R3, the policy period, is a coverage question answered by the arbiter.)
"""

from __future__ import annotations

from datetime import date

from .. import config
from ..schemas import ConsistencyBlock, ConsistencyIssue, EvidenceStore

DAMAGE_EVENTS = {"collision", "glass", "vandalism", "other"}


def _attr(store: EvidenceStore, ev_id: str, key: str, min_conf: float = 0.0):
    ev = store.get(ev_id)
    if ev is None or ev.confidence < min_conf:
        return None
    return ev.attributes.get(key)


def audit(store: EvidenceStore) -> ConsistencyBlock:
    issues: list[ConsistencyIssue] = []

    claimed = _attr(store, "ev-form-amount", "amount_eur")
    estimate = _attr(store, "ev-pdf-estimate-amount", "amount_eur", min_conf=0.7)
    if claimed is not None and estimate:
        gap = abs(claimed - estimate) / estimate
        if gap > config.AMOUNT_TOLERANCE:
            issues.append(ConsistencyIssue(
                rule="R1", severity="strong", evidence_ids=["ev-form-amount", "ev-pdf-estimate-amount"],
                explanation=f"Montant reclame {claimed:.0f} EUR contre {estimate:.0f} EUR au devis "
                            f"(ecart {gap:.0%})."))

    incident = _attr(store, "ev-form-incident-date", "incident_date")
    est_date = _attr(store, "ev-pdf-estimate-date", "estimate_date", min_conf=0.7)
    if incident and est_date and date.fromisoformat(est_date) < date.fromisoformat(incident):
        issues.append(ConsistencyIssue(
            rule="R2", severity="strong", evidence_ids=["ev-form-incident-date", "ev-pdf-estimate-date"],
            explanation=f"Le devis ({est_date}) est anterieur au sinistre declare ({incident})."))

    desc = store.get("ev-form-description")
    d = desc.attributes if desc else {}
    declared_type = _attr(store, "ev-form-incident-type", "incident_type")
    described_type = d.get("event_type")
    if declared_type and described_type not in (None, "unknown") and described_type != declared_type:
        issues.append(ConsistencyIssue(
            rule="R4", severity="medium", evidence_ids=["ev-form-incident-type", "ev-form-description"],
            explanation=f"Type declare '{declared_type}' mais la description evoque '{described_type}'."))

    zones: dict[str, str] = {}
    if d.get("zone") not in (None, "unknown"):
        zones["ev-form-description"] = d["zone"]
    est_zone = _attr(store, "ev-pdf-estimate-zone", "zone", min_conf=0.7)
    if est_zone not in (None, "unknown"):
        zones["ev-pdf-estimate-zone"] = est_zone
    images = [e for e in store.by_source("image") if e.attributes.get("status") == "ok" and e.confidence >= 0.6]
    for img in images:
        if img.attributes.get("damaged") and img.attributes.get("zone") not in (None, "unknown"):
            zones[img.evidence_id] = img.attributes["zone"]
    # A photo can only say "side" (CLIP cannot tell left from right on a
    # profile view): "side" is compatible with left and with right.
    precise = {z for z in zones.values() if z != "side"}
    coarse = {"side" if z in ("left", "right") else z for z in zones.values()}
    if len(precise) > 1 or ("side" in zones.values() and len(coarse) > 1):
        issues.append(ConsistencyIssue(
            rule="R5", severity="medium", evidence_ids=sorted(zones),
            explanation="Zones incompatibles entre les pieces : "
                        + ", ".join(f"{k} = {v}" for k, v in sorted(zones.items())) + "."))

    severity = d.get("severity")
    if severity in config.SEVERITY_AMOUNT_BANDS and claimed is not None:
        low, high = config.SEVERITY_AMOUNT_BANDS[severity]
        if not low <= claimed <= high:
            issues.append(ConsistencyIssue(
                rule="R6", severity="weak", evidence_ids=["ev-form-description", "ev-form-amount"],
                explanation=f"Gravite decrite '{severity}' peu compatible avec {claimed:.0f} EUR reclames."))

    event = declared_type or described_type
    if event in DAMAGE_EVENTS and images and all(i.attributes.get("damaged") is False for i in images):
        issues.append(ConsistencyIssue(
            rule="R7", severity="medium", evidence_ids=[i.evidence_id for i in images],
            explanation="Les photos analysees ne montrent aucun dommage alors qu'un sinistre avec degats est declare."))

    if any(i.severity == "strong" for i in issues) or len(issues) >= 2:
        status = "inconsistent"
    elif issues:
        status = "ambiguous"
    else:
        status = "consistent"
    return ConsistencyBlock(status=status, issues=[f"{i.rule}: {i.explanation}" for i in issues], details=issues)
