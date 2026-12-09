"""Build the description dataset from the hand-authored files in
training/descriptions/*.psv (docs/PLAN_HACKATHON.md, section 10.1).

Each .psv file holds one event_type; each line is
    lang|zone|severity|vague(0/1)|text

The script (pure Python, runs in a second, no model involved):
  1. validates every line against vericlaim.schemas.DescriptionExample;
  2. removes duplicates;
  3. refuses any text too close to the official claim descriptions
     (they are kept as an untouched sanity check, never trained on);
  4. lints labels with lexical rules and prints suspicious lines;
  5. writes a stratified 80/20 train/val split.

Usage (from the repo root):
    python training/build_descriptions.py
"""

from __future__ import annotations

import collections
import json
import random
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vericlaim.schemas import DescriptionExample  # noqa: E402

SRC_DIR = ROOT / "training" / "descriptions"
OUT_DIR = ROOT / "data" / "generated"
SEED = 42
VAL_RATIO = 0.2
AUG_RATIO = 0.4  # share of French examples that get an accent-free copy

OFFICIAL_CLAIM_FILES = [
    ROOT / "data" / "synthetic-dataset" / "claims.json",
    ROOT / "data" / "sample-claim" / "claim.json",
]


def normalize(text: str) -> str:
    text = text.lower().replace("’", "'").replace("‘", "'")
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


def tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", normalize(text)))


# ---------------------------------------------------------------- lint rules

ZONE_PATTERNS = {
    "front": r"\b(l'avant|a l'avant|par l'avant|avant du|(le|du) devant|(pare-?chocs?|partie|cote|face|phares?|feux?) avant"
             r"|capot|calandre|pare-?brise|front|frontal|head-on|hood|bonnet|grille|headlights?|windshield|windscreen)\b",
    "rear": r"\b(l'arriere|a l'arriere|par l'arriere|arriere du|(pare-?chocs?|partie|cote|trappe|feux?|lunette) arriere"
            r"|choc arriere|coffre|hayon|rear|back of|behind|trunk|boot|tailgate|tail ?lights?)\b",
    "left": r"\b(gauche|left)\b",
    "right": r"\b(droite?s?|right)\b",
    "roof": r"\b(toit|roof|sunroof)\b",
}
HEDGES = (r"\b(je crois|je pense|il me semble|il semble|apparemment|peut-etre|je ne sais|ne suis plus sur|pas sur"
          r"|suppose|supposee?|allegue|presume|presumee?|aurait|auraient|serait|seraient|selon l'assure|selon le"
          r"|d'apres|non confirme|non verifie|i think|i believe|apparently|it seems|allegedly|alleged|not sure|maybe"
          r"|perhaps|supposedly|presumably|reportedly|suspected|unconfirmed|unverified|not verified|according to|claims"
          r"|no witness|nobody saw|unwitnessed|pending|not yet|sans temoin|incertain|pas encore|en attente|don't remember"
          r"|don't know|i'm not sure)\b")


def lint(ex: dict) -> list[str]:
    t = normalize(ex["text"])
    found = {z for z, pat in ZONE_PATTERNS.items() if re.search(pat, t)}
    issues = []
    zone = ex["zone"]
    if zone == "unknown" and found:
        issues.append(f"zone=unknown but mentions {sorted(found)}")
    if zone in ("left", "right", "roof") and zone not in found:
        issues.append(f"zone={zone} not mentioned")
    if zone in ("front", "rear") and zone not in found:
        issues.append(f"zone={zone} not mentioned")
    if zone in ("front", "rear") and found & {"left", "right"}:
        issues.append(f"zone={zone} but a side is mentioned")
    hedge = re.search(HEDGES, t) is not None
    if ex["vague"] and not hedge:
        issues.append("vague=true without hedge word")
    if not ex["vague"] and hedge:
        issues.append("vague=false but hedge word present")
    return issues


# ---------------------------------------------------------------- build

def load_official_descriptions() -> list[str]:
    out = []
    for path in OFFICIAL_CLAIM_FILES:
        data = json.loads(path.read_text(encoding="utf-8"))
        claims = data if isinstance(data, list) else data.get("claims", [data])
        for claim in claims:
            desc = (claim.get("incident") or {}).get("description") or claim.get("description")
            if desc:
                out.append(desc)
    return out


