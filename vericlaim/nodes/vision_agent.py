"""Node 2d - Vision agent (PLAN 7.5).

Done here: image loading (SVG -> PNG when cairosvg is available), blur check
(variance of the Laplacian, photos only) and the evidence format.
Models: plugged in from vericlaim/vision_models.py (vision teammate). While
they are missing, each image yields a "model_unavailable" evidence with
confidence 0, which the consistency auditor ignores.

The SVG <desc> tag (which describes the expected answer) is never read.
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


def load_rgb(att: Attachment) -> tuple[np.ndarray | None, str]:
    """Return (RGB array or None, status)."""
    import cv2

    path = Path(att.path)
    data = path.read_bytes()
    if path.suffix.lower() == ".svg":
        try:
            import cairosvg  # optional dependency, see requirements.txt
        except ImportError:
            return None, "svg_render_unavailable"
        data = cairosvg.svg2png(bytestring=data, output_width=512)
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
        confs = []
        if damage_model:
            d = damage_model.predict(rgb)
            attrs.update(damage_types=d.damage_types, severity=d.severity, damage_probs=d.probs,
                         damage_model=damage_model.name)
            confs.append(d.confidence)
        if zone_model:
            z = zone_model.predict(rgb)
            attrs.update(zone=z.zone, damaged=z.damaged, zone_probs=z.probs, zone_model=zone_model.name)
            confs.append(z.confidence)
        confidence = round(min(confs), 3)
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
