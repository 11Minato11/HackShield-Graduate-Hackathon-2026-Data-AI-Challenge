"""End-to-end evaluation (PLAN section 11) -> results/metrics.json.

    python eval/generate_cases.py     (once)
    python eval/evaluate.py

Sets evaluated:
  official   the 4 cases of data/synthetic-dataset (+ expected-results.json)
  dev        generated cases used to tune weights / thresholds
  test       generated cases, reported, never used for tuning
Cases that need the vision model (photo_no_damage) are reported separately
while the vision model is not plugged in.

Also: threshold sweep on dev, robustness runs (no image / no document /
description model unavailable), latency, per-agent failures, cost.
"""

from __future__ import annotations

import csv
import json
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vericlaim import config  # noqa: E402
from vericlaim.graph import run_claim, save  # noqa: E402
from vericlaim.loaders import generated_claims, official_claims, sample_claim  # noqa: E402
from vericlaim.nodes import description_agent  # noqa: E402
from vericlaim.nodes.arbiter import validate_citations  # noqa: E402
from vericlaim.nodes.contract_rag import clause_registry  # noqa: E402
from vericlaim.vision_models import load_damage_model, load_zone_model  # noqa: E402

ROUTES = ["automatic", "human_review", "fraud_review"]


def official_expected() -> dict[str, dict]:
    rows = json.loads((config.SYNTHETIC_DIR / "expected-results.json").read_text(encoding="utf-8"))
    out = {}
    for r in rows:
        out[r["claim_id"]] = {"decision": r["coverage_decision"], "route": r["route"],
                              "citations": r["required_citations"], "fraud_risk": r["fraud_risk"],
                              "fraud_label": {"high": 1, "low": 0}.get(r["fraud_risk"]),
                              "category": "official", "split": "official"}
    out["CLM-SYN-001"]["eligible_amount_eur"] = 1550.0
    return out


def evaluate_case(claim, expected: dict) -> dict:
    t0 = time.perf_counter()
    res = run_claim(claim)
    ms = (time.perf_counter() - t0) * 1000
    save(res, config.RESULTS_DIR / "eval")
    d = res.decision
    registry = list(clause_registry().values())
    invalid = validate_citations(d.citations, res.store, registry)
    retrieved = [c.clause_id for c in res.retrieved]
    exp_cl = [c for c in expected.get("citations", []) if c.startswith("C-")]
    amount_ok = None
    if expected.get("eligible_amount_eur") is not None:
        amount_ok = d.eligible_amount_eur is not None and abs(d.eligible_amount_eur - expected["eligible_amount_eur"]) < 1
    return {
        "claim_id": claim.claim_id, "split": expected["split"], "category": expected["category"],
        "requires_vision": bool(expected.get("requires_vision")),
        "expected_decision": expected["decision"], "pred_decision": d.decision,
        "expected_route": expected["route"], "pred_route": d.route,
        "expected_amount": expected.get("eligible_amount_eur"), "pred_amount": d.eligible_amount_eur,
        "amount_ok": amount_ok,
        "fraud_label": expected.get("fraud_label"), "fraud_score": d.fraud_score, "fraud_risk": d.fraud_risk,
        "fraud_signals": [s.name for s in res.store.fraud.details],
        "citations": d.citations, "invalid_citations": invalid,
        "required_clauses": exp_cl, "required_clauses_cited": all(c in d.citations for c in exp_cl),
        "rag_top3": retrieved, "rag_recall_at_3": (sum(c in retrieved for c in exp_cl) / len(exp_cl)) if exp_cl else None,
        "consistency": res.store.consistency.status, "schema_errors": len(res.schema_errors),
        "ms": round(ms, 1), "failed_nodes": [t["node"] for t in res.trace if t["status"] != "ok"],
        "decision_path": d.decision_path,
    }


def prf(rows: list[dict], threshold: float | None = None) -> dict:
    """Fraud detection: positive = case expected in fraud_review."""
    rows = [r for r in rows if r["fraud_label"] is not None]
    if threshold is None:
        pred = [r["pred_route"] == "fraud_review" for r in rows]
    else:
        pred = [r["fraud_score"] >= threshold for r in rows]
    gold = [r["fraud_label"] == 1 for r in rows]
    tp = sum(p and g for p, g in zip(pred, gold))
    fp = sum(p and not g for p, g in zip(pred, gold))
    fn = sum(g and not p for p, g in zip(pred, gold))
    tn = sum(not p and not g for p, g in zip(pred, gold))
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * precision * recall / (precision + recall) if precision and recall else 0.0
    return {"n": len(rows), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": _r(precision), "recall": _r(recall), "f1": _r(f1),
            "false_positives": [r["claim_id"] for r, p, g in zip(rows, pred, gold) if p and not g],
            "false_negatives": [r["claim_id"] for r, p, g in zip(rows, pred, gold) if g and not p]}


