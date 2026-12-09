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
ui.hero("Évaluation", "Mesures sur des dossiers dont la bonne réponse est connue. Les poids et le seuil sont réglés "
                      "sur dev ; les résultats sont rapportés sur test, jamais utilisé pour le réglage.",
        eyebrow="Protocole dev / test")
FONT = "Plus Jakarta Sans, Segoe UI, sans-serif"


def styled(chart):
    return (chart.configure_axis(labelFont=FONT, titleFont=FONT, labelColor="#5B6474", titleColor="#3A4354",
                                 gridColor="#EEF1F6", domainColor="#D9E0EA", labelFontSize=12)
            .configure_view(strokeWidth=0).configure_text(font=FONT))
path = config.RESULTS_DIR / "metrics.json"
if not path.exists():
    st.info("Lancez `python eval/generate_cases.py` puis `python eval/evaluate.py`.")
    st.stop()
m = load_json(path)

split = st.segmented_control("Jeu de données", ["test", "dev", "official"], default="test",
                             format_func={"test": "Test (rapporté)", "dev": "Dev (réglage)",
                                          "official": "Officiels (4 cas)"}.get) or "test"
s = m["splits"][split]
ui.kpis([
    (str(s["n"]), "Dossiers", None),
    (f"{s['decision_accuracy']:.0%}", "Décisions exactes", None),
    (f"{s['route_accuracy']:.0%}", "Routage exact", "auto / humain / fraude"),
    (f"{s['human_review_rate']:.0%}", "Envoyés à un humain", "revue humaine + fraude"),
    (f"{s['fraud']['f1']:.2f}", "F1 détection du risque", f"P {s['fraud']['precision']} / R {s['fraud']['recall']}"),
    (str(s["decisions_without_valid_citation"]), "Sans preuve valide", "objectif : 0"),
])

ROUTES = {"automatic": "Automatique", "human_review": "Revue humaine", "fraud_review": "Revue fraude"}
left, right = st.columns(2, gap="large")
with left:
    st.markdown("##### Routage : attendu / prédit")
    cm = pd.DataFrame([{"Attendu": ROUTES[e], "Prédit": ROUTES[p], "n": n}
                       for e, row in s["route_confusion"].items() for p, n in row.items()])
    base = alt.Chart(cm).encode(x=alt.X("Prédit:N", sort=list(ROUTES.values()), axis=alt.Axis(labelAngle=0)),
                                y=alt.Y("Attendu:N", sort=list(ROUTES.values())))
    heat = base.mark_rect(cornerRadius=8, stroke="white", strokeWidth=3).encode(
        color=alt.Color("n:Q", scale=alt.Scale(range=["#F1F4F9", ui.TEAL, ui.INDIGO]), legend=None))
    text = base.mark_text(fontSize=18, fontWeight="bold").encode(
        text="n:Q", color=alt.condition("datum.n > 3", alt.value("white"), alt.value("#1B2433")))
    st.altair_chart(styled((heat + text).properties(height=260)), width="stretch")
with right:
    st.markdown("##### Seuil de revue fraude (balayage sur dev)")
    sweep = pd.DataFrame([{"seuil": float(k), "F1": v} for k, v in m["threshold_tuning"]["f1_by_threshold_on_dev"].items()])
    line = alt.Chart(sweep).mark_area(line={"color": ui.INDIGO, "strokeWidth": 3}, point={"color": ui.INDIGO, "size": 70},
                                      color=alt.Gradient(gradient="linear", x1=1, x2=1, y1=1, y2=0,
                                                         stops=[alt.GradientStop(color="rgba(18,179,168,0.02)", offset=0),
                                                                alt.GradientStop(color="rgba(18,179,168,0.35)", offset=1)])
                                      ).encode(
        x=alt.X("seuil:Q", title="seuil du score"), y=alt.Y("F1:Q", scale=alt.Scale(domain=[0, 1])))
    rule = alt.Chart(pd.DataFrame({"seuil": [m["threshold_tuning"]["threshold_in_use"]]})).mark_rule(
        color=ui.AMBER, strokeDash=[6, 4], strokeWidth=2.5).encode(x="seuil:Q")
    st.altair_chart(styled((line + rule).properties(height=260)), width="stretch")
    st.caption(f"Ligne ambre : seuil utilisé ({m['threshold_tuning']['threshold_in_use']}), choisi sur dev uniquement.")

