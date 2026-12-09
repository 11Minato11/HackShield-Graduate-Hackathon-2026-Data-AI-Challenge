"""Extended contract (data/extended): 24 claims with a known answer, then evaluation.

Each case exercises one rule of the extended contract: coverage per formula,
exclusion, period, complaint, declaration delay, ceiling, depreciation and
deductible per coverage. Expected amounts are computed by hand in the table
below (not by the arbiter), so the evaluation really checks the arbiter.

    python eval/extended_eval.py   -> data/generated/extended_cases/  +  results/metrics_extended.json
                                      results/extended_cases.csv
"""

from __future__ import annotations

import csv
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vericlaim import config  # noqa: E402
from vericlaim.graph import run_claim, save  # noqa: E402
from vericlaim.loaders import parse_claim  # noqa: E402
from vericlaim.nodes.arbiter import validate_citations  # noqa: E402
from vericlaim.nodes.contract_rag import clause_registry  # noqa: E402

OUT = config.EXTENDED_CASES_DIR
LEFT = config.SAMPLE_DIR / "damage-left-side.svg"
GLASS = config.EXTENDED_DIR / "photos" / "photo-pare-brise.svg"   # front view, damaged windscreen

TEXT = {
    "collision": "En me garant sur le parking, j'ai heurte un poteau avec le cote gauche de la voiture. "
                 "La portiere avant gauche et l'aile sont enfoncees.",
    "glass": "Un gravillon projete par un camion a fissure le pare-brise sur l'autoroute.",
    "theft": "Pendant la nuit, des voleurs ont force la serrure de la portiere avant gauche et ont vole l'autoradio.",
    "vandalism": "Ma voiture a ete rayee volontairement sur tout le cote droit pendant la nuit, dans la rue.",
    "other": "Un violent orage de grele a cabosse le toit de la voiture garee devant chez moi.",
    "mechanical_failure": "Sur l'autoroute le moteur a fait un bruit metallique puis la voiture a perdu toute "
                          "puissance. Le garagiste dit que la boite de vitesses est cassee.",
}
ZONE = {"collision": "aile avant gauche et portiere avant gauche", "glass": "pare-brise",
        "theft": "serrure portiere avant gauche, autoradio", "vandalism": "portiere avant droite et aile arriere droite",
        "other": "toit", "mechanical_failure": "moteur - boite de vitesses"}
PHOTO = {"collision": LEFT, "glass": GLASS, "theft": LEFT, "vandalism": LEFT, "other": GLASS}

