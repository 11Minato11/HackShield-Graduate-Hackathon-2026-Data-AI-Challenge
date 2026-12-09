"""Vision models - TO BE IMPLEMENTED BY THE VISION TEAMMATE.

The rest of the pipeline only depends on the two small interfaces below.
Until they are implemented, `load_damage_model()` and `load_zone_model()`
return None and the vision agent emits "model_unavailable" evidence
(confidence 0): the pipeline keeps running, image evidence is simply not
used for consistency checks.

What to deliver (PLAN_HACKATHON.md, sections 5.1, 7.5 and 10.3):

1. DamageModel - CNN (timm ResNet50 / EfficientNet) fine-tuned on VehiDE.
   Training: training/vision/ (notebook / script, Kaggle GPU).
   Weights:  models/vision/vehide_cnn/ (not in Git, > 100 MB).
   predict() -> DamagePrediction(damage_types=[...], severity=..., probs={...})
   severity must be one of: none, minor, moderate, major
   ("none" needs the extra "undamaged car" class, see plan 10.3 step 4).

2. ZoneModel - CLIP zero-shot (openai/clip-vit-base-patch32), no training.
   predict() -> ZonePrediction(zone=..., damaged=bool, probs={...})
   zone must be one of: front, rear, left, right, roof, unknown
   Prompts suggested in the plan (7.5): "a photo of the front of a car", ...,
   "a photo of an undamaged car" / "a photo of a damaged car".
   Return zone="unknown" when the top probability is below 0.6 (same rule as
   the description encoder: unknown never triggers an inconsistency).

Both receive an RGB numpy array (H, W, 3), uint8. Load models once (they are
cached by the vision agent) and run on CPU by default.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

import numpy as np


@dataclass
class DamagePrediction:
    damage_types: list[str]                      # VehiDE classes present (multi-label)
    severity: str                                # none | minor | moderate | major
    confidence: float                            # 0..1, used as evidence confidence
    probs: dict[str, float] = field(default_factory=dict)


@dataclass
class ZonePrediction:
    zone: str                                    # front | rear | left | right | roof | unknown
    damaged: bool | None                         # None if undecided
    confidence: float
    probs: dict[str, float] = field(default_factory=dict)


class DamageModel(Protocol):
    name: str

    def predict(self, image_rgb: np.ndarray) -> DamagePrediction: ...


class ZoneModel(Protocol):
    name: str

    def predict(self, image_rgb: np.ndarray) -> ZonePrediction: ...


def load_damage_model() -> DamageModel | None:
    """TODO (vision teammate): return the fine-tuned VehiDE CNN, e.g.

        from pathlib import Path
        weights = Path("models/vision/vehide_cnn/model.pt")
        if not weights.exists():
            return None
        return VehideCnn(weights)        # class implementing DamageModel

    Returning None keeps the pipeline running without image analysis.
    """
    return None


def load_zone_model() -> ZoneModel | None:
    """TODO (vision teammate): return the CLIP zero-shot zone classifier.

    Returning None keeps the pipeline running without image analysis.
    """
    return None
