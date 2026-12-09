"""Fine-tune a CNN on VehiDE (PLAN 5.1, 10.3 step 5).

    python training/vision/prepare_vehide.py      (once)
    python training/vision/train_vehide_cnn.py

Model: timm EfficientNet-B0 pre-trained on ImageNet, two heads on the pooled
features:
  * damage types, 7 classes, multi-label (BCE with positive weights);
  * severity, 3 classes (minor / moderate / major), from the damaged area share.

Protocol: weights on train; best epoch and per-class decision thresholds on
dev (10 % of the VehiDE train split); everything reported on test (the
official VehiDE validation split), never used for a choice.

Outputs: models/vision/vehide_cnn/{model.pt, meta.json}   (not in Git)
         results/metrics_vision_cnn.json
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms as T

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "vehide" / "cache"
OUT = ROOT / "models" / "vision" / "vehide_cnn"
METRICS = ROOT / "results" / "metrics_vision_cnn.json"
ARCH = "efficientnet_b0"
SEVERITIES = ["minor", "moderate", "major"]
EPOCHS, BATCH, LR, IMG = 12, 64, 6e-4, 224
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)


class VehiDE(Dataset):
    def __init__(self, records, classes, train: bool):
        self.records, self.classes = records, classes
        self.tf = T.Compose([T.RandomResizedCrop(IMG, scale=(0.6, 1.0)), T.RandomHorizontalFlip(),
                             T.ColorJitter(0.2, 0.2, 0.2), T.ToTensor(), T.Normalize(MEAN, STD)]) if train else \
            T.Compose([T.Resize(IMG), T.CenterCrop(IMG), T.ToTensor(), T.Normalize(MEAN, STD)])

    def __len__(self):
        return len(self.records)

    def __getitem__(self, i):
        r = self.records[i]
        x = self.tf(Image.open(CACHE / r["file"]).convert("RGB"))
        y = torch.tensor([c in r["types"] for c in self.classes], dtype=torch.float32)
        return x, y, SEVERITIES.index(r["severity"])


class DamageNet(nn.Module):
    def __init__(self, n_types: int, pretrained: bool = True):
        super().__init__()
        import timm
        self.backbone = timm.create_model(ARCH, pretrained=pretrained, num_classes=0)
        d = self.backbone.num_features
        self.drop = nn.Dropout(0.3)
        self.types = nn.Linear(d, n_types)
        self.severity = nn.Linear(d, len(SEVERITIES))

    def forward(self, x):
        f = self.drop(self.backbone(x))
        return self.types(f), self.severity(f)


def predict(model, loader, device):
    model.eval()
    P, Y, S, SY = [], [], [], []
    with torch.no_grad(), torch.autocast(device.type, enabled=device.type == "cuda"):
        for x, y, s in loader:
            t, sv = model(x.to(device, non_blocking=True))
            P.append(torch.sigmoid(t.float()).cpu()); Y.append(y); S.append(sv.float().softmax(-1).cpu()); SY.append(s)
    return torch.cat(P).numpy(), torch.cat(Y).numpy(), torch.cat(S).numpy(), torch.cat(SY).numpy()


def f1(pred, true):
    tp = float((pred & true).sum()); fp = float((pred & ~true).sum()); fn = float((~pred & true).sum())
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return (2 * p * r / (p + r) if p + r else 0.0), p, r


def type_scores(P, Y, thresholds, classes):
    out = {}
    for k, c in enumerate(classes):
        f, p, r = f1(P[:, k] >= thresholds[k], Y[:, k] > 0.5)
        out[c] = {"f1": round(f, 3), "precision": round(p, 3), "recall": round(r, 3), "support": int(Y[:, k].sum())}
    out["macro_f1"] = round(float(np.mean([v["f1"] for v in out.values()])), 3)
    return out


def severity_scores(S, SY):
    pred = S.argmax(1)
    per = [f1(pred == k, SY == k)[0] for k in range(len(SEVERITIES))]
    return {"accuracy": round(float((pred == SY).mean()), 3), "macro_f1": round(float(np.mean(per)), 3),
            "per_class_f1": dict(zip(SEVERITIES, [round(x, 3) for x in per]))}


def main() -> None:
    torch.manual_seed(0)
    meta = json.loads((CACHE / "labels.json").read_text(encoding="utf-8"))
    classes = meta["classes"]
    split = {s: [r for r in meta["records"] if r["split"] == s] for s in ("train", "dev", "test")}
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"device={device}  " + "  ".join(f"{k}={len(v)}" for k, v in split.items()), flush=True)

    loaders = {s: DataLoader(VehiDE(v, classes, s == "train"), batch_size=BATCH, shuffle=s == "train",
                             num_workers=4, pin_memory=True, persistent_workers=True) for s, v in split.items()}
    Ytr = np.array([[c in r["types"] for c in classes] for r in split["train"]], dtype=np.float32)
    pos = Ytr.mean(0)
    pos_weight = torch.tensor(np.clip((1 - pos) / pos, 1, 10), dtype=torch.float32, device=device)

    model = DamageNet(len(classes)).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=LR, total_steps=EPOCHS * len(loaders["train"]))
    scaler = torch.amp.GradScaler(enabled=device.type == "cuda")
    bce = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    ce = nn.CrossEntropyLoss()
    best, history, t0 = -1.0, [], time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    for epoch in range(1, EPOCHS + 1):
        model.train()
        total = 0.0
        for x, y, s in loaders["train"]:
            x, y, s = x.to(device, non_blocking=True), y.to(device), s.to(device)
            with torch.autocast(device.type, enabled=device.type == "cuda"):
                t, sv = model(x)
                loss = bce(t, y) + 0.5 * ce(sv, s)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(opt); scaler.update(); sched.step()
            total += float(loss) * len(x)
        P, Y, S, SY = predict(model, loaders["dev"], device)
        dev_types = type_scores(P, Y, [0.5] * len(classes), classes)
        dev_sev = severity_scores(S, SY)
        score = dev_types["macro_f1"] + 0.5 * dev_sev["macro_f1"]
        history.append({"epoch": epoch, "train_loss": round(total / len(split["train"]), 4),
                        "dev_types_macro_f1": dev_types["macro_f1"], "dev_severity_macro_f1": dev_sev["macro_f1"]})
        print(f"epoch {epoch:2d} loss={history[-1]['train_loss']:.4f} dev types F1={dev_types['macro_f1']:.3f} "
              f"severity F1={dev_sev['macro_f1']:.3f}  {time.time() - t0:.0f}s", flush=True)
        if score > best:
            best = score
            torch.save(model.state_dict(), OUT / "model.pt")

    model.load_state_dict(torch.load(OUT / "model.pt", map_location=device))
    P, Y, S, SY = predict(model, loaders["dev"], device)
    grid = np.arange(0.2, 0.81, 0.05)
    thresholds = [float(max(grid, key=lambda t: f1(P[:, k] >= t, Y[:, k] > 0.5)[0])) for k in range(len(classes))]
    Pt, Yt, St, SYt = predict(model, loaders["test"], device)
    prior = (Ytr.mean(0) >= 0.5).astype(float)                    # baseline: most frequent answer per class
    baseline = type_scores(np.tile(prior, (len(Yt), 1)), Yt, [0.5] * len(classes), classes)
    sev_major = int(np.bincount([SEVERITIES.index(r["severity"]) for r in split["train"]]).argmax())
    metrics = {
        "model": f"timm {ARCH} (ImageNet) fine-tuned on VehiDE",
        "protocol": "weights on train, epoch and thresholds on dev (10 % of VehiDE train), reported on test "
                    "(official VehiDE validation split)",
        "n": {k: len(v) for k, v in split.items()},
        "severity_cuts_area_share": meta["severity_cuts"],
        "thresholds": dict(zip(classes, [round(t, 2) for t in thresholds])),
        "test_types": type_scores(Pt, Yt, thresholds, classes),
        "test_types_threshold_0_5": type_scores(Pt, Yt, [0.5] * len(classes), classes)["macro_f1"],
        "test_severity": severity_scores(St, SYt),
        "baseline_types_macro_f1": baseline["macro_f1"],
        "baseline_severity_accuracy": round(float((SYt == sev_major).mean()), 3),
        "history": history,
        "train_minutes": round((time.time() - t0) / 60, 1),
        "device": torch.cuda.get_device_name(0) if device.type == "cuda" else "cpu",
    }
    (OUT / "meta.json").write_text(json.dumps({"arch": ARCH, "classes": classes, "severities": SEVERITIES,
                                               "thresholds": thresholds, "img": IMG, "mean": MEAN, "std": STD,
                                               "severity_cuts": meta["severity_cuts"]}, indent=2), encoding="utf-8")
    METRICS.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps({k: metrics[k] for k in ("test_types", "test_severity", "baseline_types_macro_f1",
                                              "baseline_severity_accuracy", "train_minutes")}, indent=1))


if __name__ == "__main__":
    main()
