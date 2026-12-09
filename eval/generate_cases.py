"""Generate evaluation claims with a known answer (PLAN 10.2).

Each case starts from a clean claim and applies one perturbation whose
correct outcome is known. Cases are split 50/50 into dev (to tune weights and
thresholds) and test (to report). Descriptions used here are written
separately from the encoder training data.

    python eval/generate_cases.py            -> data/generated/cases/*.json + files/

Categories (expected route):
  clean                covered, automatic, amount = min(claimed, estimate) - deductible
  below_deductible     covered, automatic, amount 0
  inflated_amount      fraud_review          (claimed = estimate x 2..6)
  estimate_before      fraud_review          (estimate dated before the incident)
  out_of_period        not_covered           (policy starts 2026-06-01, incident before)
  mechanical           not_covered (C-02)
  no_collision_cover   not_covered           (policy = third-party liability only)
  missing_piece        human_review (C-03)   (estimate or photo removed)
  corrupt_file         human_review (C-03)   (unreadable photo or estimate)
  type_contradiction   human_review          (declared collision, text describes a breakdown)
  photo_no_damage      human_review          REQUIRES the vision model (reported separately)
"""

from __future__ import annotations

import json
import os
import random
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vericlaim import config  # noqa: E402

OUT = config.GENERATED_CASES_DIR
FILES = OUT / "files"
SEED = 7
PER_CATEGORY = 6

POLICIES = {"P1": ("POL-SYN-AUTO-001", 300), "P2": ("POL-SYN-AUTO-002", 500), "P3": ("POL-SYN-AUTO-003", 750)}
LEFT_PHOTO = config.SAMPLE_DIR / "damage-left-side.svg"
FRONT_CLEAR_PHOTO = config.SAMPLE_DIR / "damage-front-bumper.svg"

CLEAN_DESCRIPTIONS = [
    "While leaving a parking space I scraped the left rear door against a concrete pillar.",
    "A delivery van clipped my car on the left in a narrow street, left mirror and door damaged.",
    "Small collision in a car park, the left front wing is dented.",
    "Low-speed bump with another car at a stop sign, some bodywork damage.",
    "En sortant d'une place j'ai accroche la portiere arriere gauche contre un poteau.",
    "Un vehicule m'a accroche cote gauche dans une rue etroite, aile gauche abimee.",
    "Petite collision sur un parking, la portière avant gauche est enfoncée.",
    "Accrochage a faible vitesse avec une autre voiture a un stop, carrosserie abimee.",
]
MECHANICAL_DESCRIPTIONS = [
    "The gearbox stopped working on the ring road, there was no impact at all.",
    "Le moteur a lache sur la route des vacances, aucun choc.",
    "Clutch broke down in traffic, the car had to go to the garage, no accident.",
]
CONTRADICTION_DESCRIPTIONS = [
    "The engine suddenly died on the motorway, warning lights everywhere, the car had to be towed.",
    "Le moteur s'est arrete net sur l'autoroute, voyant rouge allume, la voiture a ete remorquee.",
    "Gearbox failure while driving, loud noise, the car no longer moves.",
]
FRONT_DESCRIPTIONS = [
    "I hit a bollard with the front bumper while parking, the bumper is cracked.",
    "J'ai percute un poteau avec l'avant de la voiture, le pare-chocs avant est fendu.",
]
ESTIMATE_ZONES = ["aile avant gauche et portiere avant gauche", "portiere arriere gauche", "aile arriere gauche"]


def estimate_file(case_id: str, amount: float, est_date: date, zone: str) -> Path:
    path = FILES / f"{case_id}-estimate.txt"
    path.write_text("DOCUMENT SYNTHETIQUE - DEVIS DE REPARATION\n"
                    f"Reference: DEV-{case_id}\nVehicule: modele fictif VC-01\nZone: {zone}\n"
                    f"Montant total TTC: {amount:.0f} EUR\nDate du devis: {est_date.isoformat()}\n",
                    encoding="utf-8")
    return path


def rel(path: Path) -> str:
    return os.path.relpath(path, OUT).replace("\\", "/")


