"""Mandatory tests (PLAN section 11):
- the 4 official cases;
- perturbations (missing piece, modified date, unreadable file, inflated amount);
- blind arbiter (raw files deleted -> same decision);
- injected fake citation -> rejected;
- EvidenceStore validates against contracts/evidence-store.schema.json.

Run: pytest -q
The tests also pass without the trained description model (it only adds
checks); the vision model is not required.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import jsonschema
import pytest

from vericlaim import config
from vericlaim.graph import run_claim
from vericlaim.loaders import official_claims, parse_claim, sample_claim
from vericlaim.nodes.arbiter import CitationError, arbitrate, validate_citations
from vericlaim.nodes.contract_rag import clause_registry
from vericlaim.nodes.doc_agent import map_zone, parse_amount
from vericlaim.nodes.letter import write as write_letter
from vericlaim.schemas import Decision

EXPECTED = {e["claim_id"]: e for e in json.loads(
    (config.SYNTHETIC_DIR / "expected-results.json").read_text(encoding="utf-8"))}


@pytest.fixture(scope="session")
def official_results():
    return {c.claim_id: run_claim(c) for c in official_claims()}


# ------------------------------------------------------------------ official cases

@pytest.mark.parametrize("claim_id", ["CLM-SYN-001", "CLM-SYN-002", "CLM-SYN-003", "CLM-SYN-004"])
def test_official_case(official_results, claim_id):
    d = official_results[claim_id].decision
    exp = EXPECTED[claim_id]
    assert d.decision == exp["coverage_decision"]
    assert d.route == exp["route"]
    for clause in exp["required_citations"]:
        assert clause in d.citations
    if exp["fraud_risk"] in ("low", "high"):
        assert d.fraud_risk == exp["fraud_risk"]


def test_case_001_amount(official_results):
    assert official_results["CLM-SYN-001"].decision.eligible_amount_eur == 1550


def test_case_003_signals_are_not_accusations(official_results):
    d = official_results["CLM-SYN-003"].decision
    names = {s.name for s in official_results["CLM-SYN-003"].store.fraud.details}
    assert {"amount_mismatch", "estimate_before_incident"} <= names
    assert "fraude averee" not in d.explanation.lower()


# ------------------------------------------------------------------ perturbations

def _copy_claim(claim, tmp_path: Path, **incident):
    raw = {"claim_id": claim.claim_id + "-P", "policy_id": claim.policy_id,
           "incident": {"date": claim.incident_date.isoformat(), "type": claim.incident_type,
                        "description": claim.description, **incident},
           "estimated_amount_eur": claim.claimed_amount_eur, "attachments": []}
    for att in claim.attachments:
        shutil.copy(att.path, tmp_path / att.name)
        raw["attachments"].append(att.name)
    return raw


def test_missing_estimate_goes_to_human(tmp_path):
    raw = _copy_claim(official_claims()[0], tmp_path)
    raw["attachments"] = [a for a in raw["attachments"] if not a.endswith(".txt")]
    d = run_claim(parse_claim(raw, tmp_path)).decision
    assert (d.decision, d.route) == ("undetermined", "human_review")
    assert "C-03" in d.citations


def test_incident_outside_policy_period(tmp_path):
    claim = official_claims()[2]   # policy 003 starts 2026-06-01
    raw = _copy_claim(claim, tmp_path, date="2026-03-02")
    raw["estimated_amount_eur"] = 1850
    d = run_claim(parse_claim(raw, tmp_path)).decision
    assert (d.decision, d.route) == ("not_covered", "automatic")
    assert "C-01" in d.citations


def test_unreadable_image(tmp_path):
    raw = _copy_claim(official_claims()[0], tmp_path)
    (tmp_path / "broken.png").write_bytes(b"\x89PNG not an image")
    raw["attachments"] = ["broken.png", "repair-estimate.txt"]
    d = run_claim(parse_claim(raw, tmp_path)).decision
    assert d.route == "human_review" and "C-03" in d.citations


def test_inflated_amount_goes_to_fraud_review(tmp_path):
    raw = _copy_claim(official_claims()[0], tmp_path)
    raw["estimated_amount_eur"] = 7400
    d = run_claim(parse_claim(raw, tmp_path)).decision
    assert d.route == "fraud_review" and "C-04" in d.citations


# ------------------------------------------------------------------ blind arbiter

def test_blind_arbiter_same_decision_without_raw_files(tmp_path):
    raw = _copy_claim(official_claims()[0], tmp_path)
    result = run_claim(parse_claim(raw, tmp_path))
    before = result.decision.model_dump()
    for f in tmp_path.iterdir():        # delete every raw piece after extraction
        f.unlink()
    after = arbitrate(result.store, list(clause_registry().values())).model_dump()
    for key in ("decision", "route", "eligible_amount_eur", "citations", "fraud_score"):
        assert before[key] == after[key]


def test_arbiter_signature_has_no_file_input():
    import inspect
    assert list(inspect.signature(arbitrate).parameters) == ["store", "clauses"]


# ------------------------------------------------------------------ citations

def test_fake_citation_is_rejected(official_results):
    res = official_results["CLM-SYN-001"]
    clauses = list(clause_registry().values())
    assert validate_citations(["ev-form-amount", "C-05"], res.store, clauses) == []
    assert validate_citations(["ev-invented-proof", "C-99"], res.store, clauses) == ["ev-invented-proof", "C-99"]


def test_every_decision_cites_existing_evidence(official_results):
    clauses = list(clause_registry().values())
    for res in official_results.values():
        assert res.decision.citations
        assert validate_citations(res.decision.citations, res.store, clauses) == []


def test_letter_falls_back_to_template_on_invalid_llm_output(official_results, monkeypatch):
    from vericlaim.nodes import letter
    res = official_results["CLM-SYN-001"]
    monkeypatch.setattr(letter.config, "LLM_MODEL", "ollama/fake")
    monkeypatch.setattr(letter, "_llm", lambda prompt: json.dumps(
        {"explanation": "Remboursement total.", "citations": ["ev-does-not-exist"]}))
    out = write_letter(res.decision, res.store, list(clause_registry().values()))
    assert out["generator"] == "template"
    assert len(out["attempts"]) == 2 and not any(a["valid"] for a in out["attempts"])


def test_arbiter_refuses_to_emit_invalid_citation(official_results, monkeypatch):
    from vericlaim.nodes import arbiter
    res = official_results["CLM-SYN-001"]
    monkeypatch.setattr(arbiter, "_existing", lambda store, ids: ids + ["ev-injected"])
    with pytest.raises(CitationError):
        arbitrate(res.store, list(clause_registry().values()))


# ------------------------------------------------------------------ schema and extraction

def test_evidence_store_matches_schema(official_results):
    schema = json.loads(config.SCHEMA_FILE.read_text(encoding="utf-8"))
    for res in official_results.values():
        jsonschema.validate(res.store.model_dump(mode="json"), schema)
    demo = run_claim(sample_claim())
    jsonschema.validate(demo.store.model_dump(mode="json"), schema)


def test_decision_has_required_fields(official_results):
    d = official_results["CLM-SYN-001"].decision.model_dump()
    for key in ("claim_id", "decision", "route", "fraud_score", "citations", "confidence"):
        assert key in d
    Decision(**d)


@pytest.mark.parametrize("raw,value", [("1850", 1850.0), ("1 850,00", 1850.0), ("1,850.00", 1850.0),
                                       ("1.850,00", 1850.0), ("1.850", 1850.0), ("abc", None)])
def test_amount_parsing(raw, value):
    assert parse_amount(raw) == value


@pytest.mark.parametrize("text,zone", [("aile avant gauche et portiere avant gauche", "left"),
                                       ("pare-chocs arriere", "rear"), ("capot", "front"),
                                       ("portiere", "unknown"), ("cote droit", "right")])
def test_zone_mapping(text, zone):
    assert map_zone(text) == zone


def test_real_jpeg_and_png_are_readable(tmp_path):
    """Regression: a valid photo (JPG / PNG) must never be reported unreadable."""
    import cv2
    import numpy as np
    from vericlaim.nodes.validate import is_readable
    from vericlaim.schemas import Attachment

    img = (np.random.default_rng(0).random((120, 160, 3)) * 255).astype(np.uint8)
    for ext in (".jpg", ".png"):
        path = tmp_path / f"photo{ext}"
        cv2.imwrite(str(path), img)
        assert is_readable(Attachment(path=str(path), name=path.name, kind="image"))
