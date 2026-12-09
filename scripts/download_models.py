"""Install the models needed by VeriClaim (run once after `pip install`).

    python scripts/download_models.py                 # models from the GitHub Release + Hugging Face base model
    python scripts/download_models.py --from-dir dist # install from local zips (no download)

What it does, following models.json:
  1. downloads each zip whose status is "available" from the GitHub Release,
     checks its sha256 and unzips it into models/...;
     models still "pending" (vision) are skipped: the pipeline runs without them;
  2. downloads the Hugging Face base model used by the contract RAG;
  3. tells how to install the optional local text generator (Ollama + gemma3:4b),
     which you download yourself.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "models.json"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path) -> None:
    import requests
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        total, done = int(r.headers.get("content-length", 0)), 0
        with dest.open("wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
                done += len(chunk)
                if total:
                    print(f"\r  {done / 1e6:6.0f} / {total / 1e6:.0f} MB", end="", flush=True)
    print()


def install(entry: dict, base_url: str, from_dir: Path | None, cache: Path) -> str:
    target = ROOT / entry["target"]
    marker = target / ".installed"
    if entry["status"] != "available":
        return "pending (not released yet) - pipeline runs without it"
    if marker.exists() and marker.read_text().strip() == entry["sha256"]:
        return "already installed"
    if from_dir:
        archive = from_dir / entry["asset"]
        if not archive.exists():
            return f"missing {archive}"
    else:
        archive = cache / entry["asset"]
        print(f"  downloading {entry['asset']} ({entry['size_mb']} MB)")
        download(f"{base_url}/{entry['asset']}", archive)
    if sha256(archive) != entry["sha256"]:
        return "CHECKSUM MISMATCH - file corrupted or wrong version, not installed"
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    with zipfile.ZipFile(archive) as z:
        z.extractall(target)
    marker.write_text(entry["sha256"])
    return f"installed in {entry['target']}"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--from-dir", type=Path, help="install from local zips instead of downloading")
    p.add_argument("--skip-huggingface", action="store_true")
    args = p.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cache = ROOT / "dist"
    cache.mkdir(exist_ok=True)
    failed = False
    print("1. Team models (GitHub Release)")
    for entry in manifest["models"]:
        status = install(entry, manifest["release_base_url"], args.from_dir, cache)
        failed |= status.startswith(("CHECKSUM", "missing"))
        print(f"  - {entry['name']}: {status}")

    print("2. Hugging Face base models (fallback if not installed from the Release)")
    if args.skip_huggingface:
        print("  skipped")
    else:
        from huggingface_hub import snapshot_download
        for repo in manifest["huggingface"]:
            if (ROOT / "models" / "base" / repo.split("/")[-1] / "config.json").exists():
                print(f"  - {repo}: installed from the Release (models/base), not needed")
                continue
            snapshot_download(repo)
            print(f"  - {repo}: ok")

    llm = manifest["ollama"]
    print("3. Optional local text generator (download it yourself)")
    print("  - install Ollama: https://ollama.com/download")
    print(f"  - then:  ollama pull {llm['model']}")
    print(f"  - {llm['usage']}")
    if shutil.which("ollama"):
        print("  (Ollama is already installed on this machine)")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