def _r(x):
    return round(x, 3) if isinstance(x, float) else x


def summarise(rows: list[dict]) -> dict:
    if not rows:
        return {"n": 0}
    n = len(rows)
    confusion = {e: {p: sum(r["expected_route"] == e and r["pred_route"] == p for r in rows) for p in ROUTES}
                 for e in ROUTES}
    auto = [r for r in rows if r["pred_route"] == "automatic"]
    human = [r for r in rows if r["pred_route"] != "automatic"]
    amounts = [r["amount_ok"] for r in rows if r["amount_ok"] is not None]
    rag = [r["rag_recall_at_3"] for r in rows if r["rag_recall_at_3"] is not None]
    by_label = defaultdict(list)
    for r in rows:
        by_label[str(r["fraud_label"])].append(r["fraud_score"])
    return {
        "n": n,
        "decision_accuracy": _r(sum(r["pred_decision"] == r["expected_decision"] for r in rows) / n),
        "route_accuracy": _r(sum(r["pred_route"] == r["expected_route"] for r in rows) / n),
        "decision_and_route_accuracy": _r(sum(r["pred_decision"] == r["expected_decision"]
                                              and r["pred_route"] == r["expected_route"] for r in rows) / n),
        "eligible_amount_accuracy": _r(sum(amounts) / len(amounts)) if amounts else None,
        "route_confusion": confusion,
        "automatic_precision": _r(sum(r["expected_route"] == "automatic" for r in auto) / len(auto)) if auto else None,
        "review_precision": _r(sum(r["expected_route"] != "automatic" for r in human) / len(human)) if human else None,
        "human_review_rate": _r(len(human) / n),
        "decisions_without_valid_citation": sum(bool(r["invalid_citations"]) or not r["citations"] for r in rows),
        "citation_validity_rate": _r(1 - sum(len(r["invalid_citations"]) for r in rows)
                                     / max(1, sum(len(r["citations"]) for r in rows))),
        "required_clauses_cited_rate": _r(sum(r["required_clauses_cited"] for r in rows) / n),
        "rag_recall_at_3": _r(statistics.mean(rag)) if rag else None,
        "fraud": prf(rows),
        "fraud_score_distribution": {k: sorted(v) for k, v in by_label.items()},
        "schema_errors": sum(r["schema_errors"] for r in rows),
        "errors": [{k: r[k] for k in ("claim_id", "category", "expected_route", "pred_route", "expected_decision",
                                      "pred_decision", "fraud_score", "fraud_signals", "decision_path")}
                   for r in rows if r["pred_route"] != r["expected_route"]
                   or r["pred_decision"] != r["expected_decision"]],
    }


def threshold_sweep(dev: list[dict]) -> dict:
    sweep = {f"{t:.2f}": prf(dev, t)["f1"] for t in [0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.7]}
    best = max(sweep, key=lambda k: (sweep[k], -abs(float(k) - config.FRAUD_REVIEW_THRESHOLD)))
    return {"f1_by_threshold_on_dev": sweep, "best_threshold_on_dev": float(best),
            "threshold_in_use": config.FRAUD_REVIEW_THRESHOLD}


def robustness() -> dict:
    """Behaviour of CLM-SYN-001 when an input or a model is unavailable."""
    base = official_claims()[0]
    out = {}
    no_img = base.model_copy(update={"attachments": [a for a in base.attachments if a.kind != "image"]})
    no_doc = base.model_copy(update={"attachments": [a for a in base.attachments if a.kind != "document"]})
    for name, claim in (("no_image", no_img), ("no_document", no_doc)):
        d = run_claim(claim).decision
        out[name] = {"decision": d.decision, "route": d.route, "citations": d.citations}
    saved = (description_agent._predictor, description_agent._load_error)
    description_agent._predictor, description_agent._load_error = None, "disabled for robustness test"
    try:
        d = run_claim(base).decision
        out["description_model_unavailable"] = {"decision": d.decision, "route": d.route,
                                                "eligible_amount_eur": d.eligible_amount_eur}
    finally:
        description_agent._predictor, description_agent._load_error = saved
    return out


