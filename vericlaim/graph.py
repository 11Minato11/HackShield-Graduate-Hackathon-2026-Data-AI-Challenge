"""Orchestration (PLAN 7.11). Fixed graph written in code: no model chooses
the path. Plain Python (LangGraph would add a dependency without changing the
behaviour of a fixed graph).

    validate -> [form | description | estimate | vision] (parallel threads)
             -> EvidenceStore -> consistency -> fraud -> contract RAG
             -> arbiter (blind) -> citation check -> letter

Each node is traced (duration, status, error). An agent that crashes is
recorded as failed and the pipeline continues with the evidence it has:
the arbiter then routes the claim to a human (missing evidence).
"""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .nodes import arbiter, consistency, contract_rag, fraud, letter
from .nodes.description_agent import description_evidence
from .nodes.doc_agent import estimate_evidences
from .nodes.form_agent import form_evidences
from .nodes.validate import ValidationResult, validate
from .nodes.vision_agent import vision_evidences
from .schemas import Claim, Clause, Decision, EvidenceStore


@dataclass
class PipelineResult:
    claim: Claim
    validation: ValidationResult
    store: EvidenceStore
    rag_query: str
    retrieved: list[Clause]
    decision: Decision
    letter: dict
    estimate_extractions: list[dict] = field(default_factory=list)
    trace: list[dict] = field(default_factory=list)
    schema_errors: list[str] = field(default_factory=list)

    @property
    def total_ms(self) -> float:
        return round(sum(t["ms"] for t in self.trace if t["node"] != "readers"), 1)


class Tracer:
    def __init__(self):
        self.events: list[dict] = []

    def run(self, node: str, fn, *args, default=None):
        t0 = time.perf_counter()
        try:
            out = fn(*args)
            status, error = "ok", None
        except Exception as exc:  # noqa: BLE001 - recorded, pipeline continues
            out, status, error = default, "failed", f"{type(exc).__name__}: {exc}"
        self.events.append({"node": node, "ms": round((time.perf_counter() - t0) * 1000, 1),
                            "status": status, "error": error})
        return out


def schema_errors(store: EvidenceStore) -> list[str]:
    import jsonschema
    schema = json.loads(config.SCHEMA_FILE.read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    return [e.message for e in validator.iter_errors(store.model_dump(mode="json"))]


def run_claim(claim: Claim) -> PipelineResult:
    tr = Tracer()
    validation, attachments_ev = tr.run("validate", validate, claim)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {
            "form_agent": pool.submit(tr.run, "form_agent", form_evidences, claim, validation.policy, default=[]),
            "description_agent": pool.submit(tr.run, "description_agent", description_evidence, claim),
            "doc_agent": pool.submit(tr.run, "doc_agent", estimate_evidences, validation.documents,
                                     default=([], [])),
            "vision_agent": pool.submit(tr.run, "vision_agent", vision_evidences, validation.images, default=[]),
        }
        results = {k: f.result() for k, f in futures.items()}
    tr.events.append({"node": "readers", "ms": round((time.perf_counter() - t0) * 1000, 1),
                      "status": "ok", "error": None})

    est_evs, extractions = results["doc_agent"]
    evidences = [attachments_ev] + results["form_agent"] + est_evs + results["vision_agent"]
    if results["description_agent"] is not None:
        evidences.append(results["description_agent"])
    store = EvidenceStore(claim_id=claim.claim_id, domain="auto", evidences=evidences)

    store.consistency = tr.run("consistency", consistency.audit, store, default=store.consistency)
    store.fraud = tr.run("fraud", fraud.score, store, store.consistency, default=store.fraud)
    query, retrieved = tr.run("contract_rag", contract_rag.retrieve, store, store.consistency.status,
                              default=("", []))
    registry = list(contract_rag.clause_registry(contract_rag.contract_of(store)).values())

    # The arbiter gets the store and the clauses (text + rules) of the policy's contract, nothing else.
    decision = tr.run("arbiter", arbiter.arbitrate, store, registry)
    if decision is not None:   # did the clause search also find each clause the arbiter applied?
        found = {c.clause_id for c in retrieved}
        for chk in decision.clause_checks:
            chk.found_by_search = chk.clause in found
    if decision is None:   # arbiter crash or invalid citation: safe fallback, observable in the trace
        decision = Decision(claim_id=claim.claim_id, decision="undetermined", route="human_review",
                            fraud_score=store.fraud.score, fraud_risk="unknown", fraud_signals=store.fraud.signals,
                            eligible_amount_eur=None, citations=["ev-form-attachments"], confidence=0.0,
                            needs_human_review=True, decision_path=["arbiter failed"],
                            explanation="Erreur interne de l'arbitre : dossier transmis a un gestionnaire.")
    written = tr.run("letter", letter.write, decision, store, registry,
                     default={"explanation": decision.explanation, "letter": "", "generator": "none", "attempts": []})
    decision.explanation = written["explanation"]

    return PipelineResult(claim=claim, validation=validation, store=store, rag_query=query, retrieved=retrieved,
                          decision=decision, letter=written, estimate_extractions=extractions,
                          trace=tr.events, schema_errors=schema_errors(store))


def save(result: PipelineResult, out_root: Path = config.RESULTS_DIR) -> Path:
    out = out_root / result.claim.claim_id
    out.mkdir(parents=True, exist_ok=True)
    dump = lambda name, obj: (out / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    dump("evidence-store.json", result.store.model_dump(mode="json"))
    dump("decision.json", result.decision.model_dump(mode="json"))
    dump("trace.json", {"claim_id": result.claim.claim_id, "total_ms": result.total_ms, "nodes": result.trace,
                        "rag_query": result.rag_query,
                        "retrieved_clauses": [{"clause_id": c.clause_id, "score": c.retrieval_score}
                                              for c in result.retrieved],
                        "schema_errors": result.schema_errors, "letter_generator": result.letter["generator"],
                        "letter_attempts": result.letter["attempts"],
                        "estimate_extractions": result.estimate_extractions})
    (out / "letter.txt").write_text(result.letter["letter"], encoding="utf-8")
    return out
