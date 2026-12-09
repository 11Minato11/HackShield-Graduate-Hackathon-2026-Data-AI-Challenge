"""Node 4 - Arbiter + citation validator (PLAN 7.9 and section 8).

`arbitrate(store, clauses)` is BLIND: it receives the EvidenceStore and the
clauses of the contract (text + machine-readable rules), never a file path or
a raw document. It knows no clause number: for each question it asks the
contract "which clause plays this ROLE, and what is its rule?". The same code
therefore applies the official 5-clause contract (C-01..C-05) and our extended
24-clause contract (data/extended). A question whose role is absent from the
contract is skipped.

Questions are asked in a fixed order; the first decisive answer gives the decision:

  Q1 missing / unreadable piece, missing complaint     -> undetermined, human_review   (evidence, complaint_required)
  Q2 excluded event or coverage not subscribed         -> not_covered, automatic       (exclusion, coverage)
  Q3 incident outside the policy period                -> not_covered, automatic       (period)
  Q4 fraud score >= threshold or inconsistent file     -> undetermined, fraud_review   (fraud_review)
  Q4b late declaration (no automatic refusal)          -> undetermined, human_review   (late_declaration)
  Q5 key evidence with confidence < 0.7, ambiguity     -> undetermined, human_review
  else covered: min(estimate, claimed), capped (ceiling), minus depreciation, minus the deductible of
       the coverage concerned                                                          (ceiling, depreciation, deductible)

Exclusion (Q2) comes before fraud (Q4): if nothing is paid there is nothing to
investigate. The fraud risk reported is therefore risk = signals x exposure:
for a refused claim the exposure is 0 and the risk is "low", while the raw
signals stay visible in the decision.

Every condition checked is recorded in `decision.clause_checks`.
"""

from __future__ import annotations

from datetime import date, timedelta

from .. import config
from ..schemas import Clause, ClauseCheck, Decision, EvidenceStore
from .fraud import risk_level

# Fallback for contracts without a coverage rule for an event (official contract: glass, theft).
COVERAGE_FOR_EVENT = {"collision": "collision_damage", "glass": "glass", "theft": "theft"}


class CitationError(ValueError):
    pass


class Rules:
    """Index of the contract rules by role."""

    def __init__(self, clauses: list[Clause]):
        self.by_role: dict[str, list[tuple[str, dict]]] = {}
        for c in clauses:
            for r in c.rules:
                self.by_role.setdefault(r["role"], []).append((c.clause_id, r))

    def get(self, role: str, event: str | None = None) -> tuple[str | None, dict]:
        for cid, r in self.by_role.get(role, []):
            if event is None or ("event" not in r and "events" not in r):
                return cid, r
            if r.get("event") == event or event in r.get("events", []):
                return cid, r
        return None, {}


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


def working_days_between(start: date, end: date) -> int:
    """Working days (Mon-Fri) strictly after `start`, up to and including `end`."""
    days, d = 0, start
    while d < end:
        d += timedelta(days=1)
        if d.weekday() < 5:
            days += 1
    return days


def depreciation_rate(rule: dict, vehicle: dict, on: date) -> tuple[float, float | None]:
    """(rate, vehicle age in years) from the rule's age table; 0 if the option waives it."""
    if rule.get("waived_by_option") in vehicle.get("options", []):
        return 0.0, None
    first = vehicle.get("first_registration")
    if not first:
        return 0.0, None
    age = (on - date.fromisoformat(first)).days / 365.25
    for limit, rate in rule.get("table", []):
        if limit is None or age < limit:
            return float(rate), round(age, 1)
    return 0.0, round(age, 1)


