"""Vision models.

Two interfaces are used by the vision agent (vericlaim/nodes/vision_agent.py):

1. ZoneModel  - CLIP zero-shot (openai/clip-vit-base-patch32), no training.
   predict(rgb) -> ZonePrediction(zone, damaged, confidence, probs)
   * view: front | rear | side. CLIP cannot tell left from right on a profile
     view (mirror effect), so a side view returns zone="side", which the
     consistency auditor treats as compatible with "left" and "right".
   * damaged: the image is cut into 9 overlapping tiles; P(damaged) is the
     max over the tiles, so a small damaged area is not
     diluted by the rest of the car.
   Prompts and thresholds were chosen on the vision dev set only
   (eval/vision_eval.py); accuracy is reported on a separate test set.

2. DamageModel - CNN fine-tuned on VehiDE (damage types + severity).
   Not trained yet: load_damage_model() returns None and the pipeline runs
   without damage types / photo severity.

Both receive an RGB numpy array (H, W, 3), uint8, and run on CPU.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Protocol

import numpy as np

from . import config


@dataclass
class DamagePrediction:
    damage_types: list[str]                      # VehiDE classes present (multi-label)
    severity: str                                # none | minor | moderate | major
    confidence: float                            # 0..1, used as evidence confidence
    probs: dict[str, float] = field(default_factory=dict)


@dataclass
class ZonePrediction:
    zone: str                                    # front | rear | side | left | right | roof | unknown
    damaged: bool | None                         # None if undecided
    confidence: float                            # confidence of the damaged / intact answer
    probs: dict[str, float] = field(default_factory=dict)
    zone_confidence: float = 0.0


class DamageModel(Protocol):
    name: str

    def predict(self, image_rgb: np.ndarray) -> DamagePrediction: ...


class ZoneModel(Protocol):
    name: str

    def predict(self, image_rgb: np.ndarray) -> ZonePrediction: ...


# Prompts chosen on the dev set (eval/vision_eval.py). The synthetic claim
# illustrations mark damage as a red area, hence "marked in red".
VIEW_PROMPTS = {
    "front": ["front view of a car, headlights and windshield visible", "a car facing the camera"],
    "rear": ["rear view of a car, rear window, bumper and tail lights visible", "a car facing away from the camera"],
    "side": ["side view of a car, doors and both wheels visible", "a car seen from the side"],
}
DAMAGE_PROMPTS = {
    "damaged": [f"{t} a car with a damaged area marked in red" for t in ("a drawing of", "an illustration of", "a photo of")],
    "intact": [f"{t} a clean undamaged car" for t in ("a drawing of", "an illustration of", "a photo of")],
}


def tiles(img, grid: int = 3) -> list:
    """Overlapping crops covering the image (each 1/2 of width and height for grid=3)."""
    W, H = img.size
    w, h = W * 2 // (grid + 1), H * 2 // (grid + 1)
    out = []
    for i in range(grid):
        for j in range(grid):
            x, y = i * (W - w) // (grid - 1), j * (H - h) // (grid - 1)
            out.append(img.crop((x, y, x + w, y + h)))
    return out


class ClipZoneModel:
    name = "clip-vit-base-patch32-zero-shot"

    def __init__(self, model_id: str = config.VISION_CLIP_MODEL):
        import torch
        from transformers import CLIPModel, CLIPProcessor

        torch.set_num_threads(config.TORCH_THREADS)
        self.torch = torch
        self.model = CLIPModel.from_pretrained(model_id).eval()
        self.proc = CLIPProcessor.from_pretrained(model_id)
        self.views = self._classes(VIEW_PROMPTS)
        self.damage = self._classes(DAMAGE_PROMPTS)

    @staticmethod
    def _feat(out):
        return getattr(out, "pooler_output", out)      # transformers 5 returns an output object

    def _classes(self, prompts: dict[str, list[str]]):
        names, embs = [], []
        for name, phrases in prompts.items():
            t = self.proc(text=phrases, return_tensors="pt", padding=True)
            with self.torch.no_grad():
                e = self._feat(self.model.get_text_features(**t))
            e = e / e.norm(dim=-1, keepdim=True)
            e = e.mean(0)
            names.append(name)
            embs.append(e / e.norm())
        return names, self.torch.stack(embs)

    def _images(self, imgs):
        with self.torch.no_grad():
            f = self._feat(self.model.get_image_features(**self.proc(images=imgs, return_tensors="pt")))
        return f / f.norm(dim=-1, keepdim=True)

    @staticmethod
    def _softmax(f, classes):
        names, embs = classes
        return (100 * f @ embs.T).softmax(-1), names

    def predict(self, image_rgb: np.ndarray) -> ZonePrediction:
        from PIL import Image

        img = Image.fromarray(image_rgb)
        feats = self._images([img] + tiles(img))
        view_p, view_names = self._softmax(feats[:1], self.views)
        view_p = view_p[0]
        k = int(view_p.argmax())
        zone_conf = float(view_p[k])
        zone = view_names[k] if zone_conf >= config.VISION_VIEW_MIN_PROB else "unknown"

        dmg_p, _ = self._softmax(feats[1:], self.damage)        # tiles only (dev set choice)
        p_damaged = float(dmg_p[:, 0].max())
        damaged = p_damaged > config.VISION_DAMAGE_THRESHOLD
        confidence = p_damaged if damaged else 1 - p_damaged
        probs = {f"view_{n}": round(float(p), 3) for n, p in zip(view_names, view_p)}
        probs["damaged"] = round(p_damaged, 3)
        return ZonePrediction(zone=zone, damaged=damaged, confidence=round(confidence, 3), probs=probs,
                              zone_confidence=round(zone_conf, 3))


_zone_model: ZoneModel | None = None
_zone_error: str | None = None
_lock = threading.Lock()


def load_damage_model() -> DamageModel | None:
    """VehiDE CNN: not trained yet (training/vision/README.md)."""
    return None


def load_zone_model() -> ZoneModel | None:
    """CLIP zero-shot, from the local Hugging Face cache. None if unavailable or disabled."""
    global _zone_model, _zone_error
    if not config.VISION_ENABLED:
        return None
    with _lock:
        if _zone_model is None and _zone_error is None:
            try:
                with config.MODEL_LOAD_LOCK:
                    _zone_model = ClipZoneModel()
            except Exception as exc:              # model not downloaded, no torch, ...
                _zone_error = f"{type(exc).__name__}: {exc}"
        return _zone_model


def zone_model_error() -> str | None:
    return _zone_error
