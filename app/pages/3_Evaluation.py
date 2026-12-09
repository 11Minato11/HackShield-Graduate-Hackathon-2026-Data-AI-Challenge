"""Evaluation dashboard (PLAN 7.12, page 3): reads results/metrics.json,
produced by `python eval/evaluate.py`."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from common import load_json  # noqa: E402

from vericlaim import config  # noqa: E402

st.set_page_config(page_title="Evaluation", page_icon=":material/monitoring:", layout="wide")
st.title("Evaluation")
path = config.RESULTS_DIR / "metrics.json"
if not path.exists():
    st.info("Lancez `python eval/generate_cases.py` puis `python eval/evaluate.py`.")
    st.stop()
m = load_json(path)

split = st.radio("Jeu", ["test", "dev", "official"], horizontal=True,
                 captions=["rapporte, jamais utilise pour regler", "reglage des seuils", "4 cas fournis"])
s = m["splits"][split]
c = st.columns(5)
c[0].metric("Dossiers", s["n"])
c[1].metric("Exactitude decision", f"{s['decision_accuracy']:.0%}")
c[2].metric("Exactitude routage", f"{s['route_accuracy']:.0%}")
c[3].metric("Taux de revue humaine", f"{s['human_review_rate']:.0%}")
c[4].metric("Decisions sans citation valide", s["decisions_without_valid_citation"])

left, right = st.columns(2)
with left:
    st.subheader("Matrice de confusion du routage")
    st.caption("lignes : attendu - colonnes : predit")
    st.dataframe(pd.DataFrame(s["route_confusion"]).T, width="stretch")
    st.subheader("Detection des signaux de risque")
    f = s["fraud"]
    st.write(f"Precision **{f['precision']}** - rappel **{f['recall']}** - F1 **{f['f1']}** "
             f"(TP {f['tp']}, FP {f['fp']}, FN {f['fn']}, TN {f['tn']})")
    if f["false_positives"] or f["false_negatives"]:
        st.write(f"Faux positifs : {f['false_positives']} - faux negatifs : {f['false_negatives']}")
with right:
    st.subheader("Seuil de revue fraude (regle sur dev)")
    sweep = m["threshold_tuning"]["f1_by_threshold_on_dev"]
    st.line_chart(pd.DataFrame({"F1 (dev)": sweep}).rename_axis("seuil"))
    st.caption(f"Seuil utilise : {m['threshold_tuning']['threshold_in_use']} - meilleur sur dev : "
               f"{m['threshold_tuning']['best_threshold_on_dev']}")
    st.subheader("Autres mesures")
    st.write(f"Rappel@3 du RAG : {s['rag_recall_at_3']} - clauses attendues citees : "
             f"{s['required_clauses_cited_rate']:.0%} - erreurs de schema : {s['schema_errors']}")

st.subheader("Erreurs")
st.dataframe(pd.DataFrame(s["errors"]) if s["errors"] else pd.DataFrame([{"": "aucune erreur"}]),
             hide_index=True, width="stretch")

st.subheader("Exploitation")
o = m["operations"]
c = st.columns(4)
c[0].metric("Latence moyenne", f"{o['latency_ms_mean']:.0f} ms")
c[1].metric("Latence p95", f"{o['latency_ms_p95']:.0f} ms")
c[2].metric("Demarrage a froid", f"{o['cold_start_ms'] / 1000:.1f} s")
c[3].metric("Cout par dossier", f"{o['estimated_cost_eur_per_claim']:.2f} EUR")
st.caption(o["cost_note"])
st.write("Comportement degrade (CLM-SYN-001) :")
st.json(m["robustness_clm_syn_001"])
st.write(f"Cas en attente du modele vision : {m['pending_vision_cases']}")

if m.get("description_encoder"):
    st.subheader("Encodeur de description (validation)")
    d = m["description_encoder"]
    st.dataframe(pd.DataFrame({h: d[h] for h in ("event_type", "zone", "severity", "vague")}).T,
                 width="stretch")
