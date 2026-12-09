"""Node 2c - Estimate (devis) agent (PLAN 7.4). Deterministic: regex + a zone
dictionary. Reads .txt and .pdf (pdfplumber).

Errors are explicit: nothing found -> extraction_failed (confidence 0);
two different amounts -> ambiguous (confidence 0.5, so Q5 sends to a human).
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from pathlib import Path

from ..schemas import Attachment, Evidence

AMOUNT_PATTERNS = [
    r"montant\s+total\s+ttc\s*:?\s*([\d\s.,]+)\s*(?:eur|€)",
    r"total\s+(?:amount\s+)?(?:incl\.?\s*vat|ttc)?\s*:?\s*([\d\s.,]+)\s*(?:eur|€)",
]
DATE_PATTERNS = [
    (r"date\s+du\s+devis\s*:?\s*(\d{4}-\d{2}-\d{2})", "%Y-%m-%d"),
    (r"date\s+du\s+devis\s*:?\s*(\d{2}/\d{2}/\d{4})", "%d/%m/%Y"),
    (r"estimate\s+date\s*:?\s*(\d{4}-\d{2}-\d{2})", "%Y-%m-%d"),
]
ZONE_LINE = r"^\s*zone\s*:?\s*(.+)$"

# Side words win over front/rear: "aile avant gauche" is a LEFT side damage.
SIDE_WORDS = {"left": ["gauche", "left"], "right": ["droite", "droit", "right"]}
AXIS_WORDS = {
    "front": ["avant", "front", "capot", "calandre", "pare-brise", "parebrise", "hood", "bonnet", "windshield"],
    "rear": ["arriere", "rear", "coffre", "hayon", "lunette", "trunk", "boot", "tailgate"],
    "roof": ["toit", "pavillon", "roof"],
}


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def parse_amount(raw: str) -> float | None:
    """'1 850,00' -> 1850.0 ; '1,850.00' -> 1850.0 ; '1.850,00' -> 1850.0 ; '1850' -> 1850.0"""
    s = raw.strip().replace(" ", " ").replace(" ", "")
    if not s or not any(c.isdigit() for c in s):
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if len(s.split(",")[-1]) == 2 else s.replace(",", "")
    elif s.count(".") == 1 and len(s.split(".")[-1]) == 3:
        s = s.replace(".", "")          # 1.850 = thousands separator
    try:
        return float(s)
    except ValueError:
        return None


def map_zone(text: str) -> str:
    t = _norm(text)
    words = set(re.findall(r"[a-z-]+", t))
    for zone, keys in SIDE_WORDS.items():
        if words & set(keys):
            return zone
    for zone, keys in AXIS_WORDS.items():
        if any(k in t for k in keys):
            return zone
    return "unknown"


def read_text(att: Attachment) -> str:
    path = Path(att.path)
    if path.suffix.lower() == ".pdf":
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)
    return path.read_text(encoding="utf-8", errors="replace")


def _find_line(lines: list[str], pattern: str) -> tuple[int, re.Match] | tuple[None, None]:
    for i, line in enumerate(lines, 1):
        m = re.search(pattern, _norm(line))
        if m:
            return i, m
    return None, None


def extract_estimate(att: Attachment) -> dict:
    """Structured extraction with line numbers, used for evidence and for the UI highlight."""
    text = read_text(att)
    lines = text.splitlines()
    norm = _norm(text)
    out: dict = {"file": att.name, "status": "ok"}

    amounts = []
    for pat in AMOUNT_PATTERNS:
        amounts += [parse_amount(m) for m in re.findall(pat, norm)]
    amounts = sorted({a for a in amounts if a is not None})
    if len(amounts) == 1:
        line_no, _ = _find_line(lines, AMOUNT_PATTERNS[0])
        if line_no is None:
            line_no, _ = _find_line(lines, AMOUNT_PATTERNS[1])
        out.update(amount_eur=amounts[0], amount_line=line_no, amount_confidence=0.99)
    elif len(amounts) > 1:
        out.update(amount_eur=amounts[-1], amount_candidates=amounts, amount_line=None,
                   amount_confidence=0.5, status="ambiguous")
    else:
        out.update(amount_eur=None, amount_confidence=0.0, status="extraction_failed")

    for pat, fmt in DATE_PATTERNS:
        line_no, m = _find_line(lines, pat)
        if m:
            from datetime import datetime
            try:
                out.update(estimate_date=datetime.strptime(m.group(1), fmt).date().isoformat(), date_line=line_no)
            except ValueError:
                continue
            break

    line_no, m = _find_line(lines, ZONE_LINE)
    if m:
        raw_zone = lines[line_no - 1].split(":", 1)[-1].strip()
        out.update(zone_text=raw_zone, zone=map_zone(raw_zone), zone_line=line_no)
    else:
        out.update(zone_text=None, zone="unknown", zone_line=None)
    return out


def estimate_evidences(documents: list[Attachment]) -> tuple[list[Evidence], list[dict]]:
    """Evidence for the first document that contains an amount (the estimate)."""
    extractions = [extract_estimate(d) for d in documents]
    evidences: list[Evidence] = []
    main = next((x for x in extractions if x.get("amount_eur") is not None), extractions[0] if extractions else None)
    if main is None:
        return evidences, extractions
    f = main["file"]
    if main.get("amount_eur") is not None:
        cands = main.get("amount_candidates")
        evidences.append(Evidence(
            evidence_id="ev-pdf-estimate-amount", source_type="pdf",
            source_ref=f"{f}#L{main.get('amount_line') or '?'}",
            claim=(f"Le devis indique un montant de {main['amount_eur']:.0f} EUR TTC." if not cands else
                   f"Le devis contient plusieurs montants ({', '.join(f'{a:.0f}' for a in cands)} EUR) : ambigu."),
            confidence=main["amount_confidence"],
            attributes={"amount_eur": main["amount_eur"], "status": main["status"],
                        **({"candidates": cands} if cands else {})}))
    else:
        evidences.append(Evidence(
            evidence_id="ev-pdf-estimate-amount", source_type="pdf", source_ref=f"{f}#?",
            claim="Aucun montant n'a pu etre extrait du devis.", confidence=0.0,
            attributes={"amount_eur": None, "status": "extraction_failed"}))
    if main.get("estimate_date"):
        evidences.append(Evidence(
            evidence_id="ev-pdf-estimate-date", source_type="pdf", source_ref=f"{f}#L{main['date_line']}",
            claim=f"Le devis est date du {main['estimate_date']}.", confidence=0.99,
            attributes={"estimate_date": main["estimate_date"]}))
    if main.get("zone_text"):
        evidences.append(Evidence(
            evidence_id="ev-pdf-estimate-zone", source_type="pdf", source_ref=f"{f}#L{main['zone_line']}",
            claim=f"Le devis porte sur : {main['zone_text']} (zone '{main['zone']}').",
            confidence=0.95 if main["zone"] != "unknown" else 0.5,
            attributes={"zone": main["zone"], "zone_text": main["zone_text"]}))
    return evidences, extractions


def parse_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None
