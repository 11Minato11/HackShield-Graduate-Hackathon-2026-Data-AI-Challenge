"""Vision models.

Two interfaces are used by the vision agent (vericlaim/nodes/vision_agent.py):

1. ZoneModel  - CLIP (openai/clip-vit-base-patch32).
   predict(rgb, photo) -> ZonePrediction(zone, damaged, confidence, probs)
   * drawings (photo=False): zero-shot prompts, no training (below).
   * real photos (photo=True): CLIP stays frozen; a linear probe trained on
     labelled real photos (training/vision/train_clip_probe.py, weights in
     models/vision/clip_probe/probe.json) decides damaged / intact. No view is
     learned on photos (no labelled data): zone="unknown".
   * view: front | rear | side. CLIP cannot tell left from right on a profile
     view (mirror effect), so a side view returns zone="side", which the
     consistency auditor treats as compatible with "left" and "right".
   * damaged: the image is cut into 9 overlapping tiles; P(damaged) is the
     max over the tiles, so a small damaged area is not
     diluted by the rest of the car.
   Prompts and thresholds were chosen on the vision dev set only
   (eval/vision_eval.py); accuracy is reported on a separate test set.

2. DamageModel - EfficientNet-B0 fine-tuned on VehiDE (7 damage types,
   multi-label + severity minor / moderate / major). Trained on real photos
   (training/vision/train_vehide_cnn.py); weights in models/vision/vehide_cnn/
   (not in Git). Without them the pipeline runs without damage types.

All receive an RGB numpy array (H, W, 3), uint8, and run on CPU.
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

    def predict(self, image_rgb: np.ndarray, photo: bool = False) -> ZonePrediction: ...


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

    def __init__(self, model_id: str = config.VISION_CLIP_MODEL, probe: bool = True):
        import json

        import torch
        from transformers import CLIPModel, CLIPProcessor

        torch.set_num_threads(config.TORCH_THREADS)
        self.torch = torch
        source = config.local_or_hub(model_id)
        self.model = CLIPModel.from_pretrained(source).eval()
        self.proc = CLIPProcessor.from_pretrained(source)
        self.views = self._classes(VIEW_PROMPTS)
        self.damage = self._classes(DAMAGE_PROMPTS)
        # Linear probes for real photos (training/vision/train_clip_probe.py)
        self.probe = None
        f = config.ROOT / "models" / "vision" / "clip_probe" / "probe.json"
        if probe and f.exists():
            self.probe = json.loads(f.read_text(encoding="utf-8"))
            self.name = "clip-vit-base-patch32 + probe photos"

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

    def _probe(self, task: str, f) -> dict[str, float]:
        head = self.probe[task]
        logits = np.asarray(head["coef"]) @ f + np.asarray(head["intercept"])
        if len(head["classes"]) == 2:                          # sklearn binary: one logit for classes[1]
            p1 = 1 / (1 + np.exp(-logits[0]))
            return {head["classes"][0]: 1 - p1, head["classes"][1]: p1}
        e = np.exp(logits - logits.max())
        return dict(zip(head["classes"], e / e.sum()))

    def predict_photo(self, img) -> ZonePrediction:
        f = self._images([img])[0].numpy()
        if "view" in self.probe:
            view = self._probe("view", f)
            zone, zone_conf = max(view.items(), key=lambda kv: kv[1])
            zone = zone if zone_conf >= config.VISION_VIEW_MIN_PROB else "unknown"
        else:                                                   # no labelled views: no view on photos
            view, zone, zone_conf = {}, "unknown", 0.0
        p_damaged = float(self._probe("damage", f)["damaged"])
        damaged = p_damaged > config.VISION_DAMAGE_THRESHOLD
        probs = {f"view_{n}": round(float(v), 3) for n, v in view.items()}
        probs["damaged"] = round(p_damaged, 3)
        return ZonePrediction(zone=zone, damaged=damaged,
                              confidence=round(p_damaged if damaged else 1 - p_damaged, 3), probs=probs,
                              zone_confidence=round(float(zone_conf), 3))

    def predict(self, image_rgb: np.ndarray, photo: bool = False) -> ZonePrediction:
        from PIL import Image

        img = Image.fromarray(image_rgb)
        if photo and self.probe:
            return self.predict_photo(img)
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


class VehideCnn:
    """EfficientNet-B0 fine-tuned on VehiDE (training/vision/train_vehide_cnn.py).

    Trained on real photos of damaged cars only: it names the damage types and
    the severity of a damaged area, it does not decide damaged / intact (CLIP
    does, VehiDE has no intact car).
    """

    name = "efficientnet-b0-vehide"

    def __init__(self, folder):
        import json

        import torch
        from torch import nn
        import timm

        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        self.torch, self.meta = torch, meta
        self.classes, self.severities, self.thresholds = meta["classes"], meta["severities"], meta["thresholds"]

        class Net(nn.Module):
            def __init__(self):
                super().__init__()
                self.backbone = timm.create_model(meta["arch"], pretrained=False, num_classes=0)
                self.drop = nn.Dropout(0.3)
                self.types = nn.Linear(self.backbone.num_features, len(meta["classes"]))
                self.severity = nn.Linear(self.backbone.num_features, len(meta["severities"]))

            def forward(self, x):
                f = self.backbone(x)
                return self.types(f), self.severity(f)

        torch.set_num_threads(config.TORCH_THREADS)
        self.model = Net()
        self.model.load_state_dict(torch.load(folder / "model.pt", map_location="cpu"))
        self.model.eval()

    def predict(self, image_rgb: np.ndarray) -> DamagePrediction:
        from PIL import Image

        img = Image.fromarray(image_rgb)
        size = self.meta["img"]
        w, h = img.size
        s = size / min(w, h)
        img = img.resize((max(size, round(w * s)), max(size, round(h * s))))
        w, h = img.size
        left, top = (w - size) // 2, (h - size) // 2
        x = np.asarray(img.crop((left, top, left + size, top + size)), dtype=np.float32) / 255.0
        x = (x - np.array(self.meta["mean"], dtype=np.float32)) / np.array(self.meta["std"], dtype=np.float32)
        x = self.torch.from_numpy(x.transpose(2, 0, 1)).unsqueeze(0)
        with self.torch.no_grad():
            t, sv = self.model(x)
        p = self.torch.sigmoid(t)[0].numpy()
        sp = sv.softmax(-1)[0].numpy()
        types = [c for c, pi, th in zip(self.classes, p, self.thresholds) if pi >= th]
        k = int(sp.argmax())
        probs = {c: round(float(pi), 3) for c, pi in zip(self.classes, p)}
        probs.update({f"severity_{n}": round(float(v), 3) for n, v in zip(self.severities, sp)})
        return DamagePrediction(damage_types=types, severity=self.severities[k], confidence=round(float(sp[k]), 3),
                                probs=probs)


_damage_model: DamageModel | None = None
_damage_error: str | None = None


def load_damage_model() -> DamageModel | None:
    """VehiDE CNN from models/vision/vehide_cnn/ (python scripts/download_models.py). None if absent."""
    global _damage_model, _damage_error
    if not config.VISION_ENABLED:
        return None
    folder = config.ROOT / "models" / "vision" / "vehide_cnn"
    with _lock:
        if _damage_model is None and _damage_error is None:
            if not (folder / "model.pt").exists():
                _damage_error = f"model not found in {folder}"
            else:
                try:
                    with config.MODEL_LOAD_LOCK:
                        _damage_model = VehideCnn(folder)
                except Exception as exc:
                    _damage_error = f"{type(exc).__name__}: {exc}"
        return _damage_model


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
