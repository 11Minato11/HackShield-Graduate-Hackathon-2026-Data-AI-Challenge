"""Node 4 - Arbiter + citation validator (PLAN 7.9 and section 8).

`arbitrate(store, clauses)` is BLIND: it receives the EvidenceStore and the
clause registry, never a file path or a raw document. Questions are asked in
a fixed order; the first decisive answer gives the decision:

  Q1 missing / unreadable piece, extraction impossible   -> undetermined, human_review (C-03)
  Q2 excluded event or coverage not subscribed           -> not_covered, automatic (C-02 / C-01)
  Q3 incident outside the policy period                  -> not_covered, automatic (C-01)
  Q4 fraud score >= threshold or inconsistent file       -> undetermined, fraud_review (C-01, C-04)
  Q5 key evidence with confidence < 0.7, ambiguity       -> undetermined, human_review
  else                                                   -> covered, max(0, estimate - deductible) (C-01, C-05)

Exclusion (Q2) comes before fraud (Q4): if nothing is paid there is nothing to
investigate. The fraud risk reported is therefore risk = signals x exposure:
for a refused claim the exposure is 0 and the risk is "low", while the raw
signals stay visible in the decision.
"""

from __future__ import annotations

from datetime import date

from .. import config
from ..schemas import Clause, Decision, EvidenceStore
from .fraud import risk_level

COVERAGE_FOR_EVENT = {"collision": "collision_damage", "glass": "glass", "theft": "theft"}
CLAUSE_FOR_EVENT = {"collision": "C-01"}   # events the synthetic contract actually describes


class CitationError(ValueError):
    pass


def validate_citations(citations: list[str], store: EvidenceStore, clauses: list[Clause]) -> list[str]:
    """Return the citations that do not exist (empty list = all valid)."""
    known = store.ids() | {c.clause_id for c in clauses}
    return [c for c in citations if c not in known]


def _a(store: EvidenceStore, ev_id: str) -> dict:
    ev = store.get(ev_id)
    return ev.attributes if ev else {}


def _conf(store: EvidenceStore, ev_id: str) -> float | None:
    ev = store.get(ev_id)
    return ev.confidence if ev else None


def _existing(store: EvidenceStore, ids: list[str]) -> list[str]:
    return [i for i in ids if store.get(i)]


