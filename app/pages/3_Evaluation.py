"""Evaluation dashboard (PLAN 7.12, page 3): reads results/metrics.json,
produced by `python eval/evaluate.py`."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

import ui  # noqa: E402
from common import load_json  # noqa: E402

from vericlaim import config  # noqa: E402

ui.setup("Evaluation", ":material/monitoring:")
ui.hero("Evaluation", "Mesures sur des dossiers dont la bonne reponse est connue. Les seuils sont regles sur dev, "
                      "les resultats sont rapportes sur test.")
path = config.RESULTS_DIR / "metrics.json"
if not path.exists():
    st.info("Lancez `python eval/generate_cases.py` puis `python eval/evaluate.py`.")
    st.stop()
m = load_json(path)

split = st.segmented_control("Jeu de donnees", ["test", "dev", "official"], default="test",
                             format_func={"test": "Test (rapporte)", "dev": "Dev (reglage)",
                                          "official": "Officiels (4 cas)"}.get) or "test"
s = m["splits"][split]
ui.kpis([
    (str(s["n"]), "Dossiers", None),
    (f"{s['decision_accuracy']:.0%}", "Decisions exactes", None),
    (f"{s['route_accuracy']:.0%}", "Routage exact", None),
    (f"{s['human_review_rate']:.0%}", "Envoyes a un humain", "revue humaine + fraude"),
    (f"{s['fraud']['f1']:.2f}", "F1 detection du risque", f"P {s['fraud']['precision']} / R {s['fraud']['recall']}"),
    (str(s["decisions_without_valid_citation"]), "Sans preuve valide", "objectif : 0"),
])

ROUTES = {"automatic": "Automatique", "human_review": "Revue humaine", "fraud_review": "Revue fraude"}
left, right = st.columns(2, gap="large")
with left:
    st.markdown("##### Routage : attendu / predit")
    cm = pd.DataFrame([{"Attendu": ROUTES[e], "Predit": ROUTES[p], "n": n}
                       for e, row in s["route_confusion"].items() for p, n in row.items()])
    base = alt.Chart(cm).encode(x=alt.X("Predit:N", sort=list(ROUTES.values())),
                                y=alt.Y("Attendu:N", sort=list(ROUTES.values())))
    heat = base.mark_rect(cornerRadius=4).encode(
        color=alt.Color("n:Q", scale=alt.Scale(scheme="blues"), legend=None))
    text = base.mark_text(fontSize=16, fontWeight="bold").encode(
        text="n:Q", color=alt.condition("datum.n > 5", alt.value("white"), alt.value("#1B2433")))
    st.altair_chart((heat + text).properties(height=260), width="stretch")
with right:
    st.markdown("##### Seuil de revue fraude (balayage sur dev)")
    sweep = pd.DataFrame([{"seuil": float(k), "F1": v} for k, v in m["threshold_tuning"]["f1_by_threshold_on_dev"].items()])
    line = alt.Chart(sweep).mark_line(point=True, color=ui.BLUE).encode(
        x=alt.X("seuil:Q", title="seuil du score"), y=alt.Y("F1:Q", scale=alt.Scale(domain=[0, 1])))
    rule = alt.Chart(pd.DataFrame({"seuil": [m["threshold_tuning"]["threshold_in_use"]]})).mark_rule(
        color="#B83227", strokeDash=[5, 4]).encode(x="seuil:Q")
    st.altair_chart((line + rule).properties(height=260), width="stretch")
    st.caption(f"Ligne rouge : seuil utilise ({m['threshold_tuning']['threshold_in_use']}).")

st.markdown("##### Distribution des scores de risque")
dist = pd.DataFrame([{"Attendu": {"1": "Suspect (revue fraude)", "0": "Non suspect", "None": "Incomplet"}[k],
                      "score": v} for k, vals in s["fraud_score_distribution"].items() for v in vals])
if not dist.empty:
    st.altair_chart(alt.Chart(dist).mark_circle(size=90, opacity=.7).encode(
        x=alt.X("score:Q", scale=alt.Scale(domain=[0, 1])), y=alt.Y("Attendu:N", title=None),
        yOffset="jitter:Q", color=alt.Color("Attendu:N", legend=None,
                                            scale=alt.Scale(domain=["Non suspect", "Incomplet", "Suspect (revue fraude)"],
                                                            range=["#1E8E5A", "#9AA4B5", "#B83227"]))
    ).transform_calculate(jitter="random()").properties(height=170), width="stretch")

st.markdown("##### Erreurs")
if s["errors"]:
    for e in s["errors"]:
        ui.check("warn", f"{e['claim_id']} ({e['category']}) : attendu {ROUTES[e['expected_route']]}, obtenu "
                         f"{ROUTES[e['pred_route']]} - signaux {', '.join(e['fraud_signals']) or 'aucun'}.")
else:
    ui.check("ok", "Aucune erreur sur ce jeu.")

st.markdown("##### Exploitation")
o = m["operations"]
ui.kpis([(f"{o['latency_ms_mean']:.0f} ms", "Latence moyenne", None), (f"{o['latency_ms_p95']:.0f} ms", "Latence p95", None),
         (f"{o['cold_start_ms'] / 1000:.0f} s", "Demarrage a froid", "chargement des modeles"),
         (f"{o['estimated_cost_eur_per_claim']:.2f} EUR", "Cout par dossier", "tout est local"),
         (str(sum(o["agent_failures"].values())), "Agents en echec", None)])

r1, r2 = st.columns(2, gap="large")
with r1:
    st.markdown("##### Comportement degrade (CLM-SYN-001)")
    labels = {"no_image": "Sans photo", "no_document": "Sans devis", "description_model_unavailable": "Sans modele texte"}
    for k, v in m["robustness_clm_syn_001"].items():
        ui.check("info", f"{labels.get(k, k)} : {ui.DECISION[v['decision']][0]}, {ROUTES[v['route']]}")
    ui.check("info", f"Cas en attente du modele vision : {m['pending_vision_cases']['n']}")
with r2:
    if m.get("description_encoder"):
        st.markdown("##### Encodeur de description (validation)")
        d = m["description_encoder"]
        st.dataframe(pd.DataFrame({h: d[h] for h in ("event_type", "zone", "severity", "vague")}).T
                     .rename(columns={"accuracy": "Accuracy", "macro_f1": "Macro-F1", "coverage_at_0.6": "Couverture >= 0,6"}),
                     width="stretch")
