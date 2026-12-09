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

import json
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
        "with", "for", "that", "this", "not", "does", "as", "its", "itself",
        "le", "la", "les", "de", "des", "du", "un", "une", "et", "ou", "en", "au", "aux", "par", "pour", "dans",
        "sur", "est", "sont", "qui", "que", "a", "l", "d", "s", "son", "sa", "ses", "lorsque", "il", "elle"}


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN.findall(text.lower().replace("_", " ")) if t not in STOP]


# The official contract is plain text: its clauses are turned into rules here, by hand, once.
# Each rule has a ROLE; the arbiter asks for a role, never for a clause number.
BASE_RULES = {
    "C-01": [{"role": "coverage", "event": "collision", "coverage": "collision_damage",
              "if": "le sinistre est une collision", "then": "la garantie collision_damage doit figurer dans la police"},
             {"role": "period", "if": "le sinistre survient hors de la periode de validite", "then": "non couvert"}],
    "C-02": [{"role": "exclusion", "events": ["mechanical_failure"],
              "if": "le sinistre est une panne mecanique sans collision", "then": "non couvert"}],
    "C-03": [{"role": "evidence", "if": "une piece obligatoire manque ou est illisible", "then": "revue humaine"}],
    "C-04": [{"role": "fraud_review", "if": "le score de risque atteint 0,5 ou les pieces sont incoherentes",
              "then": "revue fraude"}],
    "C-05": [{"role": "deductible", "if": "le sinistre est couvert", "then": "la franchise est deduite"}],
}
CONTRACTS = ("base", "extended")


@lru_cache(maxsize=4)
def clause_registry(contract: str = "base") -> dict[str, Clause]:
    """{clause_id: Clause} with its rules. "base" = official contract, "extended" = data/extended."""
    if contract == "extended":
        data = json.loads(config.EXTENDED_CONTRACT_FILE.read_text(encoding="utf-8"))
        return {c["id"]: Clause(clause_id=c["id"], title=c["title"], text=c["text"], chapter=c["chapter"],
                                rules=c.get("rules", [])) for c in data["clauses"]}
    text = Path(config.CONTRACT_FILE).read_text(encoding="utf-8")
    registry = {}
    for block in re.split(r"^## ", text, flags=re.M)[1:]:
        head, _, body = block.partition("\n")
        m = re.match(r"Clause\s+(C-\d+)\s*-\s*(.+)", head.strip())
        if m:
            registry[m.group(1)] = Clause(clause_id=m.group(1), title=m.group(2).strip(), text=body.strip(),
                                          rules=BASE_RULES.get(m.group(1), []))
    return registry


def all_clauses() -> dict[str, Clause]:
    """Every clause of every contract (clause ids do not overlap), for display."""
    out = {}
    for contract in CONTRACTS:
        if contract == "base" or config.EXTENDED_CONTRACT_FILE.exists():
            out.update(clause_registry(contract))
    return out


def contract_of(store: EvidenceStore) -> str:
    ev = store.get("ev-policy-coverage")
    return (ev.attributes.get("contract") if ev else None) or "base"


def render_markdown(contract: str = "extended") -> str:
    """Human-readable version of a contract with its rules (data/extended/contract-extended.md)."""
    data = json.loads(config.EXTENDED_CONTRACT_FILE.read_text(encoding="utf-8"))
    lines = [f"# {data['title']}", "", f"> {data['notice']}", ""]
    chapter = None
    for c in data["clauses"]:
        if c["chapter"] != chapter:
            chapter = c["chapter"]
            lines += [f"## {chapter}", ""]
        lines += [f"### Clause {c['id']} - {c['title']}", "", c["text"], ""]
        for r in c.get("rules", []):
            lines += [f"- *Regle appliquee par l'arbitre* (`{r['role']}`) : **si** {r['if']}, **alors** {r['then']}.", ""]
    return "\n".join(lines)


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
                self.embedder = SentenceTransformer(config.local_or_hub(config.RAG_EMBEDDING_MODEL), device="cpu")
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


_retrievers: dict[str, ContractRetriever] = {}
_lock = threading.Lock()


def get_retriever(contract: str = "base") -> ContractRetriever:
    with _lock:
        if contract not in _retrievers:
            with config.MODEL_LOAD_LOCK:
                _retrievers[contract] = ContractRetriever(clause_registry(contract))
        return _retrievers[contract]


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


EVENT_QUERY_FR = {
    "collision": "dommages collision choc accident vehicule garantie",
    "theft": "vol tentative de vol vehicule garantie plainte",
    "glass": "bris de glace pare-brise vitres garantie plafond",
    "vandalism": "vandalisme dommages volontaires tiers garantie plainte",
    "other": "evenements climatiques grele tempete garantie",
    "mechanical_failure": "panne mecanique usure defaut entretien exclus",
}


def build_query_fr(store: EvidenceStore, consistency_status: str) -> str:
    """Same idea as `build_query`, in French, for the extended contract (written in French)."""
    declared = (store.get("ev-form-incident-type") or _none()).attributes.get("incident_type")
    described = (store.get("ev-form-description") or _none()).attributes.get("event_type")
    event = declared or (described if described != "unknown" else None)
    parts = [EVENT_QUERY_FR.get(event, "sinistre garantie")]
    att = (store.get("ev-form-attachments") or _none()).attributes
    if att.get("missing") or att.get("unreadable"):
        parts.append("pieces justificatives manquantes description photographies devis")
    if consistency_status != "consistent":
        parts.append("contradictions importantes date description devis examen approfondi fraude")
    if event in ("theft", "vandalism") and (store.get("ev-form-police-report") or _none()).attributes.get("filed")             is not True:
        parts.append("depot de plainte recepisse manquant obligation de l'assure")
    if store.get("ev-form-declared-at"):
        parts.append("delai de declaration du sinistre jours ouvres")
    parts.append("periode de validite prise d'effet date d'echeance")
    parts.append("indemnite franchise deduite plafond de garantie vetuste age du vehicule")
    return " ".join(parts)


def retrieve(store: EvidenceStore, consistency_status: str) -> tuple[str, list[Clause]]:
    contract = contract_of(store)
    registry = clause_registry(contract)
    if contract == "extended":
        query, k = build_query_fr(store, consistency_status), config.RAG_TOP_K_EXTENDED
    else:
        query, k = build_query(store, consistency_status), config.RAG_TOP_K
    hits = get_retriever(contract).search(query, k=k)
    return query, [registry[cid].model_copy(update={"retrieval_score": s}) for cid, s in hits]


class _none:  # tiny helper so that missing evidence reads as empty attributes
    attributes: dict = {}
