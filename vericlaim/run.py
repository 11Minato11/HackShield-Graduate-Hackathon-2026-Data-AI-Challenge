"""Command line entry point.

    python -m vericlaim.run --claim CLM-SYN-001      one claim
    python -m vericlaim.run --all                    the 4 official claims + the demo claim
    python -m vericlaim.run --file path/claim.json   any claim file (either format)

Writes results/<claim_id>/{evidence-store.json, decision.json, trace.json, letter.txt}
and results/example-decision.json (requested by the organisers).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from . import config
from .graph import run_claim, save
from .loaders import find_claim, load_claims_file, official_claims, sample_claim


def summary(result) -> str:
    d = result.decision
    amount = f"{d.eligible_amount_eur:.0f} EUR" if d.eligible_amount_eur is not None else "-"
    return (f"{d.claim_id:14s} {d.decision:12s} {d.route:13s} fraud={d.fraud_score:.2f} ({d.fraud_risk:7s}) "
            f"amount={amount:9s} {result.total_ms:7.0f} ms  cites={','.join(d.citations)}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--claim", help="claim id (official, demo or generated case)")
    g.add_argument("--all", action="store_true", help="the 4 official claims + the demo claim")
    g.add_argument("--file", type=Path, help="a claim JSON file")
    p.add_argument("--out", type=Path, default=config.RESULTS_DIR)
    p.add_argument("--quiet", action="store_true")
    args = p.parse_args(argv)

    if args.claim:
        claims = [find_claim(args.claim)]
    elif args.file:
        claims = load_claims_file(args.file)
    else:
        claims = official_claims() + [sample_claim()]

    for claim in claims:
        result = run_claim(claim)
        out = save(result, args.out)
        print(summary(result))
        if not args.quiet and len(claims) == 1:
            print(json.dumps(result.decision.model_dump(mode="json"), indent=2, ensure_ascii=False))
            print(f"-> {out}")
        if claim.claim_id == "CLM-SYN-001":
            shutil.copy(out / "decision.json", args.out / "example-decision.json")


if __name__ == "__main__":
    sys.exit(main())