# id, policy, event, claimed, estimate, estimate date, incident, declared, complaint, expected (decision, route,
# amount, clauses that must be cited), what it shows. Vehicle ages on 2026-11-17: TR-01 4.7 y (10 %),
# TR-02 valeur a neuf (0 %), TR-03 11.2 y (30 %), TR-05 3.1 y (10 %).
D, I = "2026-11-17", "2026-11-18"   # incident (a Tuesday), declared the next day
CASES = [
    ("X01", "POL-EXT-TR-01", "collision", 1850, 1850, I, D, I, None, ("covered", "automatic", 1365, ["G-01", "I-03", "I-01"]),
     "tous risques : 1850 - vetuste 10 % (185) - franchise 300 = 1365"),
    ("X02", "POL-EXT-TR-02", "collision", 1850, 1850, I, D, I, None, ("covered", "automatic", 1600, ["G-01", "I-01"]),
     "option valeur a neuf : pas de vetuste, 1850 - 250 = 1600"),
    ("X03", "POL-EXT-TR-03", "collision", 2900, 2900, I, D, I, None,
     ("covered", "automatic", 1450, ["G-01", "I-02", "I-03", "I-01"]),
     "vieux vehicule : plafond 2500, vetuste 30 % (750), franchise 300 = 1450"),
    ("X04", "POL-EXT-TR-05", "collision", 1850, 1850, I, D, I, None, ("covered", "automatic", 865, ["G-01", "I-01"]),
     "jeune conducteur : franchise 800 ; 1850 - 10 % - 800 = 865"),
    ("X05", "POL-EXT-TP-01", "collision", 1850, 1850, I, D, I, None, ("not_covered", "automatic", 0, ["G-01"]),
     "formule tiers+ : pas de garantie collision"),
    ("X06", "POL-EXT-T-01", "collision", 1850, 1850, I, D, I, None, ("not_covered", "automatic", 0, ["G-01"]),
     "formule tiers : responsabilite civile seule"),
    ("X07", "POL-EXT-TR-01", "glass", 1200, 1200, I, D, I, None, ("covered", "automatic", 1150, ["G-04", "I-01"]),
     "bris de glace : pas de vetuste, franchise glace 50"),
    ("X08", "POL-EXT-TP-02", "glass", 1200, 1200, I, D, I, None, ("covered", "automatic", 1000, ["G-04", "I-02", "I-01"]),
     "plafond glace 1000, franchise glace 0"),
    ("X09", "POL-EXT-T-01", "glass", 1200, 1200, I, D, I, None, ("not_covered", "automatic", 0, ["G-04"]),
     "formule tiers : pas de bris de glace"),
    ("X10", "POL-EXT-TR-01", "theft", 1600, 1600, I, D, I, True, ("covered", "automatic", 1100, ["G-02", "I-01"]),
     "tentative de vol avec plainte, declaree a J+1 : 1600 - franchise vol 500"),
    ("X11", "POL-EXT-TR-01", "theft", 1600, 1600, I, D, I, False, ("undetermined", "human_review", None, ["O-02"]),
     "vol sans depot de plainte : piece manquante"),
    ("X12", "POL-EXT-TR-01", "theft", 1600, 1600, I, D, "2026-11-23", True,
     ("undetermined", "human_review", None, ["O-01"]), "vol declare 4 jours ouvres apres (limite 2)"),
    ("X13", "POL-EXT-TR-01", "vandalism", 1400, 1400, I, D, I, True, ("covered", "automatic", 960, ["G-05", "I-03", "I-01"]),
     "vandalisme avec plainte : 1400 - 10 % - 300 = 960"),
    ("X14", "POL-EXT-TR-01", "vandalism", 1400, 1400, I, D, I, None, ("undetermined", "human_review", None, ["O-02"]),
     "vandalisme sans plainte"),
    ("X15", "POL-EXT-TP-01", "vandalism", 1400, 1400, I, D, I, True, ("not_covered", "automatic", 0, ["G-05"]),
     "formule tiers+ : pas de garantie vandalisme"),
    ("X16", "POL-EXT-TR-01", "other", 2400, 2400, I, D, I, None, ("covered", "automatic", 1780, ["G-06", "I-03", "I-01"]),
     "grele : 2400 - 10 % (240) - franchise climat 380 = 1780"),
    ("X17", "POL-EXT-TP-01", "other", 2400, 2400, I, D, I, None, ("not_covered", "automatic", 0, ["G-06"]),
     "formule tiers+ : pas d'evenements climatiques"),
    ("X18", "POL-EXT-TR-01", "mechanical_failure", 3100, 3100, I, D, I, None, ("not_covered", "automatic", 0, ["E-01"]),
     "panne : exclusion E-01"),
    ("X19", "POL-EXT-TR-04", "collision", 1850, 1850, "2026-03-11", "2026-03-10", "2026-03-11", None,
     ("not_covered", "automatic", 0, ["V-01"]), "contrat qui commence le 2026-07-01"),
    ("X20", "POL-EXT-TR-01", "collision", 1850, 1850, I, D, "2026-11-30", None,
     ("undetermined", "human_review", None, ["O-01"]), "collision declaree 9 jours ouvres apres (limite 5)"),
    ("X21", "POL-EXT-TR-01", "collision", 1850, 1850, I, D, "2026-11-24", None,
     ("covered", "automatic", 1365, ["G-01", "I-01"]), "limite exacte : 5 jours ouvres, dans les temps"),
    ("X22", "POL-EXT-TR-01", "collision", 5200, 1850, I, D, I, None, ("undetermined", "fraud_review", None, ["F-01"]),
     "montant reclame gonfle"),
    ("X23", "POL-EXT-TR-01", "collision", 1850, 1850, "2026-11-10", D, I, None,
     ("undetermined", "fraud_review", None, ["F-01"]), "devis date avant le sinistre"),
    ("X24", "POL-EXT-TR-01", "collision", 1850, None, None, D, I, None, ("undetermined", "human_review", None, ["O-03"]),
     "devis manquant"),
]