def arbitrate(store: EvidenceStore, clauses: list[Clause]) -> Decision:
    rules = Rules(clauses)
    path: list[str] = []
    checks: list[ClauseCheck] = []
    fraud_score = store.fraud.score
    signals = store.fraud.signals
    signal_ids = sorted({i for s in store.fraud.details for i in s.evidence_ids})
    contract = _a(store, "ev-policy-coverage").get("contract") or "base"

    def check(cid, condition, result, evidence, detail=""):
        if cid:
            checks.append(ClauseCheck(clause=cid, condition=condition, result=result,
                                      evidence=_existing(store, evidence), detail=detail))

    def done(decision, route, citations, explanation, amount=None, risk=None, conf=None):
        citations = [c for c in citations if c]
        citations = list(dict.fromkeys(_existing(store, [c for c in citations if c.startswith("ev-")])
                                       + [c for c in citations if not c.startswith("ev-")]))
        invalid = validate_citations(citations, store, clauses)
        if invalid:
            raise CitationError(f"arbiter produced unknown citations: {invalid}")
        key_confs = [c for c in (_conf(store, i) for i in citations if i.startswith("ev-")) if c is not None]
        confidence = conf if conf is not None else (round(sum(key_confs) / len(key_confs), 3) if key_confs else 0.5)
        return Decision(
            claim_id=store.claim_id, decision=decision, route=route, fraud_score=fraud_score,
            fraud_risk=risk or risk_level(fraud_score), fraud_signals=signals,
            eligible_amount_eur=amount, citations=citations, confidence=confidence,
            needs_human_review=route != "automatic", explanation=explanation, decision_path=path,
            clause_checks=checks, contract=contract)

    declared = _a(store, "ev-form-incident-type").get("incident_type")
    desc = _a(store, "ev-form-description")
    described = desc.get("event_type")
    if declared:
        event, event_ev = declared, "ev-form-incident-type"
    elif described not in (None, "unknown"):
        event, event_ev = described, "ev-form-description"
    else:
        event, event_ev = None, "ev-form-description"
    evidence_cid, _ = rules.get("evidence")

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
    check(evidence_cid, "pieces obligatoires fournies et lisibles", not problems,
          ["ev-form-attachments", "ev-pdf-estimate-amount"], "; ".join(problems) or "completes")
    complaint_cid, _ = rules.get("complaint_required", event)
    if complaint_cid:
        filed = _a(store, "ev-form-police-report").get("filed") is True
        check(complaint_cid, "depot de plainte declare", filed, ["ev-form-police-report"],
              "oui" if filed else "aucun depot de plainte declare")
        if not filed:
            problems.append("recepisse de depot de plainte manquant")
    path.append(f"Q1 piece manquante ou illisible : {'oui - ' + '; '.join(problems) if problems else 'non'}")
    if problems:
        cites = ["ev-form-attachments", "ev-pdf-estimate-amount", evidence_cid]
        if complaint_cid and "recepisse de depot de plainte manquant" in problems:
            cites += ["ev-form-police-report", complaint_cid]
        return done("undetermined", "human_review", cites,
                    "Dossier incomplet (" + "; ".join(problems) + "). Une piece manquante ne prouve pas une "
                    f"fraude : le dossier est transmis a un gestionnaire ({evidence_cid}).", risk="unknown")

    # ---------------------------------------------------------------- Q2
    coverage = _a(store, "ev-policy-coverage").get("coverage", [])
    excl_cid, _ = rules.get("exclusion", event) if event else (None, {})
    if excl_cid:
        check(excl_cid, f"evenement '{event}' non exclu", False, [event_ev], f"'{event}' est exclu")
        path.append("Q2 exclusion : oui - panne mecanique sans collision" if event == "mechanical_failure"
                    else f"Q2 exclusion : oui - '{event}' exclu ({excl_cid})")
        text = ("Panne mecanique sans collision : exclue de la garantie dommages collision "
                if event == "mechanical_failure" else f"Evenement '{event}' exclu du contrat ")
        return done("not_covered", "automatic", [event_ev, "ev-policy-coverage", excl_cid],
                    text + f"({excl_cid}). Aucune indemnite n'est due." + _observed(signals), amount=0, risk="low")
    cov_cid, cov_rule = rules.get("coverage", event) if event else (None, {})
    needed = cov_rule.get("coverage") or COVERAGE_FOR_EVENT.get(event)
    if needed:
        subscribed = needed in coverage
        check(cov_cid, f"garantie '{needed}' souscrite", subscribed, [event_ev, "ev-policy-coverage"],
              "presente dans la police" if subscribed else "absente de la police")
        if not subscribed:
            path.append(f"Q2 garantie non souscrite : oui - '{needed}' absente de la police")
            return done("not_covered", "automatic", [event_ev, "ev-policy-coverage", cov_cid],
                        f"La police ne comprend pas la garantie '{needed}' necessaire pour un sinistre '{event}'."
                        + _observed(signals), amount=0, risk="low")
    path.append("Q2 exclusion ou garantie absente : non")

    # ---------------------------------------------------------------- Q3
    period_cid, _ = rules.get("period")
    period = _a(store, "ev-policy-period")
    incident = _a(store, "ev-form-incident-date").get("incident_date")
    if period.get("effective_from") and incident:
        start, end, day = (date.fromisoformat(period["effective_from"]),
                           date.fromisoformat(period["effective_to"]), date.fromisoformat(incident))
        inside = start <= day <= end
        check(period_cid, "sinistre dans la periode de validite", inside,
              ["ev-form-incident-date", "ev-policy-period"], f"{incident} dans [{start}, {end}]"
              if inside else f"{incident} hors [{start}, {end}]")
        if not inside:
            path.append(f"Q3 hors periode : oui - {incident} hors [{start}, {end}]")
            return done("not_covered", "automatic", ["ev-form-incident-date", "ev-policy-period", period_cid],
                        f"Le sinistre du {incident} est survenu hors de la periode de validite de la police "
                        f"({start} au {end}) : non couvert ({period_cid})." + _observed(signals), amount=0, risk="low")
    path.append("Q3 hors periode : non" if period.get("effective_from") else "Q3 hors periode : non verifiable")

    # ---------------------------------------------------------------- Q4
    fraud_cid, _ = rules.get("fraud_review")
    status = store.consistency.status
    risky = fraud_score >= config.FRAUD_REVIEW_THRESHOLD or status == "inconsistent"
    check(fraud_cid, "pas de contradiction importante entre les pieces", not risky, signal_ids,
          f"score {fraud_score:.2f}, statut {status}")
    if risky:
        path.append(f"Q4 risque eleve ou incoherence : oui - score {fraud_score:.2f}, statut {status}")
        return done("undetermined", "fraud_review", signal_ids + [cov_cid or period_cid, fraud_cid],
                    f"Contradictions importantes entre les pieces (score de risque {fraud_score:.2f}). "
                    "Le dossier est transmis a un enqueteur ; un signal de risque n'est pas une preuve de "
                    f"fraude ({fraud_cid})." + " " + " ".join(store.consistency.issues))
    path.append(f"Q4 risque eleve ou incoherence : non (score {fraud_score:.2f}, statut {status})")

    # ---------------------------------------------------------------- Q4b
    late_cid, late_rule = rules.get("late_declaration")
    declared_at = _a(store, "ev-form-declared-at").get("declared_at")
    if late_cid and declared_at and incident:
        limit = late_rule.get("days_by_event", {}).get(event, late_rule.get("days", 5))
        delay = working_days_between(date.fromisoformat(incident), date.fromisoformat(declared_at))
        on_time = delay <= limit
        check(late_cid, f"declaration dans les {limit} jours ouvres", on_time,
              ["ev-form-incident-date", "ev-form-declared-at"], f"{delay} jour(s) ouvre(s)")
        path.append(f"Q4b declaration tardive : {'non' if on_time else 'oui'} - {delay} jour(s) ouvre(s), "
                    f"limite {limit}")
        if not on_time:
            return done("undetermined", "human_review", ["ev-form-incident-date", "ev-form-declared-at", late_cid],
                        f"Sinistre declare {delay} jours ouvres apres sa survenance (limite : {limit}, {late_cid}). "
                        "Un retard ne justifie un refus que s'il a cause un prejudice : le dossier est transmis "
                        "a un gestionnaire.")

    # ---------------------------------------------------------------- Q5
    keys = ["ev-form-incident-date", "ev-pdf-estimate-amount", "ev-policy-period", "ev-policy-coverage",
            "ev-policy-deductible", event_ev]
    weak = [k for k in keys if (_conf(store, k) or 0) < config.KEY_EVIDENCE_MIN_CONFIDENCE]
    if declared is None and described not in (None, "unknown"):
        if desc.get("event_type_prob", 0) < config.KEY_EVIDENCE_MIN_CONFIDENCE:
            weak.append("ev-form-description")
    if event is None:
        weak.append("type de sinistre inconnu")
    if event and cov_cid is None and event != "mechanical_failure":
        weak.append(f"aucune clause du contrat ne traite le type '{event}'")
    if status == "ambiguous":
        weak.append("incoherence non concluante : " + "; ".join(store.consistency.issues))
    path.append(f"Q5 preuve cle peu fiable : {'oui - ' + ', '.join(weak) if weak else 'non'}")
    if weak:
        cites = [k for k in keys if k.startswith("ev-")] + ([fraud_cid] if status == "ambiguous" else [evidence_cid])
        return done("undetermined", "human_review", cites,
                    "Elements insuffisants pour decider automatiquement : " + ", ".join(weak)
                    + ". Le dossier est transmis a un gestionnaire.")

    # ---------------------------------------------------------------- covered: amount
    estimate = est.get("amount_eur")
    claimed = _a(store, "ev-form-amount").get("amount_eur")
    base = min(estimate, claimed) if claimed is not None else estimate
    steps = [f"min(devis {estimate:.0f}, reclame {claimed:.0f}) = {base:.0f}" if claimed is not None
             else f"devis {estimate:.0f}"]
    extra_cites, extra_text = [], []

    ceil_cid, _ = rules.get("ceiling")
    ceiling = _a(store, "ev-policy-ceilings").get("ceilings", {}).get(needed) if needed else None
    if ceil_cid and ceiling is not None:
        capped = base > ceiling
        check(ceil_cid, f"montant dans le plafond '{needed}' ({ceiling:.0f} EUR)", not capped,
              ["ev-pdf-estimate-amount", "ev-policy-ceilings"],
              f"{base:.0f} ramene a {ceiling:.0f}" if capped else f"{base:.0f} <= {ceiling:.0f}")
        if capped:
            base = ceiling
            steps.append(f"plafond {ceiling:.0f}")
            extra_cites += ["ev-policy-ceilings", ceil_cid]
            extra_text.append(f"plafonne a {ceiling:.0f} EUR ({ceil_cid})")

    dep_cid, dep_rule = rules.get("depreciation", event)
    vehicle = _a(store, "ev-policy-vehicle")
    if dep_cid and vehicle and incident:
        rate, age = depreciation_rate(dep_rule, vehicle, date.fromisoformat(incident))
        cut = round(base * rate, 2)
        check(dep_cid, "abattement pour vetuste", True, ["ev-policy-vehicle", "ev-form-incident-date"],
              (f"vehicule de {age} ans : {rate:.0%}" if age is not None else "option valeur a neuf : 0 %"))
        if cut:
            base = round(base - cut, 2)
            steps.append(f"vetuste {rate:.0%} (-{cut:.0f})")
            extra_cites += ["ev-policy-vehicle", dep_cid]
            extra_text.append(f"vetuste de {rate:.0%} soit {cut:.0f} EUR ({dep_cid})")

    ded_cid, _ = rules.get("deductible")
    ded = _a(store, "ev-policy-deductible")
    deductible = ded.get("deductibles", {}).get(needed, ded.get("deductible_eur", 0)) if needed else \
        ded.get("deductible_eur", 0)
    deductible = deductible or 0
    amount = round(max(0.0, base - deductible), 2)
    check(ded_cid, "franchise deduite" + (f" (garantie '{needed}')" if ded.get("deductibles") else ""), True,
          ["ev-policy-deductible"], f"{deductible:.0f} EUR")
    steps.append(f"franchise {deductible:.0f}")
    cites = (["ev-form-incident-date", "ev-policy-period", "ev-policy-coverage", "ev-pdf-estimate-amount",
              "ev-form-amount", "ev-policy-deductible", cov_cid or period_cid, ded_cid] + extra_cites)
    if not extra_text:    # official contract: same wording as before
        path.append(f"Decision : couvert, {base:.0f} - {deductible:.0f} = {amount:.0f} EUR")
        return done("covered", "automatic", cites,
                    f"Sinistre '{event}' du {incident} couvert : survenu pendant la periode de la police et "
                    f"coherent avec les pieces ({cov_cid or period_cid}). Montant eligible : {base:.0f} EUR moins la "
                    f"franchise de {deductible:.0f} EUR ({ded_cid}) = {amount:.0f} EUR.", amount=amount)
    path.append("Decision : couvert, " + " ; ".join(steps) + f" = {amount:.0f} EUR")
    return done("covered", "automatic", cites,
                f"Sinistre '{event}' du {incident} couvert ({cov_cid}). Montant retenu "
                f"{steps[0].split('= ')[-1]} EUR, " + ", ".join(extra_text)
                + f", moins la franchise de {deductible:.0f} EUR ({ded_cid}) = {amount:.0f} EUR.", amount=amount)


def _observed(signals: list[str]) -> str:
    if not signals:
        return ""
    return (f" {len(signals)} signal(aux) de risque observe(s) mais non instruit(s), puisqu'aucune "
            "indemnite n'est due.")
