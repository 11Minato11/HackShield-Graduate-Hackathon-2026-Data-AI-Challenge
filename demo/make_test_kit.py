"""Build demo/kit-test/: one folder per scenario, ready to drop into the customer portal.

    python demo/make_test_kit.py [dossier_de_sortie]     (defaut : demo/kit-test, hors Git)

Each folder holds the files to upload and FICHE.txt (what to type, expected
result). If VehiDE is downloaded (data/vehide/raw), a few real photos from its
test split are copied to kit-test/photos-reelles-vehide/ (local only, never
pushed: VehiDE images stay out of Git) with what the vision models say.
"""

from __future__ import annotations

import json
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DEMO = ROOT / "demo"
KIT = Path(sys.argv[1]) if len(sys.argv) > 1 else DEMO / "kit-test"

TYPES = {"collision": "Collision", "theft": "Vol", "vandalism": "Vandalisme", "glass": "Bris de glace",
         "mechanical_failure": "Panne mécanique", "other": "Autre"}
DECISION = {"covered": "Couvert", "not_covered": "Non couvert", "undetermined": "Indéterminé"}
ROUTE = {"automatic": "Automatique", "human_review": "Revue humaine", "fraud_review": "Revue fraude"}
CLIENT = {"covered": "« Votre sinistre est pris en charge »", "not_covered": "« Votre sinistre n'est pas couvert »",
          "human_review": "« transmis à un gestionnaire »", "fraud_review": "« nécessite un examen complémentaire »"}


def slug(text: str) -> str:
    import re
    import unicodedata
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def scenarios() -> None:
    data = json.loads((DEMO / "scenarios.json").read_text(encoding="utf-8"))
    for s in data["scenarios"]:
        folder = KIT / f"{s['id']}-{slug(s['title'])}"
        folder.mkdir(parents=True, exist_ok=True)
        files = list(s.get("photos", [])) + ([s["estimate"]] if s.get("estimate") else [])
        for f in files:
            shutil.copy(DEMO / "files" / f, folder / f)
        exp = s["expected"]
        client = CLIENT[exp["route"]] if exp["decision"] == "undetermined" else CLIENT[exp["decision"]]
        lines = [
            f"{s['id']} - {s['title']}",
            "=" * 60,
            "",
            "A SAISIR DANS L'ESPACE CLIENT",
            f"  Contrat           : {s['policy_id']}",
            f"  Date du sinistre  : {s['date']}",
            f"  Type              : {TYPES.get(s['type'], s['type'])}",
            f"  Montant réclamé   : {s['amount']} EUR",
        ]
        if s.get("police_report") is not None:
            lines.append(f"  Plainte déposée   : {'oui (cocher la case)' if s['police_report'] else 'non (laisser décoché)'}")
        lines += ["  Description (copier-coller) :", f"    {s['description']}", "",
                  "FICHIERS A DEPOSER (dans ce dossier)"]
        lines += [f"  - {f}" for f in files] or ["  (aucun)"]
        if s.get("live_checks"):
            lines += ["", "VERIFICATION EN DIRECT ATTENDUE"] + [f"  - {c}" for c in s["live_checks"]]
        lines += ["", "RESULTAT ATTENDU",
                  f"  Client       : {client}",
                  f"  Gestionnaire : {DECISION[exp['decision']]} / {ROUTE[exp['route']]}"]
        if "amount" in exp:
            lines.append(f"  Montant      : {exp['amount']} EUR")
        if exp.get("citation"):
            lines.append(f"  Clause citée : {exp['citation']}")
        lines += ["", "Astuce : barre latérale « Mode démonstration » -> choisir le scénario -> Charger,",
                  "pour remplir le formulaire et joindre les fichiers automatiquement."]
        (folder / "FICHE.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(data['scenarios'])} scénarios -> {KIT}")


def real_photos(per_class: int = 1) -> None:
    raw = ROOT / "data" / "vehide" / "raw"
    labels = ROOT / "data" / "vehide" / "cache" / "labels.json"
    if not (raw.exists() and labels.exists()):
        print("VehiDE absent : pas de photos réelles (voir data/vehide/README.md)")
        return
    from vericlaim.nodes.vision_agent import analyse_image
    from vericlaim.schemas import Attachment

    out = KIT / "photos-reelles-vehide"
    out.mkdir(parents=True, exist_ok=True)
    meta = json.loads(labels.read_text(encoding="utf-8"))
    test = [r for r in meta["records"] if r["split"] == "test" and len(r["types"]) == 1]
    rng = random.Random(3)
    rng.shuffle(test)
    rows = ["PHOTOS REELLES (VehiDE, split de test, jamais vues a l'entrainement)",
            "Usage local uniquement : ne pas pousser ces images sur GitHub (licence, taille).",
            "A deposer comme photo dans l'espace client (par ex. avec le scénario S01) :",
            "la verification en direct affiche ce que voient CLIP (abime / intact) et le CNN (type, gravite).", ""]
    for cls in meta["classes"]:
        for r in [r for r in test if r["types"] == [cls]][:per_class]:
            src = raw / "validation" / "validation" / Path(r["file"]).name
            dst = out / f"{cls}-{Path(r['file']).name}"
            shutil.copy(src, dst)
            ev = analyse_image(Attachment(path=str(dst), name=dst.name, kind="image"))
            a = ev.attributes
            pred = ", ".join(a.get("damage_types") or []) or "aucun type"
            ok = "OK " if a.get("damage_types") and cls in a["damage_types"] else "ECART"
            rows.append(f"{dst.name}\n  verite terrain : {cls}, gravite {r['severity']}\n"
                        f"  modele         : abime={a.get('damaged')} (conf {ev.confidence:.2f}), types={pred}, "
                        f"gravite {a.get('severity')}  [{ok}]")
    (out / "LISEZMOI.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"photos réelles -> {out}")


if __name__ == "__main__":
    scenarios()
    real_photos()