def generate() -> list[dict]:
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "files").mkdir(parents=True)
    raws = []
    for cid, pol, event, claimed, est, est_date, incident, declared, complaint, exp, why in CASES:
        attachments = []
        if event in PHOTO:
            name = f"{cid}-{PHOTO[event].name}"
            shutil.copy(PHOTO[event], OUT / "files" / name)
            attachments.append(f"files/{name}")
        if est is not None:
            name = f"{cid}-devis.txt"
            (OUT / "files" / name).write_text(
                "DOCUMENT SYNTHETIQUE - DEVIS DE REPARATION\n"
                f"Reference: DEV-{cid}\nVehicule: modele fictif\nZone: {ZONE[event]}\n"
                f"Montant total TTC: {est} EUR\nDate du devis: {est_date}\n", encoding="utf-8")
            attachments.append(f"files/{name}")
        decision, route, amount, clauses = exp
        raw = {"claim_id": f"CLM-EXT-{cid}", "policy_id": pol, "declared_at": f"{declared}T09:00:00Z",
               "incident": {"date": incident, "type": event, "description": TEXT[event],
                            **({"police_report": complaint} if complaint is not None else {})},
               "estimated_amount_eur": claimed, "reported_by": "policyholder", "attachments": attachments,
               "expected": {"decision": decision, "route": route, "eligible_amount_eur": amount,
                            "clauses": clauses, "what": why}}
        (OUT / f"CLM-EXT-{cid}.json").write_text(json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8")
        raws.append(raw)
    return raws


def evaluate(raws: list[dict]) -> dict:
    registry = list(clause_registry("extended").values())
    rows = []
    for raw in raws:
        res = run_claim(parse_claim(raw, OUT, source_file=f"{raw['claim_id']}.json"))
        save(res, config.RESULTS_DIR / "eval_extended")
        d, exp = res.decision, raw["expected"]
        retrieved = [c.clause_id for c in res.retrieved]
        applied = [c.clause for c in d.clause_checks]
        cited = [c for c in d.citations if not c.startswith("ev-")]
        rows.append({
            "claim_id": raw["claim_id"], "what": exp["what"],
            "expected_decision": exp["decision"], "pred_decision": str(getattr(d.decision, "value", d.decision)),
            "expected_route": exp["route"], "pred_route": str(getattr(d.route, "value", d.route)),
            "expected_amount": exp["eligible_amount_eur"], "pred_amount": d.eligible_amount_eur,
            "decision_ok": str(getattr(d.decision, "value", d.decision)) == exp["decision"], "route_ok": str(getattr(d.route, "value", d.route)) == exp["route"],
            "amount_ok": (exp["eligible_amount_eur"] is None
                          or (d.eligible_amount_eur is not None
                              and abs(d.eligible_amount_eur - exp["eligible_amount_eur"]) < 1)),
            "clauses_expected": "|".join(exp["clauses"]), "clauses_cited": "|".join(
                c for c in d.citations if not c.startswith("ev-")),
            "clauses_ok": all(c in d.citations for c in exp["clauses"]),
            "invalid_citations": len(validate_citations(d.citations, res.store, registry)),
            "retrieved": "|".join(retrieved),
            "search_recall": sum(c in retrieved for c in exp["clauses"]) / len(exp["clauses"]),
            "cited_clauses_found_by_search": (sum(c in retrieved for c in cited) / len(cited) if cited else None),
            "applied_found_by_search": (sum(c.found_by_search is True for c in d.clause_checks) / len(applied)
                                        if applied else None),
            "explanation": d.explanation,
        })
    n = len(rows)
    agree = [r["applied_found_by_search"] for r in rows if r["applied_found_by_search"] is not None]
    cited_found = [r["cited_clauses_found_by_search"] for r in rows if r["cited_clauses_found_by_search"] is not None]
    metrics = {
        "contract": "data/extended/contract-extended.json (24 clauses, 14 with a rule)",
        "policies": "data/extended/policies-extended.json (8 policies)",
        "n_cases": n,
        "decision_accuracy": round(sum(r["decision_ok"] for r in rows) / n, 3),
        "route_accuracy": round(sum(r["route_ok"] for r in rows) / n, 3),
        "amount_accuracy": round(sum(r["amount_ok"] for r in rows) / n, 3),
        "required_clauses_cited_rate": round(sum(r["clauses_ok"] for r in rows) / n, 3),
        "invalid_citations": sum(r["invalid_citations"] for r in rows),
        f"clause_search_recall_at_{config.RAG_TOP_K_EXTENDED}": round(sum(r["search_recall"] for r in rows) / n, 3),
        "cited_clauses_also_found_by_search": round(sum(cited_found) / len(cited_found), 3) if cited_found else None,
        "all_checked_clauses_found_by_search": round(sum(agree) / len(agree), 3) if agree else None,
        "errors": [r for r in rows if not (r["decision_ok"] and r["route_ok"] and r["amount_ok"] and r["clauses_ok"])],
    }
    (config.RESULTS_DIR / "metrics_extended.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False),
                                                               encoding="utf-8")
    with open(config.RESULTS_DIR / "extended_cases.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return metrics


def main() -> None:
    metrics = evaluate(generate())
    print(json.dumps({k: v for k, v in metrics.items() if k != "errors"}, indent=2, ensure_ascii=False))
    for e in metrics["errors"]:
        print("ERREUR", e["claim_id"], e["what"], "->", e["pred_decision"], e["pred_route"], e["pred_amount"],
              "| cite", e["clauses_cited"], "|", e["explanation"][:160])


if __name__ == "__main__":
    main()
