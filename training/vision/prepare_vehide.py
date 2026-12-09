"""Prepare VehiDE for training (PLAN 10.3, steps 1-3).

    python training/vision/prepare_vehide.py

Input  data/vehide/raw/ (Kaggle download, never pushed):
         0Train_via_annos.json, 0Val_via_annos.json, image/image/*.jpg, validation/validation/*.jpg
Output data/vehide/cache/<split>/*.jpg   images resized (longest side 288 px)
       data/vehide/cache/labels.json     per image: damage types (multi-label) + damaged area ratio

Splits:
  train  90 % of 0Train (fixed seed)   -> weights
  dev    10 % of 0Train                -> epoch / threshold / severity cut choice
  test   0Val (official VehiDE split)  -> reported only

Severity is derived from the share of the image covered by damage polygons
(shoelace area, summed, capped at 1). The minor / moderate / major cuts are
the terciles of the train distribution, written in labels.json.
"""

from __future__ import annotations

import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "vehide" / "raw"
CACHE = ROOT / "data" / "vehide" / "cache"
SIZE = 288

# VehiDE labels are Vietnamese
CLASSES = {
    "tray_son": "scratch",          # paint scratch
    "mop_lom": "dent",
    "rach": "tear",
    "mat_bo_phan": "missing_part",
    "be_den": "broken_light",
    "thung": "puncture",
    "vo_kinh": "broken_glass",
}


def polygon_area(xs, ys) -> float:
    n = len(xs)
    return abs(sum(xs[i] * ys[(i + 1) % n] - xs[(i + 1) % n] * ys[i] for i in range(n))) / 2


def resize(job):
    src, dst = job
    if dst.exists():
        return True
    try:
        with Image.open(src) as im:
            im = im.convert("RGB")
            im.thumbnail((SIZE, SIZE))
            dst.parent.mkdir(parents=True, exist_ok=True)
            im.save(dst, quality=92)
        return True
    except OSError:                 # a few VehiDE files are truncated
        return False


def main() -> None:
    if not RAW.exists():
        sys.exit(f"VehiDE not found in {RAW} (see data/vehide/README.md)")
    rng = random.Random(42)
    sources = {"0Train_via_annos.json": RAW / "image" / "image", "0Val_via_annos.json": RAW / "validation" / "validation"}
    records, jobs = [], []
    for ann_file, img_dir in sources.items():
        ann = json.loads((RAW / ann_file).read_text(encoding="utf-8"))
        names = sorted(ann)
        if ann_file.startswith("0Train"):
            rng.shuffle(names)
            n_dev = len(names) // 10
            split_of = {n: ("dev" if i < n_dev else "train") for i, n in enumerate(names)}
        else:
            split_of = {n: "test" for n in names}
        for name in names:
            src = img_dir / name
            if not src.exists():
                continue
            with Image.open(src) as im:
                w, h = im.size
            regions = ann[name]["regions"]
            types = sorted({CLASSES[r["class"]] for r in regions if r["class"] in CLASSES})
            area = sum(polygon_area(r["all_x"], r["all_y"]) for r in regions) / (w * h)
            split = split_of[name]
            records.append({"file": f"{split}/{name}", "split": split, "types": types, "area": round(min(area, 1.0), 5)})
            jobs.append((src, CACHE / split / name))
    train_areas = sorted(r["area"] for r in records if r["split"] == "train")
    cuts = [train_areas[len(train_areas) // 3], train_areas[2 * len(train_areas) // 3]]
    for r in records:
        r["severity"] = "minor" if r["area"] < cuts[0] else "moderate" if r["area"] < cuts[1] else "major"
    print(f"{len(records)} images; severity cuts (area share) = {cuts}; resizing to {SIZE}px ...")
    with ProcessPoolExecutor(max_workers=6) as pool:
        ok = list(pool.map(resize, jobs, chunksize=64))
    broken = {str(dst) for (src, dst), good in zip(jobs, ok) if not good}
    records = [r for r in records if str(CACHE / r["file"]) not in broken]
    print(f"skipped {len(broken)} unreadable images")
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / "labels.json").write_text(json.dumps({"classes": list(CLASSES.values()), "severity_cuts": cuts,
                                                   "records": records}, indent=1), encoding="utf-8")
    for s in ("train", "dev", "test"):
        print(s, sum(r["split"] == s for r in records))


if __name__ == "__main__":
    main()
