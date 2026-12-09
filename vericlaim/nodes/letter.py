"""Node 5 - Explanation and customer letter (PLAN 7.10).

Default: deterministic template (always available, 0 EUR, no hallucination).
Optional: a local SLM through Ollama when LLM_MODEL="ollama/<model>" is set.
The SLM receives ONLY the decision and the cited evidence, answers in JSON
{"explanation", "citations"}; every citation is validated. Invalid output ->
one regeneration -> otherwise the template is used. All attempts are logged.
"""

from __future__ import annotations

import json

from .. import config
from ..schemas import Clause, Decision, EvidenceStore
from .arbiter import validate_citations

DECISION_FR = {"covered": "accepte", "not_covered": "refuse", "undetermined": "en cours d'examen"}
ROUTE_FR = {"automatic": "traitement automatique", "human_review": "examen par un gestionnaire",
            "fraud_review": "examen approfondi par un enqueteur"}


def template_letter(decision: Decision, store: EvidenceStore) -> str:
    lines = [
        "Madame, Monsieur,",
        "",
        f"Nous avons examine votre declaration de sinistre {decision.claim_id}.",
        f"Statut de votre dossier : {DECISION_FR[decision.decision]} ({ROUTE_FR[decision.route]}).",
        "",
    ]
    if decision.decision == "covered":
        lines.append(f"Montant pris en charge : {decision.eligible_amount_eur:.2f} EUR, franchise deduite.")
    elif decision.decision == "not_covered":
        lines.append("Nous ne pouvons pas prendre ce sinistre en charge au titre de votre contrat.")
    elif decision.route == "human_review":
        lines.append("Un gestionnaire va reprendre votre dossier. Il pourra vous demander une piece complementaire.")
    else:
        lines.append("Votre dossier necessite des verifications complementaires avant toute decision. "
                     "Cette etape est habituelle et ne prejuge pas de la suite donnee a votre demande.")
    lines += ["", "Elements pris en compte :"]
    for cid in decision.citations:
        ev = store.get(cid)
        if ev:
            lines.append(f"- {ev.claim} [{cid}]")
        else:
            lines.append(f"- Article {cid} de vos conditions generales.")
    lines += ["", "Nous restons a votre disposition.", "Le service sinistres"]
    return "\n".join(lines)


def _llm(prompt: str) -> str:
    import requests
    model = config.LLM_MODEL.split("/", 1)[-1]
    r = requests.post(f"{config.OLLAMA_HOST}/api/chat", timeout=120, json={
        "model": model, "stream": False, "format": "json", "options": {"temperature": 0.2},
        "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    return r.json()["message"]["content"]


def write(decision: Decision, store: EvidenceStore, clauses: list[Clause]) -> dict:
    """Return {"explanation", "letter", "generator", "attempts"}."""
    result = {"explanation": decision.explanation, "letter": template_letter(decision, store),
              "generator": "template", "attempts": []}
    if not config.LLM_MODEL.startswith("ollama/"):
        return result
    cited = [store.get(c).model_dump() for c in decision.citations if store.get(c)]
    clause_text = {c.clause_id: c.text for c in clauses if c.clause_id in decision.citations}
    prompt = (
        "Tu rediges l'explication d'une decision d'assurance pour le client, en francais, en 3 phrases maximum.\n"
        "Utilise UNIQUEMENT les faits ci-dessous. Ne parle jamais de fraude averee.\n"
        f"Decision: {decision.model_dump_json(include={'decision', 'route', 'eligible_amount_eur'})}\n"
        f"Preuves: {json.dumps(cited, ensure_ascii=False)}\nClauses: {json.dumps(clause_text, ensure_ascii=False)}\n"
        'Reponds en JSON: {"explanation": "...", "citations": ["ev-...", "C-..."]}')
    for attempt in range(2):
        try:
            out = json.loads(_llm(prompt))
            citations = out.get("citations", [])
            invalid = validate_citations(citations, store, clauses)
            ok = bool(out.get("explanation")) and bool(citations) and not invalid
            result["attempts"].append({"attempt": attempt + 1, "valid": ok, "invalid_citations": invalid})
            if ok:
                result.update(explanation=out["explanation"], generator=config.LLM_MODEL)
                return result
        except Exception as exc:  # noqa: BLE001 - model down / bad JSON -> template
            result["attempts"].append({"attempt": attempt + 1, "valid": False, "error": str(exc)[:200]})
    return result
