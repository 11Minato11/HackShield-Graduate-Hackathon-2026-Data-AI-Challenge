"""Read claims (two input formats) and policies into the normalised models.

Format "synthetic" (data/synthetic-dataset/claims.json):
    incident.type, estimated_amount_eur at the root, attachments = list of paths.
Format "sample" (data/sample-claim/claim.json):
    no incident.type, amount inside incident, embedded policy, typed attachments.
"""

from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import config
from .schemas import Attachment, Claim, Policy

COVERAGE_ALIASES = {
    "dommages collision": "collision_damage",
    "collision": "collision_damage",
    "vol": "theft",
    "bris de glace": "glass",
    "responsabilite civile": "third_party_liability",
}


def _date(value: Any) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _kind(path: Path, declared: str | None) -> str:
    ext = path.suffix.lower()
    if declared == "image" or ext in config.IMAGE_EXTENSIONS:
        return "image"
    if declared in ("pdf", "document") or ext in config.DOCUMENT_EXTENSIONS:
        return "document"
    return "unknown"


def _attachment(raw: Any, base_dir: Path) -> Attachment:
    declared = None
    if isinstance(raw, dict):
        declared, raw = raw.get("type"), raw.get("path", "")
    path = (base_dir / str(raw)).resolve()
    return Attachment(path=str(path), name=path.name, kind=_kind(path, declared), declared_type=declared)


def normalise_coverage(values: Any) -> list[str]:
    if isinstance(values, str):
        values = [values]
    return [COVERAGE_ALIASES.get(str(v).strip().lower(), str(v).strip().lower()) for v in values or []]


def _policy(r: dict, source: str) -> Policy:
    return Policy(policy_id=r["policy_id"], product=r.get("product"),
                  effective_from=_date(r.get("effective_from")), effective_to=_date(r.get("effective_to")),
                  coverage=normalise_coverage(r.get("coverage")), deductible_eur=r.get("deductible_eur"),
                  source=source, contract=r.get("contract", "base"), formula=r.get("formula"),
                  deductibles=r.get("deductibles") or {}, ceilings=r.get("ceilings") or {},
                  vehicle=r.get("vehicle") or {}, options=r.get("options") or [])


@lru_cache(maxsize=1)
def load_policies(path: str = str(config.POLICIES_FILE), extended: bool = True) -> dict[str, Policy]:
    """Official policies, plus our realistic extended ones (data/extended) when present."""
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    policies = {r["policy_id"]: _policy(r, "policies.json") for r in rows}
    if extended and config.EXTENDED_POLICIES_FILE.exists():
        for r in json.loads(config.EXTENDED_POLICIES_FILE.read_text(encoding="utf-8")):
            policies[r["policy_id"]] = _policy(r, "policies-extended.json")
    return policies


def parse_claim(raw: dict, base_dir: Path, source_file: str | None = None) -> Claim:
    """Map one raw claim (either format) to `Claim`. Never raises on missing
    fields: validation decides what is missing."""
    incident = raw.get("incident") or {}
    embedded = raw.get("policy")
    sample_format = isinstance(embedded, dict) or any(isinstance(a, dict) for a in raw.get("attachments", []))
    amount = raw.get("estimated_amount_eur", incident.get("estimated_amount_eur"))
    policy = None
    if isinstance(embedded, dict):
        policy = Policy(policy_id=embedded.get("policy_id", "unknown"),
                        effective_from=_date(embedded.get("effective_from")),
                        effective_to=_date(embedded.get("effective_to")),
                        coverage=normalise_coverage(embedded.get("coverage")),
                        deductible_eur=embedded.get("deductible_eur"), source="embedded")
    return Claim(
        claim_id=str(raw.get("claim_id", "UNKNOWN")),
        domain=raw.get("domain", "auto"),
        policy_id=raw.get("policy_id") or (embedded or {}).get("policy_id"),
        incident_date=_date(incident.get("date")),
        incident_type=incident.get("type"),
        description=incident.get("description"),
        claimed_amount_eur=float(amount) if amount is not None else None,
        location=incident.get("location"),
        declared_at=raw.get("declared_at"),
        police_report=incident.get("police_report", raw.get("police_report")),
        reported_by=raw.get("reported_by"),
        attachments=[_attachment(a, base_dir) for a in raw.get("attachments", [])],
        embedded_policy=policy,
        source_file=source_file,
        input_format="sample" if sample_format else "synthetic",
        expected=raw.get("expected"),
    )


def load_claims_file(path: Path) -> list[Claim]:
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data if isinstance(data, list) else [data]
    return [parse_claim(r, path.parent, str(path)) for r in rows]


def official_claims() -> list[Claim]:
    return load_claims_file(config.CLAIMS_FILE)


def sample_claim() -> Claim:
    return load_claims_file(config.SAMPLE_CLAIM_FILE)[0]


def generated_claims(split: str | None = None) -> list[Claim]:
    claims = []
    for path in sorted(config.GENERATED_CASES_DIR.glob("*.json")):
        claims += load_claims_file(path)
    if split:
        claims = [c for c in claims if (c.expected or {}).get("split") == split]
    return claims


def find_claim(claim_id: str) -> Claim:
    for claim in official_claims() + [sample_claim()] + generated_claims():
        if claim.claim_id == claim_id:
            return claim
    raise KeyError(f"Unknown claim {claim_id}")


def resolve_policy(claim: Claim) -> Policy | None:
    """Direct lookup by key (no AI). Falls back on the policy embedded in the claim."""
    policies = load_policies()
    if claim.policy_id and claim.policy_id in policies:
        return policies[claim.policy_id]
    return claim.embedded_policy
