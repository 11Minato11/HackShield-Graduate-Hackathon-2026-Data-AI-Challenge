"""Multi-head description encoder, shared by training and inference.

    shared encoder -> mean pooling -> 4 linear heads (event_type, zone, severity, vague)
"""

from __future__ import annotations

import json
from pathlib import Path

import torch
from torch import nn

from .schemas import EventType, Severity, Zone

HEADS = {
    "event_type": [e.value for e in EventType],
    "zone": [z.value for z in Zone],
    "severity": [s.value for s in Severity],
    "vague": ["false", "true"],
}


class MultiHeadEncoder(nn.Module):
    def __init__(self, encoder_name: str, dropout: float = 0.1, pretrained: bool = True,
                 encoder_config: dict | None = None):
        super().__init__()
        from transformers import AutoConfig, AutoModel

        if pretrained:
            self.encoder = AutoModel.from_pretrained(encoder_name)
        elif encoder_config:  # inference, fully offline: architecture shipped with the model
            cfg = dict(encoder_config)
            self.encoder = AutoModel.from_config(AutoConfig.for_model(cfg.pop("model_type"), **cfg))
        else:  # inference: architecture fetched from the Hugging Face cache, weights from model.pt
            self.encoder = AutoModel.from_config(AutoConfig.from_pretrained(encoder_name))
        hidden = self.encoder.config.hidden_size
        self.dropout = nn.Dropout(dropout)
        self.heads = nn.ModuleDict({h: nn.Linear(hidden, len(labels)) for h, labels in HEADS.items()})

    def forward(self, input_ids, attention_mask):
        out = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        mask = attention_mask.unsqueeze(-1).to(out.dtype)
        pooled = (out * mask).sum(1) / mask.sum(1).clamp(min=1e-6)
        pooled = self.dropout(pooled)
        return {h: head(pooled) for h, head in self.heads.items()}


class DescriptionPredictor:
    """Loads a trained model directory (model.pt + tokenizer + config.json) on CPU."""

    def __init__(self, model_dir: Path, threads: int = 4):
        from transformers import AutoTokenizer

        torch.set_num_threads(threads)
        cfg = json.loads((model_dir / "config.json").read_text(encoding="utf-8"))
        self.max_len = cfg.get("max_len", 96)
        self.encoder_name = cfg["encoder"]
        self.tokenizer = AutoTokenizer.from_pretrained(model_dir)
        enc_cfg_file = model_dir / "encoder_config.json"
        enc_cfg = json.loads(enc_cfg_file.read_text(encoding="utf-8")) if enc_cfg_file.exists() else None
        self.model = MultiHeadEncoder(cfg["encoder"], pretrained=False, encoder_config=enc_cfg)
        # weights may be stored in fp16 (release zip): copy_ casts them back to fp32 for CPU inference
        self.model.load_state_dict(torch.load(model_dir / "model.pt", map_location="cpu"))
        self.model.float()
        self.model.eval()

    @torch.no_grad()
    def predict(self, text: str) -> dict[str, tuple[str, float]]:
        enc = self.tokenizer([text], truncation=True, max_length=self.max_len, return_tensors="pt")
        logits = self.model(enc["input_ids"], enc["attention_mask"])
        out = {}
        for head, labels in HEADS.items():
            probs = torch.softmax(logits[head][0].float(), -1)
            out[head] = (labels[int(probs.argmax())], round(float(probs.max()), 4))
        return out