f = s["fraud"]
c1, c2 = st.columns([1, 2], gap="large")
with c1:
    st.markdown("##### Détection du risque : matrice de confusion")
    fm = pd.DataFrame([{"Réel": "Suspect", "Prédit": "Fraude", "n": f["tp"]},
                       {"Réel": "Suspect", "Prédit": "Normal", "n": f["fn"]},
                       {"Réel": "Non suspect", "Prédit": "Fraude", "n": f["fp"]},
                       {"Réel": "Non suspect", "Prédit": "Normal", "n": f["tn"]}])
    fb = alt.Chart(fm).encode(x=alt.X("Prédit:N", sort=["Fraude", "Normal"], axis=alt.Axis(labelAngle=0)),
                              y=alt.Y("Réel:N", sort=["Suspect", "Non suspect"]))
    st.altair_chart(styled((fb.mark_rect(cornerRadius=8, stroke="white", strokeWidth=3).encode(
        color=alt.Color("n:Q", scale=alt.Scale(range=["#F1F4F9", ui.INDIGO]), legend=None))
        + fb.mark_text(fontSize=20, fontWeight="bold").encode(
            text="n:Q", color=alt.condition("datum.n > 3", alt.value("white"), alt.value("#1B2433"))))
        .properties(height=220)), width="stretch")
    st.caption(f"Faux positifs : {', '.join(f['false_positives']) or 'aucun'} · faux négatifs : "
               f"{', '.join(f['false_negatives']) or 'aucun'}")
with c2:
    st.markdown("##### Distribution des scores de risque")
    dist = pd.DataFrame([{"Attendu": {"1": "Suspect (revue fraude)", "0": "Non suspect", "None": "Incomplet"}[k],
                          "score": v} for k, vals in s["fraud_score_distribution"].items() for v in vals])
    if not dist.empty:
        pts = alt.Chart(dist).mark_circle(size=140, opacity=.75, stroke="white", strokeWidth=1.5).encode(
            x=alt.X("score:Q", scale=alt.Scale(domain=[0, 1]), title="score de risque"),
            y=alt.Y("Attendu:N", title=None), yOffset="jitter:Q",
            color=alt.Color("Attendu:N", legend=None,
                            scale=alt.Scale(domain=["Non suspect", "Incomplet", "Suspect (revue fraude)"],
                                            range=[ui.GREEN, "#9AA4B5", ui.RED])),
            tooltip=["Attendu", "score"]).transform_calculate(jitter="random()")
        thr = alt.Chart(pd.DataFrame({"x": [m["threshold_tuning"]["threshold_in_use"]]})).mark_rule(
            color=ui.AMBER, strokeDash=[6, 4], strokeWidth=2.5).encode(x="x:Q")
        st.altair_chart(styled((pts + thr).properties(height=220)), width="stretch")
        st.caption("Chaque point est un dossier ; la ligne ambre est le seuil de revue fraude.")

st.markdown("##### Erreurs")
if s["errors"]:
    for e in s["errors"]:
        ui.check("warn", f"{e['claim_id']} ({e['category']}) : attendu {ROUTES[e['expected_route']]}, obtenu "
                         f"{ROUTES[e['pred_route']]} - signaux {', '.join(e['fraud_signals']) or 'aucun'}.")
else:
    ui.check("ok", "Aucune erreur sur ce jeu.")

st.markdown("##### Exploitation")
o = m["operations"]
ui.kpis([(f"{o['latency_ms_mean']:.0f} ms", "Latence moyenne", "par dossier, CPU"),
         (f"{o['latency_ms_p95']:.0f} ms", "Latence p95", None),
         (f"{o['cold_start_ms'] / 1000:.0f} s", "Démarrage à froid", "chargement des modèles"),
         (f"{o['estimated_cost_eur_per_claim']:.2f} €", "Coût par dossier", "tout est local"),
         (str(sum(o["agent_failures"].values())), "Agents en échec", None)])

r1, r2 = st.columns(2, gap="large")
with r1:
    st.markdown("##### Comportement dégradé (CLM-SYN-001)")
    labels = {"no_image": "Sans photo", "no_document": "Sans devis", "description_model_unavailable": "Sans modèle texte"}
    for k, v in m["robustness_clm_syn_001"].items():
        ui.check("info", f"{labels.get(k, k)} : {ui.DECISION[v['decision']][0]}, {ROUTES[v['route']]}")
    if m["pending_vision_cases"]["n"]:
        ui.check("info", f"Cas en attente du modèle vision : {m['pending_vision_cases']['n']}")
