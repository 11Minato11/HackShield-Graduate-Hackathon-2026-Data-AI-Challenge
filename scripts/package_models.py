"""Package a trained model as a zip for the GitHub Release (maintainers only).

    python scripts/package_models.py description-minilm
    python scripts/package_models.py vision-vehide-cnn      (vision teammate, once trained)

Writes dist/<asset>.zip and updates models.json (sha256, size, status
"available"). Then upload the zip to the release "models-v1" of the fork:
    gh release create models-v1 dist/<asset>.zip     (first model)
    gh release upload models-v1 dist/<asset>.zip     (next ones)

description-minilm: weights converted to fp16 (half the size); the script
checks that fp16 predictions match the fp32 ones on the validation split.
Other models are zipped as they are.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
MANIFEST = ROOT / "models.json"
DIST = ROOT / "dist"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def stage_description_model(src: Path, stage: Path) -> None:
    import torch
    from transformers import AutoConfig

    from vericlaim.description_model import DescriptionPredictor

    shutil.copytree(src, stage, dirs_exist_ok=True)
    cfg = json.loads((src / "config.json").read_text(encoding="utf-8"))
    if not (stage / "encoder_config.json").exists():   # models trained before this file existed
        (stage / "encoder_config.json").write_text(AutoConfig.from_pretrained(cfg["encoder"]).to_json_string(),
                                                   encoding="utf-8")
    state = torch.load(src / "model.pt", map_location="cpu")
    torch.save({k: v.half() if v.is_floating_point() else v for k, v in state.items()}, stage / "model.pt")

    # fp16 must not change the predictions
    texts = [json.loads(line)["text"] for line in
             (ROOT / "data" / "generated" / "descriptions_val.jsonl").read_text(encoding="utf-8").splitlines() if line]
    ref, new = DescriptionPredictor(src), DescriptionPredictor(stage)
    same, max_diff = 0, 0.0
    for t in texts:
        a, b = ref.predict(t), new.predict(t)
        same += all(a[h][0] == b[h][0] for h in a)
        max_diff = max(max_diff, *(abs(a[h][1] - b[h][1]) for h in a))
    print(f"fp16 check on {len(texts)} validation texts: identical labels {same}/{len(texts)}, "
          f"max probability difference {max_diff:.4f}")
    if same < len(texts):
        sys.exit("fp16 changed some predictions: not packaging")


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    entry = next((m for m in manifest["models"] if m["name"] == sys.argv[1]), None)
    if entry is None:
        sys.exit(f"unknown model {sys.argv[1]!r}, see models.json")
    src = ROOT / entry["target"]
    if not src.exists() or not any(src.iterdir()):
        sys.exit(f"{src} is empty: train the model first")

    DIST.mkdir(exist_ok=True)
    zip_path = DIST / entry["asset"]
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "model"
        if entry["name"] == "description-minilm":
            stage_description_model(src, stage)
        else:
            shutil.copytree(src, stage)
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(stage.rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(stage).as_posix())

    entry.update(sha256=sha256(zip_path), size_mb=round(zip_path.stat().st_size / 1e6, 1), status="available")
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{zip_path} ({entry['size_mb']} MB), sha256 {entry['sha256'][:16]}... - models.json updated")
    print(f"Upload: gh release upload models-v1 {zip_path.relative_to(ROOT)}  (or 'gh release create' for the first)")


if __name__ == "__main__":
    main()
