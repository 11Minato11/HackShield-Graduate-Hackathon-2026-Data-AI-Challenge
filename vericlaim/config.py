"""Paths, thresholds and weights. Every tunable number lives here, so that it
is tuned on the dev split only and documented in one place."""

from __future__ import annotations

import os
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
SYNTHETIC_DIR = DATA_DIR / "synthetic-dataset"
SAMPLE_DIR = DATA_DIR / "sample-claim"
CLAIMS_FILE = SYNTHETIC_DIR / "claims.json"
POLICIES_FILE = SYNTHETIC_DIR / "policies.json"
CONTRACT_FILE = SYNTHETIC_DIR / "contracts" / "auto-policy-synthetic.md"
EXTENDED_DIR = DATA_DIR / "extended"            # our realistic (fictional) contract and policies
EXTENDED_POLICIES_FILE = EXTENDED_DIR / "policies-extended.json"
EXTENDED_CONTRACT_FILE = EXTENDED_DIR / "contract-extended.json"
SAMPLE_CLAIM_FILE = SAMPLE_DIR / "claim.json"
SCHEMA_FILE = ROOT / "contracts" / "evidence-store.schema.json"
GENERATED_CASES_DIR = DATA_DIR / "generated" / "cases"
EXTENDED_CASES_DIR = DATA_DIR / "generated" / "extended_cases"
PORTAL_DIR = DATA_DIR / "generated" / "portal"
RESULTS_DIR = ROOT / "results"
DESCRIPTION_MODEL_DIR = ROOT / "models" / "description_encoder" / "minilm"

# --------------------------------------------------------------- files
IMAGE_EXTENSIONS = {".svg", ".png", ".jpg", ".jpeg"}
DOCUMENT_EXTENSIONS = {".pdf", ".txt"}

# Event types for which a damage photo is required (C-03). A breakdown or a
# theft has no damage to photograph.
PHOTO_REQUIRED_FOR = {"collision", "glass", "vandalism", "other"}

# --------------------------------------------------------------- models
DESCRIPTION_ABSTAIN_THRESHOLD = 0.6     # below: the head answers "unknown" (plan 7.3)
KEY_EVIDENCE_MIN_CONFIDENCE = 0.7       # Q5: below -> human review
IMAGE_BLUR_THRESHOLD = 50.0             # variance of the Laplacian; below -> low_quality
VISION_ENABLED = os.getenv("VERICLAIM_VISION", "1") != "0"
VISION_CLIP_MODEL = "openai/clip-vit-base-patch32"
VISION_VIEW_MIN_PROB = 0.6              # below -> zone "unknown" (never creates an inconsistency)
VISION_DAMAGE_THRESHOLD = 0.5           # max over tiles of P(damaged); chosen on the vision dev set
SVG_RENDER_WIDTH = 1024
RAG_TOP_K = 3
RAG_TOP_K_EXTENDED = 6                          # 24 clauses: a covered claim needs ~6 of them
RAG_USE_EMBEDDINGS = os.getenv("VERICLAIM_RAG_EMBEDDINGS", "1") != "0"
RAG_EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
# Pre-trained base models (CLIP, RAG MiniLM) are also published in the GitHub
# Release and installed in models/base/<name> by scripts/download_models.py.
BASE_MODELS_DIR = ROOT / "models" / "base"


def local_or_hub(repo_id: str) -> str:
    """Local copy in models/base/ if installed, otherwise the Hugging Face id (cache / download)."""
    path = BASE_MODELS_DIR / repo_id.split("/")[-1]
    return str(path) if (path / "config.json").exists() else repo_id
# transformers imports its classes lazily and is not safe when two agent
# threads load models at the same moment: every model load takes this lock.
MODEL_LOAD_LOCK = threading.RLock()
TORCH_THREADS = int(os.getenv("VERICLAIM_TORCH_THREADS", "4"))   # keep the laptop responsive

# --------------------------------------------------------------- consistency
AMOUNT_TOLERANCE = 0.10                 # R1: claimed vs estimate, relative difference
# R6: plausible amount band (EUR) for each declared severity
SEVERITY_AMOUNT_BANDS = {
    "none": (0, 500),
    "minor": (0, 3000),
    "moderate": (200, 8000),
    "major": (1000, float("inf")),
}

# --------------------------------------------------------------- fraud (tune on dev only)
# R1 and R2 are strong contradictions: each one alone must reach the review
# threshold (tuned on dev: with 0.45 / 0.30 the score alone caught 1/6 dev cases).
FRAUD_WEIGHTS = {
    "amount_mismatch": 0.50,          # R1
    "estimate_before_incident": 0.50,  # R2
    "type_mismatch": 0.30,            # R4
    "zone_mismatch": 0.25,            # R5
    "photo_shows_no_damage": 0.20,    # R7
    "severity_amount_mismatch": 0.15,  # R6
    "vague_narrative": 0.10,
}
FRAUD_REVIEW_THRESHOLD = 0.5
FRAUD_RISK_BANDS = {"low": 0.3, "medium": 0.5}   # score < 0.3 low, < 0.5 medium, else high

# --------------------------------------------------------------- letter
LLM_MODEL = os.getenv("LLM_MODEL", "")           # e.g. "ollama/gemma3:4b"; empty -> template only
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