def arbitrate(store: EvidenceStore, clauses: list[Clause]) -> Decision:
    path: list[str] = []
    fraud_score = store.fraud.score
    signals = store.fraud.signals
    signal_ids = sorted({i for s in store.fraud.details for i in s.evidence_ids})

    def done(decision, route, citations, explanation, amount=None, risk=None, conf=None):
        citations = list(dict.fromkeys(_existing(store, [c for c in citations if c.startswith("ev-")])
                                       + [c for c in citations if c.startswith("C-")]))
        invalid = validate_citations(citations, store, clauses)
        if invalid:
            raise CitationError(f"arbiter produced unknown citations: {invalid}")
        key_confs = [c for c in (_conf(store, i) for i in citations if i.startswith("ev-")) if c is not None]
        confidence = conf if conf is not None else (round(sum(key_confs) / len(key_confs), 3) if key_confs else 0.5)
        return Decision(
            claim_id=store.claim_id, decision=decision, route=route, fraud_score=fraud_score,
            fraud_risk=risk or risk_level(fraud_score), fraud_signals=signals,
            eligible_amount_eur=amount, citations=citations, confidence=confidence,
            needs_human_review=route != "automatic", explanation=explanation, decision_path=path)

    # ---------------------------------------------------------------- Q1
    att = _a(store, "ev-form-attachments")
    problems = []
    if not att.get("policy_found", True):
        problems.append("police introuvable")
    problems += [f"piece manquante : {m}" for m in att.get("missing", [])]
    problems += [f"piece illisible : {u}" for u in att.get("unreadable", [])]
    for img in store.by_source("image"):
        if img.attributes.get("status") in ("low_quality", "unreadable"):
            problems.append(f"photo inexploitable : {img.attributes.get('file')}")
    est = _a(store, "ev-pdf-estimate-amount")
    if store.get("ev-pdf-estimate-amount") and est.get("status") == "extraction_failed":
        problems.append("montant du devis illisible")
    path.append(f"Q1 piece manquante ou illisible : {'oui - ' + '; '.join(problems) if problems else 'non'}")
    if problems:
        return done("undetermined", "human_review", ["ev-form-attachments", "ev-pdf-estimate-amount", "C-03"],
                    "Dossier incomplet (" + "; ".join(problems) + "). Une piece manquante ne prouve pas une "
                    "fraude : le dossier est transmis a un gestionnaire (C-03).", risk="unknown")

    # ---------------------------------------------------------------- Q2
    declared = _a(store, "ev-form-incident-type").get("incident_type")
    desc = _a(store, "ev-form-description")
    described = desc.get("event_type")
    if declared:
        event, event_ev = declared, "ev-form-incident-type"
    elif described not in (None, "unknown"):
        event, event_ev = described, "ev-form-description"
    else:
        event, event_ev = None, "ev-form-description"
    coverage = _a(store, "ev-policy-coverage").get("coverage", [])
    if event == "mechanical_failure":
        path.append("Q2 exclusion : oui - panne mecanique sans collision")
        return done("not_covered", "automatic", [event_ev, "ev-policy-coverage", "C-02"],
                    "Panne mecanique sans collision : exclue de la garantie dommages collision (C-02). "
                    "Aucune indemnite n'est due." + _observed(signals), amount=0, risk="low")
    needed = COVERAGE_FOR_EVENT.get(event)
    if needed and needed not in coverage:
        path.append(f"Q2 garantie non souscrite : oui - '{needed}' absente de la police")
        return done("not_covered", "automatic", [event_ev, "ev-policy-coverage", CLAUSE_FOR_EVENT.get(event, "")],
                    f"La police ne comprend pas la garantie '{needed}' necessaire pour un sinistre '{event}'."
                    + _observed(signals), amount=0, risk="low")
    path.append("Q2 exclusion ou garantie absente : non")

    # ---------------------------------------------------------------- Q3
    period = _a(store, "ev-policy-period")
    incident = _a(store, "ev-form-incident-date").get("incident_date")
    if period.get("effective_from") and incident:
        start, end, day = (date.fromisoformat(period["effective_from"]),
                           date.fromisoformat(period["effective_to"]), date.fromisoformat(incident))
        if not start <= day <= end:
            path.append(f"Q3 hors periode : oui - {incident} hors [{start}, {end}]")
            return done("not_covered", "automatic", ["ev-form-incident-date", "ev-policy-period", "C-01"],
                        f"Le sinistre du {incident} est survenu hors de la periode de validite de la police "
                        f"({start} au {end}) : non couvert (C-01)." + _observed(signals), amount=0, risk="low")
    path.append("Q3 hors periode : non" if period.get("effective_from") else "Q3 hors periode : non verifiable")

    # ---------------------------------------------------------------- Q4
    status = store.consistency.status
    if fraud_score >= config.FRAUD_REVIEW_THRESHOLD or status == "inconsistent":
        path.append(f"Q4 risque eleve ou incoherence : oui - score {fraud_score:.2f}, statut {status}")
        return done("undetermined", "fraud_review", signal_ids + ["C-01", "C-04"],
                    f"Contradictions importantes entre les pieces (score de risque {fraud_score:.2f}). "
                    "Le dossier est transmis a un enqueteur ; un signal de risque n'est pas une preuve de "
                    "fraude (C-04)." + " " + " ".join(store.consistency.issues))
    path.append(f"Q4 risque eleve ou incoherence : non (score {fraud_score:.2f}, statut {status})")

    # ---------------------------------------------------------------- Q5
    keys = ["ev-form-incident-date", "ev-pdf-estimate-amount", "ev-policy-period", "ev-policy-coverage",
            "ev-policy-deductible", event_ev]
    weak = [k for k in keys if (_conf(store, k) or 0) < config.KEY_EVIDENCE_MIN_CONFIDENCE]
    if declared is None and described not in (None, "unknown"):
        if desc.get("event_type_prob", 0) < config.KEY_EVIDENCE_MIN_CONFIDENCE:
            weak.append("ev-form-description")
    if event is None:
        weak.append("type de sinistre inconnu")
    if event and event not in CLAUSE_FOR_EVENT and event != "mechanical_failure":
        weak.append(f"aucune clause du contrat ne traite le type '{event}'")
    if status == "ambiguous":
        weak.append("incoherence non concluante : " + "; ".join(store.consistency.issues))
    path.append(f"Q5 preuve cle peu fiable : {'oui - ' + ', '.join(weak) if weak else 'non'}")
    if weak:
        cites = [k for k in keys if k.startswith("ev-")] + (["C-04"] if status == "ambiguous" else ["C-03"])
        return done("undetermined", "human_review", cites,
                    "Elements insuffisants pour decider automatiquement : " + ", ".join(weak)
                    + ". Le dossier est transmis a un gestionnaire.")

    # ---------------------------------------------------------------- covered
    estimate = est.get("amount_eur")
    claimed = _a(store, "ev-form-amount").get("amount_eur")
    base = min(estimate, claimed) if claimed is not None else estimate
    deductible = _a(store, "ev-policy-deductible").get("deductible_eur", 0) or 0
    amount = round(max(0.0, base - deductible), 2)
    path.append(f"Decision : couvert, {base:.0f} - {deductible:.0f} = {amount:.0f} EUR")
    return done("covered", "automatic",
                ["ev-form-incident-date", "ev-policy-period", "ev-policy-coverage", "ev-pdf-estimate-amount",
                 "ev-form-amount", "ev-policy-deductible", "C-01", "C-05"],
                f"Sinistre '{event}' du {incident} couvert : survenu pendant la periode de la police et "
                f"coherent avec les pieces (C-01). Montant eligible : {base:.0f} EUR moins la franchise de "
                f"{deductible:.0f} EUR (C-05) = {amount:.0f} EUR.", amount=amount)


def _observed(signals: list[str]) -> str:
    if not signals:
        return ""
    return (f" {len(signals)} signal(aux) de risque observe(s) mais non instruit(s), puisqu'aucune "
            "indemnite n'est due.")
