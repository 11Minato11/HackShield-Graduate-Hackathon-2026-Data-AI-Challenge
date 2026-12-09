"""Adapt CLIP to real photos: linear probes on frozen CLIP image embeddings.

Why: the CLIP zero-shot prompts were chosen on drawings. On real photos its
"intact" answer missed damaged cars and its view was wrong on close-ups, so
the vision agent ignored both. A linear probe (logistic regression on the
512-d CLIP image embedding) learns the two questions from labelled real
photos, without retraining CLIP:

  * damaged vs intact   (folders .../00-damage, .../01-whole)
  * view front/rear/side (folders .../00-front, .../01-rear, .../02-side)

Data: Kaggle "anujms/car-damage-detection" (real photos, train / validation
split given by the authors), downloaded with
    python training/vision/train_clip_probe.py --download
into data/cardamage/raw (gitignored, never pushed).

Protocol: the regularisation C is chosen by 5-fold cross-validation on the
training split only; accuracy is reported on the authors' validation split,
next to the zero-shot CLIP baseline on the same images. VehiDE test photos
(all damaged) give an extra recall check on another source.

Output: models/vision/clip_probe/probe.json (a few KB),
        results/metrics_vision_clip_probe.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from vericlaim import config  # noqa: E402
from vericlaim.vision_models import ClipZoneModel  # noqa: E402

RAW = ROOT / "data" / "cardamage" / "raw"
OUT = ROOT / "models" / "vision" / "clip_probe"
METRICS = ROOT / "results" / "metrics_vision_clip_probe.json"
VEHIDE_TEST = ROOT / "data" / "vehide" / "cache" / "test"
EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
TASKS = {"damage": {"damage": "damaged", "whole": "intact"},
         "view": {"front": "front", "rear": "rear", "side": "side"}}


def download():
    import kagglehub
    path = kagglehub.dataset_download("anujms/car-damage-detection")
    print("downloaded to", path)
    return Path(path)


def find_raw() -> Path:
    if any(RAW.rglob("*.jp*g")):
        return RAW
    # kagglehub default cache
    cache = Path.home() / ".cache" / "kagglehub" / "datasets" / "anujms" / "car-damage-detection"
    if cache.exists():
        return cache
    sys.exit(f"dataset not found: run with --download (looked in {RAW} and {cache})")


def collect(root: Path):
    """{task: {split: [(path, label)]}}, split = train | val, deduplicated by content."""
    data = {t: {"train": [], "val": []} for t in TASKS}
    seen = set()
    for p in sorted(root.rglob("*")):
        if p.suffix.lower() not in EXTS:
            continue
        folder = p.parent.name.lower().split("-")[-1]
        split = "val" if "valid" in p.parent.parent.name.lower() else "train"
        for task, labels in TASKS.items():
            if folder in labels:
                h = hashlib.md5(p.read_bytes()).hexdigest()
                if (task, h) in seen:
                    continue
                seen.add((task, h))
                data[task][split].append((p, labels[folder]))
    return data


def load(p: Path):
    from PIL import Image
    return Image.open(p).convert("RGB")


def embed(clip: ClipZoneModel, paths, batch=32):
    out = []
    for i in range(0, len(paths), batch):
        out.append(clip._images([load(p) for p in paths[i:i + batch]]).numpy())
        print(f"  embed {min(i + batch, len(paths))}/{len(paths)}", end="\r")
    print()
    return np.concatenate(out)


def fit(x, y):
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import GridSearchCV
    grid = GridSearchCV(LogisticRegression(max_iter=3000, class_weight="balanced"),
                        {"C": [0.1, 0.3, 1, 3, 10, 30]}, cv=5, scoring="accuracy")
    grid.fit(x, y)
    return grid.best_estimator_, grid.best_params_["C"], grid.best_score_


def zero_shot(clip: ClipZoneModel, task, paths):
    preds = []
    for p in paths:
        z = clip.predict(np.asarray(load(p)), photo=False)        # current prompts, no probe
        if task == "damage":
            preds.append("damaged" if z.damaged else "intact")
        else:
            preds.append(max(("front", "rear", "side"), key=lambda v: z.probs[f"view_{v}"]))
    return preds


def report(y, pred, classes):
    from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
    return {"accuracy": round(accuracy_score(y, pred), 3),
            "macro_f1": round(f1_score(y, pred, average="macro"), 3),
            "classes": classes,
            "confusion": confusion_matrix(y, pred, labels=classes).tolist()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--vehide", type=int, default=300, help="VehiDE test photos for the recall check")
    args = ap.parse_args()
    root = download() if args.download else find_raw()
    data = collect(root)
    for t in TASKS:
        print(t, {s: len(v) for s, v in data[t].items()})

    t0 = time.time()
    clip = ClipZoneModel(probe=False)
    probe, metrics = {"model": config.VISION_CLIP_MODEL, "feature": "image_embeds_l2"}, {}
    for task in TASKS:
        tr, va = data[task]["train"], data[task]["val"]
        if not tr or not va:
            print(f"[{task}] no labelled photos in this dataset: skipped (zero-shot kept)")
            metrics[task] = "skipped: no labelled photos"
            continue
        print(f"[{task}] embedding train {len(tr)} / val {len(va)}")
        xtr, xva = embed(clip, [p for p, _ in tr]), embed(clip, [p for p, _ in va])
        ytr, yva = [l for _, l in tr], [l for _, l in va]
        model, c, cv = fit(xtr, ytr)
        classes = list(model.classes_)
        probe[task] = {"classes": classes, "coef": model.coef_.round(6).tolist(),
                       "intercept": model.intercept_.round(6).tolist(), "C": c}
        print(f"[{task}] zero-shot baseline on val")
        metrics[task] = {"n_train": len(tr), "n_val": len(va), "C": c, "cv_accuracy": round(cv, 3),
                         "probe_val": report(yva, list(model.predict(xva)), classes),
                         "zero_shot_val": report(yva, zero_shot(clip, task, [p for p, _ in va]), classes)}
        print(task, "probe", metrics[task]["probe_val"]["accuracy"],
              "zero-shot", metrics[task]["zero_shot_val"]["accuracy"])

        if task == "damage" and VEHIDE_TEST.exists():
            files = sorted(p for p in VEHIDE_TEST.rglob("*") if p.suffix.lower() in EXTS)
            random.Random(0).shuffle(files)
            files = files[:args.vehide]
            pv = model.predict(embed(clip, files))
            metrics["damage"]["vehide_test_recall"] = {"n": len(files),
                                                      "recall": round(float(np.mean(pv == "damaged")), 3)}
            print("VehiDE recall", metrics["damage"]["vehide_test_recall"])

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "probe.json").write_text(json.dumps(probe), encoding="utf-8")
    metrics["dataset"] = "kaggle anujms/car-damage-detection (authors' train/validation split)"
    metrics["seconds"] = round(time.time() - t0, 1)
    METRICS.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print("saved", OUT / "probe.json", METRICS)


if __name__ == "__main__":
    main()