def main() -> None:
    if not list(config.GENERATED_CASES_DIR.glob("*.json")):
        sys.exit("No generated cases: run `python eval/generate_cases.py` first")
    vision_on = load_damage_model() is not None or load_zone_model() is not None

    t0 = time.perf_counter()
    run_claim(sample_claim())                    # warm-up: loads the models once
    cold_start_ms = round((time.perf_counter() - t0) * 1000, 1)

    expected = official_expected()
    rows = [evaluate_case(c, expected[c.claim_id]) for c in official_claims()]
    rows += [evaluate_case(c, c.expected) for c in generated_claims()]

    main_rows = [r for r in rows if vision_on or not r["requires_vision"]]
    pending = [r for r in rows if not vision_on and r["requires_vision"]]
    latencies = sorted(r["ms"] for r in rows)
    failures = Counter(n for r in rows for n in r["failed_nodes"])

    desc_metrics = None
    desc_file = config.RESULTS_DIR / "description_encoder" / "minilm.json"
    if desc_file.exists():
        d = json.loads(desc_file.read_text(encoding="utf-8"))
        desc_metrics = {"model": d["encoder"], "val_size": d["val_size"],
                        **{h: {k: d["val"][h][k] for k in ("accuracy", "macro_f1", "coverage_at_0.6")}
                           for h in ("event_type", "zone", "severity", "vague")},
                        "all_heads_exact_match": d["val"]["all_heads_exact_match"],
                        "cpu_latency_ms": d["cpu_latency_ms"]}

    metrics = {
        "vision_model_plugged": vision_on,
        "splits": {s: summarise([r for r in main_rows if r["split"] == s]) for s in ("official", "dev", "test")},
        "all_cases": summarise(main_rows),
        "pending_vision_cases": {"n": len(pending), "note": "need the vision model (R7); not counted above",
                                 "current_routes": dict(Counter(r["pred_route"] for r in pending))},
        "threshold_tuning": threshold_sweep([r for r in main_rows if r["split"] == "dev"]),
        "robustness_clm_syn_001": robustness(),
        "operations": {
            "cases": len(rows),
            "latency_ms_mean": round(statistics.mean(latencies), 1),
            "latency_ms_p95": latencies[int(0.95 * (len(latencies) - 1))],
            "cold_start_ms": cold_start_ms,
            "agent_failures": dict(failures),
            "agent_failure_rate": {n: round(c / len(rows), 3) for n, c in failures.items()},
            "letter_generator": config.LLM_MODEL or "template",
            "estimated_cost_eur_per_claim": 0.0,
            "cost_note": "All models run locally on CPU (MiniLM 118M). No API call. Hardware/energy cost only.",
        },
        "description_encoder": desc_metrics,
    }
    config.RESULTS_DIR.mkdir(exist_ok=True)
    (config.RESULTS_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False),
                                                     encoding="utf-8")
    with (config.RESULTS_DIR / "eval_cases.csv").open("w", encoding="utf-8", newline="") as f:
        cols = ["claim_id", "split", "category", "requires_vision", "expected_decision", "pred_decision",
                "expected_route", "pred_route", "expected_amount", "pred_amount", "fraud_label", "fraud_score",
                "fraud_signals", "citations", "rag_top3", "consistency", "ms"]
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({**r, "fraud_signals": "|".join(r["fraud_signals"]), "citations": "|".join(r["citations"]),
                        "rag_top3": "|".join(r["rag_top3"])})

    for split in ("official", "dev", "test"):
        s = metrics["splits"][split]
        print(f"{split:8s} n={s['n']:3d} decision={s['decision_accuracy']} route={s['route_accuracy']} "
              f"human_review_rate={s['human_review_rate']} fraud_f1={s['fraud']['f1']} "
              f"invalid_citations={s['decisions_without_valid_citation']} rag@3={s['rag_recall_at_3']}")
        for e in s["errors"]:
            print(f"   ERROR {e['claim_id']} {e['category']}: expected {e['expected_route']}/{e['expected_decision']}"
                  f" got {e['pred_route']}/{e['pred_decision']} signals={e['fraud_signals']}")
    print(f"pending vision cases: {metrics['pending_vision_cases']}")
    print(f"latency mean {metrics['operations']['latency_ms_mean']} ms, p95 {metrics['operations']['latency_ms_p95']}"
          f" ms, cold start {cold_start_ms} ms")
    print(f"robustness: {json.dumps(metrics['robustness_clm_syn_001'])}")


if __name__ == "__main__":
    main()
