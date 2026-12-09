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
ui.hero("File de revue", "Les dossiers à risque et incomplets passent en premier. Chaque décision se lit preuve par "
                         "preuve, clause par clause.", eyebrow="Espace gestionnaire")

include_eval = st.toggle("Inclure les dossiers d'évaluation générés (66 + 24 contrat étendu)", value=False)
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
ui.kpis([(str(counts["fraud_review"]), "Revue fraude", "contradictions importantes"),
         (str(counts["human_review"]), "Revue humaine", "pièce manquante ou doute"),
         (str(counts["automatic"]), "Traités automatiquement", "décision sûre et citée"),
         (str(sum(i["reviewed"] for i in items)), "Validés par un gestionnaire", None)])

table = pd.DataFrame([{
    "Dossier": i["claim_id"], "Contrat": "étendu" if i.get("contract") == "extended" else "officiel",
    "Route": ui.ROUTE[i["route"]][0], "Décision": ui.DECISION[i["decision"]][0],
    "Risque": i["fraud_score"], "Montant": "—" if i["eligible_amount_eur"] is None else ui.eur(i["eligible_amount_eur"]), "Traité": "✓" if i["reviewed"] else ""}
    for i in items])
event = st.dataframe(
    table, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
    column_config={"Risque": st.column_config.ProgressColumn("Risque", min_value=0, max_value=1, format="%.2f")})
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
ev_attr = lambda i, k: evidences.get(i, {}).get("attributes", {}).get(k)
facts = [("Police", (claim.policy_id if claim else None) or "-"),
         ("Contrat", "étendu (24 clauses)" if item.get("contract") == "extended" else "officiel (5 clauses)"),
         ("Type déclaré", ev_attr("ev-form-incident-type", "incident_type") or "-"),
         ("Date du sinistre", ev_attr("ev-form-incident-date", "incident_date") or "-"),
         ("Montant réclamé", f"{ev_attr('ev-form-amount', 'amount_eur'):.0f} €" if ev_attr("ev-form-amount", "amount_eur")
          is not None else "-"),
         ("Devis", f"{ev_attr('ev-pdf-estimate-amount', 'amount_eur'):.0f} €"
          if ev_attr("ev-pdf-estimate-amount", "amount_eur") is not None else "absent")]
st.markdown('<div class="vc-dossier">' + "".join(f"<div><small>{ui.esc(k)}</small><b>{ui.esc(v)}</b></div>"
                                                  for k, v in facts) + "</div>", unsafe_allow_html=True)
tab_dec, tab_cl, tab_ag, tab_ev, tab_trace = st.tabs(["Décision", "Contrat appliqué", "Agents", "Preuves citées",
                                                      "Trace et actions"])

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
        st.markdown("##### Cohérence entre les pièces")
        status = store["consistency"]["status"]
        ui.check({"consistent": "ok", "ambiguous": "warn", "inconsistent": "err"}[status],
                 {"consistent": "Pièces cohérentes entre elles.", "ambiguous": "Incohérence non concluante.",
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
        a = ev.get("attributes", {})
        st.caption(f"Vision : {ui.vision_summary(a)} · confiance {ev.get('confidence', 0):.2f}"
                   + (f" · P(abîmé) {a['zone_probs']['damaged']:.2f}" if a.get("zone_probs") else "")
                   + (" · CNN non appliqué (illustration)" if a.get("damage_model_skipped") else ""))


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
    st.caption("Chaque élément ci-dessous est cité par la décision et a été vérifié automatiquement.")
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

with tab_ag:
    st.caption("Carnet de preuves complet, regroupé par agent spécialiste. Violet : modèle d'IA ; vert : règle "
               "déterministe. La confiance s'affiche à droite (moins de 0,7 : la preuve ne peut pas décider seule).")
    ui.agent_groups(store["evidences"])

with tab_trace:
    if trace:
        st.markdown("##### Exécution (durée par agent)")
        ui.pipeline(trace["nodes"])
        st.caption(f"Requête de recherche de clauses, construite à partir des preuves : {trace.get('rag_query')}")
        st.caption("Clauses retrouvées : " + ", ".join(f"{c['clause_id']} ({c['score']:.2f})"
                                                       for c in trace.get("retrieved_clauses", [])))
    st.markdown("##### Action du gestionnaire")
    if item["reviewed"]:
        r = load_json(item["dir"] / "review.json")
        ui.check("info", f"Déjà traité le {r['at']} : {r['action']}. {r.get('comment') or ''}")
    with st.form("review"):
        action = st.radio("Action", ["Valider la décision", "Corriger la décision", "Demander une pièce au client"],
                          horizontal=True)
        new_decision = st.selectbox("Décision corrigée", ["covered", "not_covered", "undetermined"],
                                    format_func=lambda x: ui.DECISION[x][0])
        comment = st.text_area("Commentaire / pièce demandée")
        if st.form_submit_button("Enregistrer", type="primary"):
            (item["dir"] / "review.json").write_text(json.dumps({
                "action": action, "corrected_decision": new_decision if action.startswith("Corriger") else None,
                "comment": comment, "at": datetime.now().isoformat(timespec="seconds")}, indent=2,
                ensure_ascii=False), encoding="utf-8")
            st.success("Action enregistrée.")

ui.footer()
