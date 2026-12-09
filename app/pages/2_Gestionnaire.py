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

import ui  # noqa: E402
from common import ROUTE_ORDER, load_claim_for, load_json, result_dirs  # noqa: E402

from vericlaim.nodes.contract_rag import all_clauses  # noqa: E402

ui.setup("Gestionnaire", ":material/fact_check:")
ui.hero("File de revue", "Les dossiers a risque et incomplets passent en premier. Chaque decision se lit preuve par "
                         "preuve.")

include_eval = st.toggle("Inclure les dossiers d'evaluation generes", value=False)
items = []
for d in result_dirs(include_eval):
    dec = load_json(d / "decision.json")
    dec["dir"] = d
    dec["reviewed"] = (d / "review.json").exists()
    items.append(dec)
if not items:
    st.info("Aucun resultat : traitez les dossiers de reference depuis l'accueil.")
    st.stop()
items.sort(key=lambda x: (ROUTE_ORDER[x["route"]], -x["fraud_score"]))

counts = {r: sum(i["route"] == r for i in items) for r in ui.ROUTE}
ui.kpis([(str(counts["fraud_review"]), "Revue fraude", None), (str(counts["human_review"]), "Revue humaine", None),
         (str(counts["automatic"]), "Traites automatiquement", None),
         (str(sum(i["reviewed"] for i in items)), "Dossiers traites par un gestionnaire", None)])

table = pd.DataFrame([{
    "Dossier": i["claim_id"], "Contrat": "étendu" if i.get("contract") == "extended" else "officiel",
    "Route": ui.ROUTE[i["route"]][0], "Decision": ui.DECISION[i["decision"]][0],
    "Risque": i["fraud_score"], "Montant (EUR)": i["eligible_amount_eur"], "Traite": "✓" if i["reviewed"] else ""}
    for i in items])
event = st.dataframe(
    table, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
    column_config={"Risque": st.column_config.ProgressColumn("Risque", min_value=0, max_value=1, format="%.2f"),
                   "Montant (EUR)": st.column_config.NumberColumn(format="%.0f")})
rows = event.selection.rows if event and event.selection else []
wanted = st.query_params.get("claim")     # ?claim=CLM-... opens that file directly
item = items[rows[0]] if rows else next((i for i in items if i["claim_id"] == wanted), items[0])
st.caption("Cliquez sur une ligne pour ouvrir le dossier.")

store = load_json(item["dir"] / "evidence-store.json")
trace = load_json(item["dir"] / "trace.json") if (item["dir"] / "trace.json").exists() else {}
evidences = {e["evidence_id"]: e for e in store["evidences"]}
clauses = all_clauses()
claim = load_claim_for(item["claim_id"])
files = {a.name: Path(a.path) for a in claim.attachments} if claim else {}

ui.banner(item)
tab_dec, tab_cl, tab_ev, tab_all, tab_trace = st.tabs(["Décision", "Contrat appliqué", "Preuves citées",
                                                       "Carnet complet", "Trace et actions"])

with tab_dec:
    st.markdown("##### Raisonnement de l'arbitre")
    ui.decision_path(item.get("decision_path", []))
    st.markdown("##### Explication")
    st.write(item["explanation"])
    left, right = st.columns(2)
    with left:
        st.markdown("##### Signaux de risque")
        ui.signal_bars(store["fraud"].get("details", []), store["fraud"]["score"])
    with right:
        st.markdown("##### Coherence entre les pieces")
        status = store["consistency"]["status"]
        ui.check({"consistent": "ok", "ambiguous": "warn", "inconsistent": "err"}[status],
                 {"consistent": "Pieces coherentes entre elles.", "ambiguous": "Incoherence non concluante.",
                  "inconsistent": "Contradictions importantes."}[status])
        for issue in store["consistency"]["issues"]:
            ui.check("warn", issue)


def show_source(ev: dict) -> None:
    name, _, anchor = ev.get("source_ref", "").partition("#")
    path = files.get(name)
    if not (path and path.exists()):
        return
    if ev["source_type"] == "pdf" and path.suffix == ".txt":
        line = int(anchor[1:]) if anchor.startswith("L") and anchor[1:].isdigit() else None
        rows = []
        for i, text in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            style = "background:#FFF1C9;font-weight:700;" if i == line else ""
            rows.append(f'<div style="{style}padding:2px 6px;font-family:Consolas,monospace;font-size:.82rem">'
                        f"{ui.esc(text)}</div>")
        st.markdown('<div style="border:1px solid #E3E8F0;border-radius:8px;padding:6px">' + "".join(rows)
                    + "</div>", unsafe_allow_html=True)
    elif ev["source_type"] == "image":
        if path.suffix.lower() == ".svg":
            st.markdown(f'<div style="max-width:420px">{path.read_text(encoding="utf-8")}</div>',
                        unsafe_allow_html=True)
        else:
            st.image(str(path), width=420)
        st.caption("Encadrement de la zone : disponible quand le modele vision sera branche.")


with tab_cl:
    contract = item.get("contract", "base")
    st.caption(("Contrat d'origine (5 clauses, C-01 à C-05)" if contract == "base" else
                "Contrat étendu (24 clauses : garanties, exclusions, obligations, indemnisation)")
               + " · chaque ligne est une condition d'une clause, vérifiée par l'arbitre avec des preuves. "
               "« Recherche » indique si la recherche de clauses avait aussi retrouvé cette clause.")
    if item.get("clause_checks"):
        ui.clause_grid(item["clause_checks"], clauses)
    else:
        st.info("Décision produite avant l'ajout de la grille : retraitez le dossier depuis l'accueil.")


with tab_ev:
    st.caption("Chaque element ci-dessous est cite par la decision et a ete verifie automatiquement.")
    for cid in item["citations"]:
        if cid in evidences:
            ev = evidences[cid]
            ui.evidence_card(ev)
            if ev["source_type"] in ("pdf", "image"):
                with st.expander(f"Voir la source de {cid}"):
                    show_source(ev)
        elif cid in clauses:
            ui.clause_card(cid, clauses[cid].title, clauses[cid].text)
        else:
            ui.check("err", f"{cid} : citation introuvable")

with tab_all:
    for ev in store["evidences"]:
        ui.evidence_card(ev)

with tab_trace:
    if trace:
        st.markdown("##### Execution")
        ui.pipeline(trace["nodes"])
        st.caption(f"Requete RAG construite a partir des preuves : {trace.get('rag_query')}")
        st.caption("Clauses retrouvees : " + ", ".join(f"{c['clause_id']} ({c['score']:.2f})"
                                                       for c in trace.get("retrieved_clauses", [])))
    st.markdown("##### Action du gestionnaire")
    if item["reviewed"]:
        r = load_json(item["dir"] / "review.json")
        ui.check("info", f"Deja traite le {r['at']} : {r['action']}. {r.get('comment') or ''}")
    with st.form("review"):
        action = st.radio("Action", ["Valider la decision", "Corriger la decision", "Demander une piece au client"],
                          horizontal=True)
        new_decision = st.selectbox("Decision corrigee", ["covered", "not_covered", "undetermined"],
                                    format_func=lambda x: ui.DECISION[x][0])
        comment = st.text_area("Commentaire / piece demandee")
        if st.form_submit_button("Enregistrer", type="primary"):
            (item["dir"] / "review.json").write_text(json.dumps({
                "action": action, "corrected_decision": new_decision if action.startswith("Corriger") else None,
                "comment": comment, "at": datetime.now().isoformat(timespec="seconds")}, indent=2,
                ensure_ascii=False), encoding="utf-8")
            st.success("Action enregistree.")
