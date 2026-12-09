"""Node 2d - Vision agent (PLAN 7.5).

Image loading, blur check (variance of the Laplacian, photos only), model
calls and the evidence format.

SVG illustrations are rendered to pixels after removing every <text>, <title>
and <desc> element: in the synthetic claims these spell out the answer
("aucun dommage notable"), and the model must judge the drawing only. The
renderer is cairosvg when installed, otherwise headless Chromium (Playwright)
with JavaScript disabled and every network request blocked.

Models come from vericlaim/vision_models.py (CLIP zero-shot for view and
damaged / intact on drawings; on real photos a linear probe trained on
labelled photos decides damaged / intact; the VehiDE CNN names the damage). Without a model, each
image yields a "model_unavailable" evidence with confidence 0, which the
consistency auditor ignores.
"""

from __future__ import annotations

import re
import threading
from pathlib import Path

import numpy as np

from .. import config
from ..schemas import Attachment, Evidence
from ..vision_models import load_damage_model, load_zone_model

_models = None
_lock = threading.Lock()


def get_models():
    global _models
    with _lock:
        if _models is None:
            _models = (load_damage_model(), load_zone_model())
        return _models


def image_slug(name: str) -> str:
    stem = Path(name).stem.lower()
    stem = re.sub(r"^(damage|photo|img|image)[-_]", "", stem)
    return re.sub(r"[^a-z0-9]+", "-", stem).strip("-") or "image"


_STRIP = re.compile(r"<(text|title|desc|script|foreignObject)\b[^>]*?(/>|>.*?</\1\s*>)", re.S | re.I)
_EVENTS = re.compile(r"\son\w+\s*=\s*(\"[^\"]*\"|'[^']*')", re.I)


def clean_svg(svg: str) -> str:
    """Drop text (it would give the answer away), scripts and event handlers."""
    return _EVENTS.sub("", _STRIP.sub("", svg))


def render_svg(svg: str) -> bytes | None:
    """SVG -> PNG bytes, or None when no renderer is available."""
    svg = clean_svg(svg)
    try:
        import cairosvg  # optional dependency, see requirements.txt
        return cairosvg.svg2png(bytestring=svg.encode("utf-8"), output_width=config.SVG_RENDER_WIDTH)
    except ImportError:
        pass
    except Exception:
        return None
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    m = re.search(r'viewBox="\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', svg)
    w, h = (float(m.group(1)), float(m.group(2))) if m else (1200.0, 700.0)
    width = config.SVG_RENDER_WIDTH
    height = max(1, round(width * h / w))
    svg = re.sub(r"<svg\b([^>]*)>", lambda g: "<svg" + re.sub(r'\s(width|height)="[^"]*"', "", g.group(1))
                 + f' width="{width}" height="{height}">', svg, count=1)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                ctx = browser.new_context(java_script_enabled=False, viewport={"width": width, "height": height})
                page = ctx.new_page()
                page.route("**/*", lambda route: route.abort())      # no network at all
                page.set_content(f'<body style="margin:0">{svg}</body>')
                return page.screenshot(type="png")
            finally:
                browser.close()
    except Exception:
        return None


def load_rgb(att: Attachment) -> tuple[np.ndarray | None, str]:
    """Return (RGB array or None, status)."""
    import cv2

    path = Path(att.path)
    data = path.read_bytes()
    if path.suffix.lower() == ".svg":
        data = render_svg(data.decode("utf-8", errors="replace"))
        if data is None:
            return None, "svg_render_unavailable"
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return None, "unreadable"
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB), "ok"


def blur_score(rgb: np.ndarray) -> float:
    import cv2
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def analyse_image(att: Attachment) -> Evidence:
    slug = image_slug(att.name)
    attrs: dict = {"file": att.name, "zone": "unknown", "severity": "unknown", "damaged": None,
                   "damage_types": []}
    rgb, status = load_rgb(att)
    if rgb is not None and Path(att.path).suffix.lower() != ".svg":
        score = blur_score(rgb)
        attrs["blur_variance"] = round(score, 1)
        if score < config.IMAGE_BLUR_THRESHOLD:
            status = "low_quality"

    damage_model, zone_model = get_models()
    confidence, sentence = 0.0, None
    if status == "ok" and (damage_model or zone_model):
        # The rules read "damaged" (CLIP): the evidence confidence is the
        # confidence of that answer. The CNN only describes a damaged area
        # (VehiDE has no intact car), so its output is kept only then.
        illustration = Path(att.path).suffix.lower() == ".svg"
        photo_probe = bool(getattr(zone_model, "probe", None)) and not illustration
        if zone_model:
            z = zone_model.predict(rgb, photo=not illustration)
            attrs.update(zone=z.zone, damaged=z.damaged, zone_probs=z.probs, zone_model=zone_model.name,
                         zone_confidence=getattr(z, "zone_confidence", z.confidence))
            confidence = z.confidence
        if zone_model and not illustration and not photo_probe and attrs["damaged"] is False:
            # CLIP's prompts were chosen on drawings; on real photos its
            # "intact" answer is not validated (VehiDE has no intact car and
            # missed 4 of 7 damaged test photos): undecided, never triggers R7.
            attrs["damaged"] = None
            attrs["damaged_note"] = "« intact » non validé sur photo réelle : laissé indécis"
        if zone_model and not illustration and attrs["zone"] != "unknown":
            # same reason for the view: a close-up of a rear bumper was read as
            # "front"; never compare an unvalidated view with the other pieces
            attrs["clip_view"] = attrs["zone"]
            attrs["zone"] = "unknown"
        if damage_model and illustration:
            # trained on real photos: a vector drawing is out of its domain
            attrs["damage_model_skipped"] = "illustration vectorielle, hors du domaine VehiDE (photos reelles)"
        if damage_model and not illustration and attrs["damaged"] is not False:
            d = damage_model.predict(rgb)
            attrs.update(damage_types=d.damage_types, severity=d.severity, severity_confidence=d.confidence,
                         damage_probs=d.probs, damage_model=damage_model.name)
            if not zone_model or attrs["damaged"] is None:
                confidence = d.confidence
        elif attrs["damaged"] is False:
            attrs["severity"] = "none"
        confidence = round(confidence, 3)
        if attrs["damaged"] is False:
            sentence = f"La photo {att.name} ne montre pas de dommage visible (zone '{attrs['zone']}')."
        else:
            sentence = (f"La photo {att.name} montre un dommage {attrs['severity']} "
                        f"({', '.join(attrs['damage_types']) or 'type non precise'}), zone '{attrs['zone']}'.")
    elif status == "ok" or status == "svg_render_unavailable":
        status = "model_unavailable" if status == "ok" else status
        sentence = f"La photo {att.name} n'a pas pu etre analysee automatiquement ({status})."
    elif status == "low_quality":
        sentence = f"La photo {att.name} est floue ou de mauvaise qualite : a reprendre."
    else:
        sentence = f"La photo {att.name} est illisible."

    attrs["status"] = status
    return Evidence(evidence_id=f"ev-image-{slug}-damage", source_type="image",
                    source_ref=f"{att.name}#full-image", claim=sentence,
                    confidence=confidence, attributes=attrs)


def vision_evidences(images: list[Attachment]) -> list[Evidence]:
    out, seen = [], set()
    for att in images:
        ev = analyse_image(att)
        if ev.evidence_id in seen:   # two files with the same slug
            ev.evidence_id = f"{ev.evidence_id}-{len(seen)}"
        seen.add(ev.evidence_id)
        out.append(ev)
    return out
