"""Node 2b - Description agent (PLAN 7.3).

Classifies the free-text description with the fine-tuned MiniLM encoder
(4 heads). A head whose top probability is below 0.6 answers "unknown":
an unknown value never triggers an inconsistency, it only lowers confidence.

If the model directory is missing, the agent still answers (all "unknown",
confidence 0, status model_unavailable): the pipeline keeps running.
"""

from __future__ import annotations

import threading
from pathlib import Path

from .. import config
from ..schemas import Claim, Evidence

_predictor = None
_lock = threading.Lock()
_load_error: str | None = None


def get_predictor():
    """Load the model once per process (thread-safe)."""
    global _predictor, _load_error
    with _lock:
        if _predictor is None and _load_error is None:
            model_dir = config.DESCRIPTION_MODEL_DIR
            if not (model_dir / "model.pt").exists():
                _load_error = f"model not found in {model_dir}"
            else:
                try:
                    from ..description_model import DescriptionPredictor
                    with config.MODEL_LOAD_LOCK:
                        _predictor = DescriptionPredictor(model_dir, threads=config.TORCH_THREADS)
                except Exception as exc:  # noqa: BLE001
                    _load_error = f"model failed to load: {exc}"
        return _predictor


def classify(text: str) -> dict:
    """Return {head: label, head_prob: p, head_raw: raw_label} + status."""
    predictor = get_predictor()
    if predictor is None:
        return {"status": "model_unavailable", "error": _load_error,
                "event_type": "unknown", "zone": "unknown", "severity": "unknown", "vague": "unknown"}
    raw = predictor.predict(text)
    out = {"status": "ok"}
    for head, (label, prob) in raw.items():
        accepted = prob >= config.DESCRIPTION_ABSTAIN_THRESHOLD
        value = label if accepted else "unknown"
        if head == "vague" and accepted:
            value = label == "true"
        out[head] = value
        out[f"{head}_prob"] = prob
        out[f"{head}_raw"] = label
    return out


def description_evidence(claim: Claim) -> Evidence | None:
    if not claim.description:
        return None
    attrs = classify(claim.description)
    probs = [attrs[f"{h}_prob"] for h in ("event_type", "zone", "severity", "vague") if f"{h}_prob" in attrs]
    accepted = [p for p in probs if p >= config.DESCRIPTION_ABSTAIN_THRESHOLD]
    confidence = round(sum(accepted) / len(accepted), 3) if accepted else 0.0
    if attrs["status"] != "ok":
        text = "La description n'a pas pu etre analysee (modele indisponible)."
    else:
        vague = attrs["vague"]
        text = (f"La description decrit un evenement '{attrs['event_type']}', zone '{attrs['zone']}', "
                f"gravite '{attrs['severity']}'"
                + ("; le recit est vague ou non confirme." if vague is True else "."))
    name = Path(claim.source_file).name if claim.source_file else "claim.json"
    return Evidence(evidence_id="ev-form-description", source_type="form",
                    source_ref=f"{name}#{claim.claim_id}/incident/description",
                    claim=text, confidence=confidence,
                    attributes={"text": claim.description, "model": "minilm-multihead", **attrs})