def make_case(rng: random.Random, category: str, idx: int) -> dict:
    case_id = f"CLM-GEN-{category[:4].upper()}-{idx:02d}"
    pkey = rng.choice(list(POLICIES))
    policy_id, deductible = POLICIES[pkey]
    incident = date(2026, 6, 15) + timedelta(days=rng.randint(0, 160))
    est_date = incident + timedelta(days=rng.randint(1, 4))
    estimate = float(rng.randrange(600, 2800, 10))
    claimed = estimate
    inc_type, description = "collision", rng.choice(CLEAN_DESCRIPTIONS)
    zone = rng.choice(ESTIMATE_ZONES)
    photos, with_estimate = [LEFT_PHOTO], True
    expected = {"decision": "covered", "route": "automatic", "citations": ["C-01", "C-05"], "fraud_label": 0}

    if category == "clean":
        claimed = estimate if rng.random() < 0.5 else round(estimate * rng.uniform(0.95, 1.0))
    elif category == "below_deductible":
        policy_id, deductible = POLICIES["P2"]
        estimate = claimed = float(rng.randrange(150, 450, 10))
        description = rng.choice(CLEAN_DESCRIPTIONS[2:4] + CLEAN_DESCRIPTIONS[6:8])
    elif category == "inflated_amount":
        claimed = round(estimate * rng.uniform(2, 6))
        expected = {"decision": "undetermined", "route": "fraud_review", "citations": ["C-01", "C-04"],
                    "fraud_label": 1}
    elif category == "estimate_before":
        est_date = incident - timedelta(days=rng.randint(2, 10))
        expected = {"decision": "undetermined", "route": "fraud_review", "citations": ["C-01", "C-04"],
                    "fraud_label": 1}
    elif category == "out_of_period":
        policy_id, deductible = POLICIES["P3"]
        incident = date(2026, 1, 10) + timedelta(days=rng.randint(0, 130))
        est_date = incident + timedelta(days=2)
        expected = {"decision": "not_covered", "route": "automatic", "citations": ["C-01"], "fraud_label": 0}
    elif category == "mechanical":
        inc_type, description, photos = "mechanical_failure", rng.choice(MECHANICAL_DESCRIPTIONS), []
        zone = "moteur - remplacement de l'embrayage"
        expected = {"decision": "not_covered", "route": "automatic", "citations": ["C-02"], "fraud_label": 0}
    elif category == "no_collision_cover":
        policy_id, deductible = "POL-SYN-AUTO-004", 0
        expected = {"decision": "not_covered", "route": "automatic", "citations": [], "fraud_label": 0}
    elif category == "missing_piece":
        if idx % 2:
            with_estimate = False
        else:
            photos = []
        expected = {"decision": "undetermined", "route": "human_review", "citations": ["C-03"], "fraud_label": None}
    elif category == "corrupt_file":
        if idx % 2:
            bad = FILES / f"{case_id}-photo.png"
            bad.write_bytes(b"\x89PNG\r\n\x1a\n this is not an image")
            photos = [bad]
        else:
            with_estimate = False
            bad = FILES / f"{case_id}-estimate.pdf"
            bad.write_bytes(b"%PDF-1.4 corrupted")
            photos = [LEFT_PHOTO, bad]
        expected = {"decision": "undetermined", "route": "human_review", "citations": ["C-03"], "fraud_label": None}
    elif category == "type_contradiction":
        description = rng.choice(CONTRADICTION_DESCRIPTIONS)
        expected = {"decision": "undetermined", "route": "human_review", "citations": ["C-04"], "fraud_label": 0}
    elif category == "photo_no_damage":
        description, photos = rng.choice(FRONT_DESCRIPTIONS), [FRONT_CLEAR_PHOTO]
        zone = "pare-chocs avant"
        expected = {"decision": "undetermined", "route": "human_review", "citations": ["C-04"], "fraud_label": 0,
                    "requires_vision": True}

    if expected["decision"] == "covered":
        expected["eligible_amount_eur"] = max(0.0, min(claimed, estimate) - deductible)
    attachments = [rel(p) for p in photos]
    if with_estimate:
        attachments.append(rel(estimate_file(case_id, estimate, est_date, zone)))
    expected.update(category=category, split="dev" if idx % 2 == 0 else "test")
    return {"claim_id": case_id, "policy_id": policy_id,
            "incident": {"date": incident.isoformat(), "type": inc_type, "description": description},
            "estimated_amount_eur": claimed, "attachments": attachments, "reported_by": "policyholder",
            "expected": expected}


CATEGORIES = ["clean", "below_deductible", "inflated_amount", "estimate_before", "out_of_period", "mechanical",
              "no_collision_cover", "missing_piece", "corrupt_file", "type_contradiction", "photo_no_damage"]


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    FILES.mkdir(parents=True)
    rng = random.Random(SEED)
    cases = [make_case(rng, cat, i) for cat in CATEGORIES for i in range(PER_CATEGORY)]
    for case in cases:
        (OUT / f"{case['claim_id']}.json").write_text(json.dumps(case, indent=2, ensure_ascii=False),
                                                       encoding="utf-8")
    by_split = {s: sum(c["expected"]["split"] == s for c in cases) for s in ("dev", "test")}
    print(f"{len(cases)} cases written to {OUT} ({by_split})")


if __name__ == "__main__":
    main()