with r2:
    if m.get("description_encoder"):
        st.markdown("##### Encodeur de description (validation)")
        d = m["description_encoder"]
        st.dataframe(pd.DataFrame({h: d[h] for h in ("event_type", "zone", "severity", "vague")}).T
                     .rename(columns={"accuracy": "Accuracy", "macro_f1": "Macro-F1", "coverage_at_0.6": "Couverture ≥ 0,6"}),
                     width="stretch")

ext_path = config.RESULTS_DIR / "metrics_extended.json"
if ext_path.exists():
    e = load_json(ext_path)
    st.markdown("##### Contrat étendu : 24 clauses, 8 polices réalistes")
    ui.kpis([(str(e["n_cases"]), "Dossiers", "un par règle du contrat"),
             (f"{e['decision_accuracy']:.0%}", "Décisions exactes", None),
             (f"{e['amount_accuracy']:.0%}", "Montants exacts", "plafond, vétusté, franchise"),
             (f"{e['required_clauses_cited_rate']:.0%}", "Clauses attendues citées", None),
             (str(e["invalid_citations"]), "Citations invalides", "objectif : 0"),
             (f"{e['clause_search_recall_at_6']:.0%}", "Rappel recherche", "top 6 sur 24 clauses")])
    st.caption("Ces dossiers ont été écrits en même temps que les règles : ils vérifient que chaque clause est "
               "appliquée comme prévu, pas une performance en conditions réelles.")

vis_path, cnn_path = config.RESULTS_DIR / "metrics_vision.json", config.RESULTS_DIR / "metrics_vision_cnn.json"
probe_path = config.RESULTS_DIR / "metrics_vision_clip_probe.json"
if vis_path.exists() or cnn_path.exists():
    st.markdown("##### Vision : CLIP (dessins et photos) et CNN")
    v1, v2 = st.columns(2, gap="large")
    if vis_path.exists():
        v = load_json(vis_path)["test"]
        with v1:
            st.markdown("**CLIP zéro-shot** · abîmé / intact, sur 36 dessins de test jamais vus au réglage")
            ui.kpis([(f"{v['damage_accuracy']:.0%}", "Exactitude", None),
                     (f"{v['damage_precision']:.2f}", "Précision « abîmé »", "aucune fausse alerte"),
                     (f"{v['damage_recall']:.2f}", "Rappel « abîmé »", "dégâts orange / arrière ratés")])
            st.caption("Une réponse sûre (≥ 0,6) alimente R7 : photo intacte alors qu'un choc est déclaré "
                       "→ revue humaine. La vue (avant / arrière / côté) n'est retenue qu'au-delà de 0,6.")
        if probe_path.exists():
            p = load_json(probe_path)["damage"]
            with v1:
                st.markdown(f"**CLIP + couche apprise** · abîmé / intact, sur {p['n_val']} photos réelles de validation")
                ui.kpis([(f"{p['probe_val']['accuracy']:.1%}", "Exactitude", f"CLIP seul : {p['zero_shot_val']['accuracy']:.1%}"),
                         (f"{p['vehide_test_recall']['recall']:.0%}", "Rappel VehiDE", f"{p['vehide_test_recall']['n']} photos abîmées"),
                         (f"{p['n_train']}", "Photos d'entraînement", "CLIP figé")])
                st.caption("Sur une vraie photo, cette couche remplace le zéro-shot : une voiture intacte alors "
                           "qu'un choc est déclaré déclenche R7 → revue humaine.")
    if cnn_path.exists():
        c = load_json(cnn_path)
        with v2:
            st.markdown(f"**CNN EfficientNet-B0 fine-tuné sur VehiDE** · {c['n']['test']} photos réelles de test")
            ui.kpis([(f"{c['test_types']['macro_f1']:.2f}", "F1 macro, 7 types", "multi-label"),
                     (f"{c['test_severity']['accuracy']:.0%}", "Gravité exacte", f"référence {c['baseline_severity_accuracy']:.0%}"),
                     (f"{c['train_minutes']:.0f} min", "Entraînement", "RTX 4060")])
            types = pd.DataFrame([{"Type": ui.DAMAGE_FR.get(k, k), "F1": s["f1"]}
                                  for k, s in c["test_types"].items() if k != "macro_f1"])
            st.altair_chart(alt.Chart(types).mark_bar(cornerRadiusEnd=4, color=ui.INDIGO).encode(
                x=alt.X("F1:Q", scale=alt.Scale(domain=[0, 1])), y=alt.Y("Type:N", sort="-x", title=None, axis=alt.Axis(labelOverlap=False, labelLimit=160)))
                .properties(height=250), use_container_width=True)

st.markdown("##### Limites connues")
ui.limits()
ui.footer()
