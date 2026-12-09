"""Node 3c - Contract RAG (PLAN 7.8).

1. Split the contract on "## Clause" -> clause registry {C-01: Clause}.
2. Index: BM25 (own implementation, no extra dependency) + sentence
   embeddings (multilingual MiniLM, already cached for the description
   encoder; set VERICLAIM_RAG_EMBEDDINGS=0 to use BM25 only).
3. The query is built from the EVIDENCE (not from the raw description).
4. Hybrid score 0.5 * BM25 (normalised) + 0.5 * cosine -> top 3.
5. Rule confirmation (`applicable_clauses`) decides which clauses apply;
   retrieval is measured with recall@3 against the expected citations.

policies.json is not searched: it is a direct key lookup (form agent).
"""

from __future__ import annotations

import math
import re
import threading
from collections import Counter
from functools import lru_cache
from pathlib import Path

from .. import config
from ..schemas import Clause, EvidenceStore

TOKEN = re.compile(r"[a-z0-9]+")
STOP = {"the", "a", "an", "of", "and", "or", "is", "are", "be", "to", "in", "on", "by", "it", "when", "from",
        "with", "for", "that", "this", "not", "does", "as", "its", "itself"}


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN.findall(text.lower().replace("_", " ")) if t not in STOP]


@lru_cache(maxsize=4)
def clause_registry(path: str = str(config.CONTRACT_FILE)) -> dict[str, Clause]:
    text = Path(path).read_text(encoding="utf-8")
    registry = {}
    for block in re.split(r"^## ", text, flags=re.M)[1:]:
        head, _, body = block.partition("\n")
        m = re.match(r"Clause\s+(C-\d+)\s*-\s*(.+)", head.strip())
        if m:
            registry[m.group(1)] = Clause(clause_id=m.group(1), title=m.group(2).strip(), text=body.strip())
    return registry


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.docs, self.k1, self.b = docs, k1, b
        self.avgdl = sum(map(len, docs)) / max(1, len(docs))
        df = Counter(t for d in docs for t in set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(d) for d in docs]

    def scores(self, query: list[str]) -> list[float]:
        out = []
        for tf, doc in zip(self.tf, self.docs):
            s = 0.0
            for t in query:
                if t in tf:
                    f = tf[t]
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(doc) / self.avgdl))
            out.append(s)
        return out


class ContractRetriever:
    def __init__(self, registry: dict[str, Clause]):
        self.ids = list(registry)
        self.texts = [f"{c.title}. {c.text}" for c in registry.values()]
        self.bm25 = BM25([tokenize(t) for t in self.texts])
        self.embedder, self.doc_vecs, self.mode = None, None, "bm25"
        if config.RAG_USE_EMBEDDINGS:
            try:
                from sentence_transformers import SentenceTransformer
                self.embedder = SentenceTransformer(config.RAG_EMBEDDING_MODEL, device="cpu")
                self.doc_vecs = self.embedder.encode(self.texts, normalize_embeddings=True)
                self.mode = "hybrid"
            except Exception:  # noqa: BLE001 - offline or missing model: BM25 only
                self.embedder = None

    def search(self, query: str, k: int = config.RAG_TOP_K) -> list[tuple[str, float]]:
        bm = self.bm25.scores(tokenize(query))
        top = max(bm) or 1.0
        bm = [s / top for s in bm]
        if self.embedder is not None:
            q = self.embedder.encode([query], normalize_embeddings=True)[0]
            cos = [float(v @ q) for v in self.doc_vecs]
            scores = [0.5 * a + 0.5 * c for a, c in zip(bm, cos)]
        else:
            scores = bm
        ranked = sorted(zip(self.ids, scores), key=lambda x: -x[1])
        return [(cid, round(s, 4)) for cid, s in ranked[:k]]


_retriever = None
_lock = threading.Lock()


def get_retriever() -> ContractRetriever:
    global _retriever
    with _lock:
        if _retriever is None:
            _retriever = ContractRetriever(clause_registry())
        return _retriever


def build_query(store: EvidenceStore, consistency_status: str) -> str:
    """Query built from evidence values only."""
    parts = []
    declared = (store.get("ev-form-incident-type") or _none()).attributes.get("incident_type")
    described = (store.get("ev-form-description") or _none()).attributes.get("event_type")
    event = declared or (described if described != "unknown" else None)
    if event == "collision":
        parts.append("collision damage covered incident between policy effective dates consistent damage")
    elif event == "mechanical_failure":
        parts.append("mechanical failure without collision excluded from collision damage coverage")
    elif event:
        parts.append(f"{event} damage coverage")
    att = (store.get("ev-form-attachments") or _none()).attributes
    if att.get("missing") or att.get("unreadable"):
        parts.append("missing evidence of the damage description requires human review")
    if consistency_status != "consistent":
        parts.append("material contradictions declared date damage description repair estimate fraud review")
    if store.get("ev-policy-deductible"):
        parts.append("deductible subtracted from eligible repair amount")
    return " ".join(parts) or "claim coverage"


def retrieve(store: EvidenceStore, consistency_status: str) -> tuple[str, list[Clause]]:
    registry = clause_registry()
    query = build_query(store, consistency_status)
    hits = get_retriever().search(query)
    return query, [registry[cid].model_copy(update={"retrieval_score": s}) for cid, s in hits]


class _none:  # tiny helper so that missing evidence reads as empty attributes
    attributes: dict = {}
