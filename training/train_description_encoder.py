"""Fine-tune a multilingual encoder with 4 classification heads on the claim
description dataset (docs/PLAN_HACKATHON.md, sections 5.1, 7.3 and 10.1).

    shared encoder -> mean pooling -> 4 linear heads
    loss = sum of the 4 cross-entropies

Two encoders are compared:
    minilm : sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 (118 M)
    xlmr   : FacebookAI/xlm-roberta-base                                  (278 M)

Usage (from the repo root, after `python training/build_descriptions.py`):
    python training/train_description_encoder.py --model minilm
    python training/train_description_encoder.py --model xlmr

Each run writes
    models/description_encoder/<model>/      weights + tokenizer + labels (not in Git)
    results/description_encoder/<model>.json metrics on the validation split
    results/description_encoder/comparison.md table of every run so far
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn
from transformers import AutoTokenizer, get_linear_schedule_with_warmup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Same class at training and inference time (vericlaim/description_model.py).
from vericlaim.description_model import HEADS, MultiHeadEncoder  # noqa: E402

DATA_DIR = ROOT / "data" / "generated"
MODELS_DIR = ROOT / "models" / "description_encoder"
RESULTS_DIR = ROOT / "results" / "description_encoder"

PRESETS = {
    "minilm": {"name": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", "lr": 5e-5, "epochs": 15},
    "xlmr": {"name": "FacebookAI/xlm-roberta-base", "lr": 3e-5, "epochs": 15},
}

ABSTAIN_THRESHOLD = 0.6  # below this probability the agent outputs "unknown" (plan 7.3)


# ---------------------------------------------------------------- data

def load_split(name: str) -> list[dict]:
    path = DATA_DIR / f"descriptions_{name}.jsonl"
    if not path.exists():
        sys.exit(f"{path} not found: run `python training/build_descriptions.py` first")
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def encode_labels(rows: list[dict]) -> dict[str, torch.Tensor]:
    return {h: torch.tensor([labels.index(str(r[h]).lower()) for r in rows]) for h, labels in HEADS.items()}


def batches(rows, labels, tokenizer, batch_size, max_len, shuffle, rng):
    idx = list(range(len(rows)))
    if shuffle:
        rng.shuffle(idx)
    for i in range(0, len(idx), batch_size):
        b = idx[i : i + batch_size]
        enc = tokenizer([rows[j]["text"] for j in b], padding=True, truncation=True,
                        max_length=max_len, return_tensors="pt")
        yield enc, {h: labels[h][b] for h in HEADS}


# ---------------------------------------------------------------- metrics

def macro_f1(y_true: np.ndarray, y_pred: np.ndarray, n_classes: int) -> float:
    f1s = []
    for c in range(n_classes):
        tp = int(((y_pred == c) & (y_true == c)).sum())
        fp = int(((y_pred == c) & (y_true != c)).sum())
        fn = int(((y_pred != c) & (y_true == c)).sum())
        if tp + fp + fn == 0:
            continue  # class absent from this split
        f1s.append(2 * tp / (2 * tp + fp + fn))
    return float(np.mean(f1s)) if f1s else 0.0


def confusion(y_true, y_pred, labels):
    m = np.zeros((len(labels), len(labels)), dtype=int)
    for t, p in zip(y_true, y_pred):
        m[t, p] += 1
    return {labels[i]: {labels[j]: int(m[i, j]) for j in range(len(labels)) if m[i, j]} for i in range(len(labels))}


@torch.no_grad()
def evaluate(model, rows, labels, tokenizer, args, device) -> dict:
    model.eval()
    probs = {h: [] for h in HEADS}
    for enc, _ in batches(rows, labels, tokenizer, 64, args.max_len, False, None):
        with torch.autocast(device.type, enabled=device.type == "cuda"):
            logits = model(enc["input_ids"].to(device), enc["attention_mask"].to(device))
        for h in HEADS:
            probs[h].append(torch.softmax(logits[h].float(), -1).cpu())
    report, all_correct = {}, np.ones(len(rows), dtype=bool)
    for h, names in HEADS.items():
        p = torch.cat(probs[h]).numpy()
        y_pred, conf = p.argmax(1), p.max(1)
        y_true = labels[h].numpy()
        correct = y_pred == y_true
        all_correct &= correct
        covered = conf >= ABSTAIN_THRESHOLD
        report[h] = {
            "accuracy": round(float(correct.mean()), 4),
            "macro_f1": round(macro_f1(y_true, y_pred, len(names)), 4),
            "coverage_at_0.6": round(float(covered.mean()), 4),
            "accuracy_when_confident": round(float(correct[covered].mean()), 4) if covered.any() else None,
            "confusion": confusion(y_true, y_pred, names),
        }
    report["all_heads_exact_match"] = round(float(all_correct.mean()), 4)
    report["mean_macro_f1"] = round(float(np.mean([report[h]["macro_f1"] for h in HEADS])), 4)
    return report


@torch.no_grad()
def predict(model, tokenizer, texts, max_len, device) -> list[dict]:
    model.eval()
    enc = tokenizer(texts, padding=True, truncation=True, max_length=max_len, return_tensors="pt")
    logits = model(enc["input_ids"].to(device), enc["attention_mask"].to(device))
    out = []
    for i, text in enumerate(texts):
        row = {"text": text}
        for h, names in HEADS.items():
            p = torch.softmax(logits[h][i].float(), -1)
            row[h] = {"label": names[int(p.argmax())], "prob": round(float(p.max()), 3)}
        out.append(row)
    return out


def cpu_latency_ms(model, tokenizer, text, max_len, runs=30) -> dict:
    model_cpu = model.to("cpu").eval()
    enc = tokenizer([text], truncation=True, max_length=max_len, return_tensors="pt")
    times = []
    with torch.no_grad():
        model_cpu(enc["input_ids"], enc["attention_mask"])  # warm-up
        for _ in range(runs):
            t0 = time.perf_counter()
            model_cpu(enc["input_ids"], enc["attention_mask"])
            times.append((time.perf_counter() - t0) * 1000)
    times.sort()
    return {"mean": round(statistics.mean(times), 1), "p95": round(times[int(0.95 * (runs - 1))], 1)}


def official_descriptions() -> list[str]:
    claims = json.loads((ROOT / "data" / "synthetic-dataset" / "claims.json").read_text(encoding="utf-8"))
    claims = claims if isinstance(claims, list) else claims.get("claims", [])
    sample = json.loads((ROOT / "data" / "sample-claim" / "claim.json").read_text(encoding="utf-8"))
    texts = [c["incident"]["description"] for c in claims]
    texts.append((sample.get("incident") or {}).get("description") or sample.get("description"))
    return [t for t in texts if t]


def dir_size_mb(path: Path) -> float:
    return round(sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) / 1e6, 1)


def write_comparison() -> None:
    runs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(RESULTS_DIR.glob("*.json"))]
    lines = ["| Model | Params (M) | Size (MB) | Train (s) | CPU latency mean / p95 (ms) | "
             + " | ".join(f"{h} acc / F1" for h in HEADS) + " | All-4 exact | Mean F1 |",
             "|" + "---|" * (7 + len(HEADS))]
    for r in runs:
        v = r["val"]
        lines.append(
            f"| {r['model']} | {r['params_m']} | {r['size_mb']} | {r['train_seconds']} | "
            f"{r['cpu_latency_ms']['mean']} / {r['cpu_latency_ms']['p95']} | "
            + " | ".join(f"{v[h]['accuracy']:.2f} / {v[h]['macro_f1']:.2f}" for h in HEADS)
            + f" | {v['all_heads_exact_match']:.2f} | {v['mean_macro_f1']:.2f} |")
    (RESULTS_DIR / "comparison.md").write_text(
        "# Description encoder: validation results\n\n" + "\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- main

def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", required=True, help="minilm, xlmr or any Hugging Face encoder id")
    p.add_argument("--epochs", type=int)
    p.add_argument("--lr", type=float)
    p.add_argument("--batch-size", type=int, default=16)
    p.add_argument("--max-len", type=int, default=96)
    p.add_argument("--patience", type=int, default=4, help="early stopping on validation mean macro-F1")
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()

    preset = PRESETS.get(args.model, {"name": args.model, "lr": 3e-5, "epochs": 15})
    short = args.model if args.model in PRESETS else args.model.split("/")[-1]
    epochs, lr = args.epochs or preset["epochs"], args.lr or preset["lr"]

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    rng = random.Random(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    train_rows, val_rows = load_split("train"), load_split("val")
    train_y, val_y = encode_labels(train_rows), encode_labels(val_rows)
    print(f"{short}: {preset['name']} on {device} | train {len(train_rows)} | val {len(val_rows)} "
          f"| epochs {epochs} | lr {lr}")

    tokenizer = AutoTokenizer.from_pretrained(preset["name"])
    model = MultiHeadEncoder(preset["name"]).to(device)
    params_m = round(sum(p.numel() for p in model.parameters()) / 1e6, 1)

    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    steps = epochs * -(-len(train_rows) // args.batch_size)
    scheduler = get_linear_schedule_with_warmup(optimizer, int(0.1 * steps), steps)
    scaler = torch.amp.GradScaler(device.type, enabled=device.type == "cuda")
    loss_fn = nn.CrossEntropyLoss()

    out_dir = MODELS_DIR / short
    out_dir.mkdir(parents=True, exist_ok=True)
    # ship the encoder architecture with the weights, so inference works offline
    (out_dir / "encoder_config.json").write_text(model.encoder.config.to_json_string(), encoding="utf-8")
    best_f1, best_epoch, history, t_start = -1.0, 0, [], time.time()
    for epoch in range(1, epochs + 1):
        model.train()
        total = 0.0
        for enc, y in batches(train_rows, train_y, tokenizer, args.batch_size, args.max_len, True, rng):
            with torch.autocast(device.type, enabled=device.type == "cuda"):
                logits = model(enc["input_ids"].to(device), enc["attention_mask"].to(device))
                loss = sum(loss_fn(logits[h].float(), y[h].to(device)) for h in HEADS)
            optimizer.zero_grad()
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(optimizer)
            scaler.update()
            scheduler.step()
            total += loss.item()
        val = evaluate(model, val_rows, val_y, tokenizer, args, device)
        history.append({"epoch": epoch, "train_loss": round(total, 3), "val_mean_macro_f1": val["mean_macro_f1"]})
        print(f"epoch {epoch:2d} | loss {total:7.3f} | val mean F1 {val['mean_macro_f1']:.3f} | "
              + " ".join(f"{h} {val[h]['macro_f1']:.2f}" for h in HEADS))
        if val["mean_macro_f1"] > best_f1:
            best_f1, best_epoch = val["mean_macro_f1"], epoch
            torch.save(model.state_dict(), out_dir / "model.pt")
        elif epoch - best_epoch >= args.patience:
            print(f"early stop: no improvement since epoch {best_epoch}")
            break
    train_seconds = round(time.time() - t_start, 1)

    model.load_state_dict(torch.load(out_dir / "model.pt", map_location=device))
    val = evaluate(model, val_rows, val_y, tokenizer, args, device)
    official = predict(model, tokenizer, official_descriptions(), args.max_len, device)
    tokenizer.save_pretrained(out_dir)
    (out_dir / "config.json").write_text(json.dumps(
        {"encoder": preset["name"], "pooling": "mean", "heads": HEADS, "max_len": args.max_len,
         "abstain_threshold": ABSTAIN_THRESHOLD}, indent=2), encoding="utf-8")
    latency = cpu_latency_ms(model, tokenizer, val_rows[0]["text"], args.max_len)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    result = {
        "model": short, "encoder": preset["name"], "params_m": params_m, "size_mb": dir_size_mb(out_dir),
        "device": str(device), "epochs_run": len(history), "best_epoch": best_epoch, "lr": lr,
        "batch_size": args.batch_size, "max_len": args.max_len, "seed": args.seed,
        "train_size": len(train_rows), "val_size": len(val_rows), "train_seconds": train_seconds,
        "cpu_latency_ms": latency, "val": val, "history": history,
        "official_claim_predictions": official,
    }
    (RESULTS_DIR / f"{short}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    write_comparison()

    print(f"\nbest epoch {best_epoch} | val mean macro-F1 {val['mean_macro_f1']} | "
          f"all-4 exact {val['all_heads_exact_match']} | CPU {latency['mean']} ms | {result['size_mb']} MB")
    for o in official:
        print(f"  {o['text'][:60]:60s} -> " + ", ".join(f"{h}={o[h]['label']}({o[h]['prob']})" for h in HEADS))


if __name__ == "__main__":
    main()
