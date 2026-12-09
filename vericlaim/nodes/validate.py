"""Node 1 - Validation (PLAN 7.1).

Checks that the claim is usable, attaches the policy (direct lookup, no AI),
checks every attachment exists and can be opened, and lists missing pieces.
A missing piece never stops the pipeline: the arbiter routes to human review.

The outcome is also written as an evidence (ev-form-attachments), because the
arbiter only reads the EvidenceStore.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from .. import config
from ..loaders import resolve_policy
from ..schemas import Attachment, Claim, Evidence, Policy


@dataclass
class ValidationResult:
    status: str                                   # "ok" or "invalid_input"
    policy: Policy | None
    images: list[Attachment] = field(default_factory=list)
    documents: list[Attachment] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)       # "estimate", "photo", "description"...
    unreadable: list[str] = field(default_factory=list)    # file names that cannot be opened
    errors: list[str] = field(default_factory=list)


def _quiet_opencv(cv2) -> None:
    """Silence OpenCV decode warnings; the function moved between versions (absent in 4.13)."""
    for setter in (getattr(cv2, "setLogLevel", None),
                   getattr(getattr(getattr(cv2, "utils", None), "logging", None), "setLogLevel", None)):
        if setter is not None:
            try:
                setter(0)
                return
            except Exception:  # noqa: BLE001
                pass


def is_readable(att: Attachment) -> bool:
    """Can the file be opened at all? (Content quality is the agents' job.)"""
    path = Path(att.path)
    try:
        data = path.read_bytes()
    except OSError:
        return False
    if not data.strip():
        return False
    ext = path.suffix.lower()
    try:
        if ext == ".svg":
            ET.fromstring(data)
        elif ext in (".png", ".jpg", ".jpeg"):
            import cv2
            import numpy as np
            _quiet_opencv(cv2)  # corrupted files are expected here; we report them ourselves
            return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) is not None
        elif ext == ".pdf":
            import pdfplumber
            with pdfplumber.open(path) as pdf:
                return len(pdf.pages) > 0
        elif ext == ".txt":
            data.decode("utf-8")
        else:
            return False
    except Exception:  # noqa: BLE001 - any parsing error means unreadable
        return False
    return True


def validate(claim: Claim) -> tuple[ValidationResult, Evidence]:
    policy = resolve_policy(claim)
    result = ValidationResult(status="ok", policy=policy)

    if policy is None:
        result.status = "invalid_input"
        result.errors.append(f"policy {claim.policy_id!r} not found")
    if not claim.description or not claim.description.strip():
        result.missing.append("description")
    if claim.incident_date is None:
        result.missing.append("incident_date")
    if claim.claimed_amount_eur is None:
        result.missing.append("claimed_amount")

    for att in claim.attachments:
        if not Path(att.path).exists():
            result.unreadable.append(att.name)
            result.errors.append(f"attachment not found: {att.name}")
            continue
        if att.kind == "unknown":
            result.errors.append(f"unsupported format: {att.name}")
            result.unreadable.append(att.name)
            continue
        if not is_readable(att):
            result.unreadable.append(att.name)
            continue
        (result.images if att.kind == "image" else result.documents).append(att)

    if not result.documents:
        result.missing.append("estimate")
    event = (claim.incident_type or "").lower()
    if (not event or event in config.PHOTO_REQUIRED_FOR) and not result.images:
        result.missing.append("photo")

    evidence = Evidence(
        evidence_id="ev-form-attachments",
        source_type="form",
        source_ref=f"{Path(claim.source_file).name if claim.source_file else 'claim'}#/attachments",
        claim=(f"{len(result.images)} photo(s) et {len(result.documents)} document(s) exploitables"
               + (f" ; manquant : {', '.join(result.missing)}" if result.missing else "")
               + (f" ; illisible : {', '.join(result.unreadable)}" if result.unreadable else "") + "."),
        confidence=1.0,
        attributes={
            "images": [a.name for a in result.images],
            "documents": [a.name for a in result.documents],
            "missing": result.missing,
            "unreadable": result.unreadable,
            "policy_found": policy is not None,
            "status": result.status,
        },
    )
    return result, evidence
