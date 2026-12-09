"""Data contracts shared by every VeriClaim module.

* Enums: the shared vocabulary (docs/PLAN_HACKATHON.md, section 6). Description,
  estimate and image extractors must all emit exactly these values, otherwise
  the consistency auditor cannot compare them.
* Claim / Policy: the normalised input (both claim formats map to `Claim`).
* Evidence / EvidenceStore: the only thing the arbiter is allowed to read.
  Serialised, it validates against contracts/evidence-store.schema.json.
* Decision: the output (format of RESULTS_EXPECTATIONS.md).
"""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


# --------------------------------------------------------------------------- vocabulary

class Zone(str, Enum):
    FRONT = "front"
    REAR = "rear"
    LEFT = "left"
    RIGHT = "right"
    ROOF = "roof"
    UNKNOWN = "unknown"


class EventType(str, Enum):
    COLLISION = "collision"
    MECHANICAL_FAILURE = "mechanical_failure"
    THEFT = "theft"
    GLASS = "glass"
    VANDALISM = "vandalism"
    OTHER = "other"


class Severity(str, Enum):
    NONE = "none"
    MINOR = "minor"
    MODERATE = "moderate"
    MAJOR = "major"


class DecisionValue(str, Enum):
    COVERED = "covered"
    NOT_COVERED = "not_covered"
    UNDETERMINED = "undetermined"


class Route(str, Enum):
    AUTOMATIC = "automatic"
    HUMAN_REVIEW = "human_review"
    FRAUD_REVIEW = "fraud_review"


# --------------------------------------------------------------------------- description dataset

class DescriptionLabels(BaseModel):
    """The four heads predicted by the description encoder."""

    model_config = ConfigDict(use_enum_values=True)

    event_type: EventType
    zone: Zone
    severity: Severity
    vague: bool


class DescriptionExample(DescriptionLabels):
    """One line of data/generated/descriptions*.jsonl."""

    text: str = Field(min_length=8, max_length=600)
    lang: Literal["fr", "en"]
    source: str = "synthetic"
    series_id: str | None = None
    style: str | None = None
    generator: str | None = None

    @field_validator("text")
    @classmethod
    def _strip(cls, value: str) -> str:
        return " ".join(value.split())


# --------------------------------------------------------------------------- input

AttachmentKind = Literal["image", "document", "unknown"]


class Attachment(BaseModel):
    path: str                    # absolute path on disk
    name: str                    # file name, used in source_ref and evidence ids
    kind: AttachmentKind
    declared_type: str | None = None   # "image" / "pdf" in the sample-claim format


class Policy(BaseModel):
    policy_id: str
    product: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    coverage: list[str] = []
    deductible_eur: float | None = None
    source: Literal["policies.json", "policies-extended.json", "embedded"] = "policies.json"
    # extended (realistic) policies only; empty for the official ones
    contract: str = "base"                     # which clause set applies: "base" or "extended"
    formula: str | None = None                 # tiers / tiers_plus / tous_risques
    deductibles: dict[str, float] = {}         # deductible per coverage
    ceilings: dict[str, float] = {}            # ceiling per coverage
    vehicle: dict[str, Any] = {}               # model, value_eur, first_registration
    options: list[str] = []


class Claim(BaseModel):
    """Normalised claim, whatever the input format."""

    claim_id: str
    domain: str = "auto"
    policy_id: str | None = None
    incident_date: date | None = None
    incident_type: str | None = None          # declared by the customer, None if the form has no type
    description: str | None = None
    claimed_amount_eur: float | None = None
    location: str | None = None
    declared_at: str | None = None
    police_report: bool | None = None          # complaint filed (theft / vandalism), extended contract
    reported_by: str | None = None
    attachments: list[Attachment] = []
    embedded_policy: Policy | None = None
    source_file: str | None = None
    input_format: Literal["synthetic", "sample"] = "synthetic"
    expected: dict[str, Any] | None = None     # only for generated evaluation cases


# --------------------------------------------------------------------------- evidence store

SourceType = Literal["form", "image", "pdf", "audio", "contract"]


class Evidence(BaseModel):
    evidence_id: str = Field(pattern=r"^ev-[a-z0-9-]+$")
    source_type: SourceType
    source_ref: str
    claim: str
    confidence: float = Field(ge=0, le=1)
    attributes: dict[str, Any] = {}


class FraudSignal(BaseModel):
    name: str
    weight: float
    evidence_ids: list[str]
    explanation: str


class ConsistencyIssue(BaseModel):
    rule: str                      # R1 ... R7
    severity: Literal["strong", "medium", "weak"]
    evidence_ids: list[str]
    explanation: str


class FraudBlock(BaseModel):
    score: float = Field(ge=0, le=1)
    signals: list[str]                         # human-readable, as required by the JSON schema
    details: list[FraudSignal] = []


class ConsistencyBlock(BaseModel):
    status: Literal["consistent", "ambiguous", "inconsistent"]
    issues: list[str]                          # human-readable, as required by the JSON schema
    details: list[ConsistencyIssue] = []


class EvidenceStore(BaseModel):
    claim_id: str
    domain: Literal["auto"] = "auto"
    evidences: list[Evidence] = []
    fraud: FraudBlock = FraudBlock(score=0.0, signals=[])
    consistency: ConsistencyBlock = ConsistencyBlock(status="consistent", issues=[])

    def get(self, evidence_id: str) -> Evidence | None:
        return next((e for e in self.evidences if e.evidence_id == evidence_id), None)

    def ids(self) -> set[str]:
        return {e.evidence_id for e in self.evidences}

    def by_source(self, source_type: str) -> list[Evidence]:
        return [e for e in self.evidences if e.source_type == source_type]


# --------------------------------------------------------------------------- contract

class Clause(BaseModel):
    clause_id: str                 # C-01, G-01...
    title: str
    text: str
    chapter: str | None = None
    rules: list[dict[str, Any]] = []   # machine-readable "if ... then ..." used by the arbiter (role + parameters)
    retrieval_score: float | None = None


class ClauseCheck(BaseModel):
    """One contract condition checked by the arbiter."""
    clause: str
    condition: str
    result: bool                   # True = condition met (in the customer's favour or rule satisfied)
    evidence: list[str] = []
    detail: str = ""
    found_by_search: bool | None = None


# --------------------------------------------------------------------------- output

class Decision(BaseModel):
    claim_id: str
    decision: DecisionValue
    route: Route
    fraud_score: float
    fraud_risk: Literal["low", "medium", "high", "unknown"]
    fraud_signals: list[str]
    eligible_amount_eur: float | None
    citations: list[str]
    confidence: float
    needs_human_review: bool
    explanation: str
    decision_path: list[str] = []          # which questions Q1..Q5 were asked, and their answers
    clause_checks: list[ClauseCheck] = []  # each contract condition checked, with its evidence
    contract: str = "base"

    model_config = ConfigDict(use_enum_values=True)
