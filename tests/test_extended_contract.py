"""Extended contract (data/extended): the arbiter applies clauses through their
rules (role + parameters), so the same code serves both contracts."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))

import extended_eval  # noqa: E402

from vericlaim.graph import run_claim  # noqa: E402
from vericlaim.loaders import load_policies, parse_claim  # noqa: E402
from vericlaim.nodes import arbiter  # noqa: E402
from vericlaim.nodes.arbiter import working_days_between  # noqa: E402
from vericlaim.nodes.contract_rag import clause_registry  # noqa: E402

RAWS = extended_eval.generate()


def test_arbiter_has_no_hardcoded_clause_number():
    code = Path(arbiter.__file__).read_text(encoding="utf-8").split('"""', 2)[2]   # skip the docstring
    assert not re.findall(r'"[A-Z]{1,2}-\d\d"', code)


def test_both_contracts_expose_rules():
    base, ext = clause_registry("base"), clause_registry("extended")
    assert {r["role"] for c in base.values() for r in c.rules} == {
        "coverage", "period", "exclusion", "evidence", "fraud_review", "deductible"}
    assert len(ext) == 24 and sum(bool(c.rules) for c in ext.values()) == 14
    assert all({"if", "then", "role"} <= set(r) for c in ext.values() for r in c.rules)


def test_extended_policies_loaded_next_to_official_ones():
    pol = load_policies()
    assert "POL-SYN-AUTO-001" in pol and pol["POL-SYN-AUTO-001"].contract == "base"
    assert pol["POL-EXT-TR-01"].contract == "extended" and pol["POL-EXT-TR-01"].deductibles["glass"] == 50


def test_working_days():
    from datetime import date
    assert working_days_between(date(2026, 11, 17), date(2026, 11, 24)) == 5   # Tue -> next Tue
    assert working_days_between(date(2026, 11, 20), date(2026, 11, 23)) == 1   # Fri -> Mon


@pytest.mark.parametrize("raw", RAWS, ids=[r["expected"]["what"][:40] for r in RAWS])
def test_extended_case(raw):
    res = run_claim(parse_claim(raw, extended_eval.OUT))
    d, exp = res.decision, raw["expected"]
    value = lambda x: getattr(x, "value", x)
    assert (value(d.decision), value(d.route)) == (exp["decision"], exp["route"]), d.explanation
    if exp["eligible_amount_eur"] is not None:
        assert d.eligible_amount_eur == pytest.approx(exp["eligible_amount_eur"])
    for c in exp["clauses"]:
        assert c in d.citations
    assert d.contract == "extended" and d.clause_checks
    assert all(c.clause in clause_registry("extended") for c in d.clause_checks)
