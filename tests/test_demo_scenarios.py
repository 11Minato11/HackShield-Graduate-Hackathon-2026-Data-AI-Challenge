"""Each scenario of demo/scenarios.json (the manual test guide) must give the
announced decision when run through the pipeline. Keeps SCENARIOS.md honest."""
import json
from pathlib import Path

import pytest

from vericlaim.graph import run_claim
from vericlaim.loaders import parse_claim

DEMO = Path(__file__).resolve().parents[1] / "demo"
SCENARIOS = json.loads((DEMO / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]


def to_claim(s: dict):
    raw = {"claim_id": f"CLM-DEMO-{s['id']}", "policy_id": s["policy_id"],
           "incident": {"date": s["date"], "type": s["type"], "description": s["description"]},
           "estimated_amount_eur": s["amount"], "reported_by": "policyholder",
           "attachments": s["photos"] + ([s["estimate"]] if s["estimate"] else [])}
    if "police_report" in s:
        raw["incident"]["police_report"] = s["police_report"]
    return parse_claim(raw, DEMO / "files")


def test_demo_files_exist():
    for s in SCENARIOS:
        for name in s["photos"] + ([s["estimate"]] if s["estimate"] else []):
            assert (DEMO / "files" / name).exists(), name


@pytest.mark.parametrize("s", SCENARIOS, ids=[f"{s['id']}-{s['title']}" for s in SCENARIOS])
def test_scenario(s):
    res = run_claim(to_claim(s))
    d, exp = res.decision, s["expected"]
    value = lambda x: getattr(x, "value", x)
    assert (value(d.decision), value(d.route)) == (exp["decision"], exp["route"])
    if "amount" in exp:
        assert d.eligible_amount_eur == pytest.approx(exp["amount"])
    if "citation" in exp:
        assert exp["citation"] in d.citations
    assert not res.schema_errors