def read_sources() -> tuple[list[dict], list[str]]:
    rows, errors = [], []
    for path in sorted(SRC_DIR.glob("*.psv")):
        event_type = path.name.split(".")[0]  # collision.psv, collision.formal.psv -> collision
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.split("|", 4)
            if len(parts) != 5:
                errors.append(f"{path.name}:{n} malformed line")
                continue
            lang, zone, severity, vague, text = parts
            try:
                ex = DescriptionExample(text=text, lang=lang, event_type=event_type, zone=zone,
                                        severity=severity, vague=vague.strip() == "1",
                                        source="hand-authored", series_id=f"{path.stem}:{n}",
                                        generator="claude-opus-5-5")
            except ValueError as exc:
                errors.append(f"{path.name}:{n} {exc.errors()[0]['msg']}")
                continue
            rows.append(ex.model_dump())
    return rows, errors


def stratified_split(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    rng = random.Random(SEED)
    groups = collections.defaultdict(list)
    for r in rows:
        groups[(r["event_type"], r["lang"])].append(r)
    train, val = [], []
    for key in sorted(groups):
        items = groups[key]
        rng.shuffle(items)
        k = round(len(items) * VAL_RATIO)
        val += items[:k]
        train += items[k:]
    rng.shuffle(train)
    rng.shuffle(val)
    return train, val


def strip_accents(text: str) -> str:
    text = text.replace("œ", "oe").replace("Œ", "Oe").replace("æ", "ae")
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


def augment_no_accents(rows: list[dict], rng: random.Random) -> list[dict]:
    """Accent-free copies of AUG_RATIO of the French examples, as customers often
    type without accents. Half of them are also lower-cased without the final dot
    (quick phone typing). Copies stay in the split of their original."""
    out = []
    for r in rows:
        if r["lang"] != "fr" or rng.random() >= AUG_RATIO:
            continue
        text = strip_accents(r["text"])
        if rng.random() < 0.5:
            text = text.lower().rstrip(".!")
        if text == r["text"]:
            continue
        out.append({**r, "text": text, "source": "augmented-no-accents",
                    "series_id": r["series_id"] + ":noacc"})
    return out


def distribution(rows: list[dict]) -> dict:
    return {h: dict(sorted(collections.Counter(str(r[h]).lower() for r in rows).items()))
            for h in ("event_type", "zone", "severity", "vague", "lang")}


def main() -> None:
    rows, errors = read_sources()

    seen, unique, duplicates = set(), [], 0
    for r in rows:
        key = re.sub(r"[^a-z0-9]", "", normalize(r["text"]))
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        unique.append(r)

    official = [tokens(d) for d in load_official_descriptions()]
    leaks = []
    for r in unique:
        tk = tokens(r["text"])
        for off in official:
            if len(tk & off) / max(1, len(tk | off)) >= 0.5:
                leaks.append(r["text"])
    if leaks:
        sys.exit("Too close to an official claim description (would leak the test cases):\n  "
                 + "\n  ".join(leaks))

    warnings = [(r["series_id"], issue, r["text"]) for r in unique for issue in lint(r)]

    train, val = stratified_split(unique)
    aug_rng = random.Random(SEED + 1)
    aug_train, aug_val = augment_no_accents(train, aug_rng), augment_no_accents(val, aug_rng)
    train, val = train + aug_train, val + aug_val
    aug_rng.shuffle(train)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, part in (("train", train), ("val", val)):
        with (OUT_DIR / f"descriptions_{name}.jsonl").open("w", encoding="utf-8") as f:
            for r in part:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    stats = {
        "source_lines": len(rows) + len(errors),
        "schema_errors": errors,
        "duplicates_removed": duplicates,
        "kept": len(unique),
        "augmented_no_accents": {"train": len(aug_train), "val": len(aug_val)},
        "train": len(train),
        "val": len(val),
        "lint_warnings": len(warnings),
        "distribution": distribution(unique),
    }
    (OUT_DIR / "descriptions_stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False),
                                                      encoding="utf-8")
    print(json.dumps(stats, indent=2, ensure_ascii=False))
    for sid, issue, text in warnings:
        print(f"LINT {sid}: {issue} | {text}")


if __name__ == "__main__":
    main()
