"""Helpers shared by the Streamlit pages. The app calls the same code as the
CLI (package vericlaim): no decision logic is duplicated here."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("HF_HUB_OFFLINE", "1")

import streamlit as st  # noqa: E402

from vericlaim import config  # noqa: E402
from vericlaim.loaders import find_claim, load_claims_file  # noqa: E402

ROUTE_LABEL = {"automatic": "Automatique", "human_review": "Revue humaine", "fraud_review": "Revue fraude"}
DECISION_LABEL = {"covered": "Couvert", "not_covered": "Non couvert", "undetermined": "Non determine"}
ROUTE_ORDER = {"fraud_review": 0, "human_review": 1, "automatic": 2}


@st.cache_resource(show_spinner="Chargement des modeles (une seule fois)...")
def warm_up() -> bool:
    """Load the description model and the RAG index once per server."""
    from vericlaim.nodes.contract_rag import get_retriever
    from vericlaim.nodes.description_agent import get_predictor
    get_predictor()
    get_retriever()
    return True


def result_dirs(include_eval: bool = False) -> list[Path]:
    roots = [config.RESULTS_DIR] + ([config.RESULTS_DIR / "eval", config.RESULTS_DIR / "eval_extended"]
                                    if include_eval else [])
    dirs = []
    for root in roots:
        if root.exists():
            dirs += [d for d in root.iterdir() if (d / "decision.json").exists()]
    return dirs


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_claim_for(claim_id: str):
    portal = config.PORTAL_DIR / claim_id / "claim.json"
    if portal.exists():
        return load_claims_file(portal)[0]
    extended = config.EXTENDED_CASES_DIR / f"{claim_id}.json"
    if extended.exists():
        return load_claims_file(extended)[0]
    try:
        return find_claim(claim_id)
    except KeyError:
        return None


def badge(route: str) -> str:
    color = {"automatic": "green", "human_review": "orange", "fraud_review": "red"}[route]
    return f":{color}[**{ROUTE_LABEL[route]}**]"
