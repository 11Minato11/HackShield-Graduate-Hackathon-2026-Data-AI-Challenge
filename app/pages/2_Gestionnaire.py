"""Claims handler workspace (PLAN 7.12, page 2): review queue sorted by route
and risk score, decision sheet, clickable evidence, handler actions."""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from common import DECISION_LABEL, ROUTE_LABEL, ROUTE_ORDER, badge, load_claim_for, load_json, result_dirs  # noqa: E402

from vericlaim.nodes.contract_rag import clause_registry  # noqa: E402

st.set_page_config(page_title="Espace gestionnaire", page_icon=":material/fact_check:", layout="wide")
st.title("File de revue")

include_eval = st.toggle("Inclure les dossiers d'evaluation generes", value=False)
items = []
for d in result_dirs(include_eval):
    dec = load_json(d / "decision.json")
    review = load_json(d / "review.json") if (d / "review.json").exists() else None
    items.append({"dir": d, **dec, "review": review})
if not items:
    st.info("Aucun resultat : lancez `python -m vericlaim.run --all` ou le bouton de la page d'accueil.")
    st.stop()
items.sort(key=lambda x: (ROUTE_ORDER[x["route"]], -x["fraud_score"]))

table = pd.DataFrame([{"Dossier": i["claim_id"], "Route": ROUTE_LABEL[i["route"]],
                       "Decision": DECISION_LABEL[i["decision"]], "Score de risque": i["fraud_score"],
                       "Montant": i["eligible_amount_eur"], "Traite": "oui" if i["review"] else ""} for i in items])
st.dataframe(table, hide_index=True, width="stretch")

choice = st.selectbox("Ouvrir un dossier", [i["claim_id"] for i in items])
item = next(i for i in items if i["claim_id"] == choice)
store = load_json(item["dir"] / "evidence-store.json")
trace = load_json(item["dir"] / "trace.json") if (item["dir"] / "trace.json").exists() else {}
evidences = {e["evidence_id"]: e for e in store["evidences"]}
clauses = clause_registry()
claim = load_claim_for(choice)
files = {a.name: Path(a.path) for a in claim.attachments} if claim else {}

st.divider()
st.markdown(f"## {choice} - {DECISION_LABEL[item['decision']]} - {badge(item['route'])}")
m1, m2, m3, m4 = st.columns(4)
m1.metric("Montant eligible", f"{item['eligible_amount_eur']:.0f} EUR" if item["eligible_amount_eur"] is not None else "-")
m2.metric("Score de risque", f"{item['fraud_score']:.2f}", item["fraud_risk"], delta_color="off")
m3.metric("Confiance", f"{item['confidence']:.2f}")
m4.metric("Coherence", store["consistency"]["status"])
st.write(item["explanation"])

with st.expander("Raisonnement de l'arbitre (questions Q1 a Q5)", expanded=True):
    for step in item.get("decision_path", []):
        st.markdown(f"- {step}")
if store["fraud"]["details"]:
    st.markdown("**Signaux de risque** (un signal n'est pas une preuve de fraude, C-04)")
    st.dataframe(pd.DataFrame([{"Signal": s["name"], "Poids": s["weight"], "Preuves": ", ".join(s["evidence_ids"]),
                                "Explication": s["explanation"]} for s in store["fraud"]["details"]]),
                 hide_index=True, width="stretch")


def show_source(ev: dict) -> None:
    ref = ev.get("source_ref", "")
    name, _, anchor = ref.partition("#")
    path = files.get(name)
    if ev["source_type"] == "pdf" and path and path.exists():
        line = int(anchor[1:]) if anchor.startswith("L") and anchor[1:].isdigit() else None
        text = path.read_text(encoding="utf-8", errors="replace") if path.suffix == ".txt" else ""
        for i, l in enumerate(text.splitlines(), 1):
            st.markdown(f":orange-background[**{l}**]" if i == line else f"`{l}`")
    elif ev["source_type"] == "image" and path and path.exists():
        if path.suffix.lower() == ".svg":
            st.markdown(path.read_text(encoding="utf-8"), unsafe_allow_html=True)
        else:
            st.image(str(path), width=420)
        st.caption("Encadrement de la zone : disponible quand le modele vision sera branche.")


st.markdown("### Citations")
for cid in item["citations"]:
    if cid in evidences:
        ev = evidences[cid]
        with st.expander(f"{cid} - {ev['claim']} (confiance {ev['confidence']:.2f})"):
            st.caption(f"Source : {ev['source_type']} - {ev['source_ref']}")
            show_source(ev)
            st.json(ev["attributes"], expanded=False)
    elif cid in clauses:
        with st.expander(f"{cid} - {clauses[cid].title}"):
            st.write(clauses[cid].text)
    else:
        st.error(f"{cid} : citation introuvable")

with st.expander("Toutes les preuves du carnet"):
    st.dataframe(pd.DataFrame([{"evidence_id": e["evidence_id"], "source": e["source_type"], "affirmation": e["claim"],
                                "confiance": e["confidence"]} for e in store["evidences"]]),
                 hide_index=True, width="stretch")
if trace:
    with st.expander("Trace d'execution"):
        st.dataframe(pd.DataFrame(trace["nodes"]), hide_index=True)
        st.caption(f"Requete RAG : {trace.get('rag_query')} -> {trace.get('retrieved_clauses')}")

st.markdown("### Action du gestionnaire")
with st.form("review"):
    action = st.radio("Action", ["Valider la decision", "Corriger la decision", "Demander une piece au client"],
                      horizontal=True)
    new_decision = st.selectbox("Decision corrigee", ["covered", "not_covered", "undetermined"])
    comment = st.text_area("Commentaire / piece demandee")
    if st.form_submit_button("Enregistrer"):
        (item["dir"] / "review.json").write_text(json.dumps({
            "action": action, "corrected_decision": new_decision if action.startswith("Corriger") else None,
            "comment": comment, "at": datetime.now().isoformat(timespec="seconds")}, indent=2, ensure_ascii=False),
            encoding="utf-8")
        st.success("Action enregistree (review.json).")
