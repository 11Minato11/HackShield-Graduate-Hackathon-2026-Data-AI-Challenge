"""VeriClaim - home page.   Run (from the repo root): streamlit run app/Accueil.py"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st  # noqa: E402

import ui  # noqa: E402
from common import load_json, warm_up  # noqa: E402

from vericlaim import config  # noqa: E402
from vericlaim.graph import run_claim, save  # noqa: E402
from vericlaim.loaders import official_claims, sample_claim  # noqa: E402

ui.setup("Accueil")
ui.hero("VeriClaim", "Traitement des sinistres automobiles : chaque decision est expliquee, chaque preuve est "
                     "citee, chaque doute est confie a un humain.")

metrics_file = config.RESULTS_DIR / "metrics.json"
if metrics_file.exists():
    m = load_json(metrics_file)
    t, o = m["splits"]["test"], m["operations"]
    ui.kpis([
        (f"{t['decision_accuracy']:.0%}", "Decisions exactes", f"jeu de test, {t['n']} dossiers"),
        (f"{t['route_accuracy']:.0%}", "Routage exact", "auto / humain / fraude"),
        (f"{t['fraud']['f1']:.2f}", "F1 detection du risque", f"precision {t['fraud']['precision']}"),
        (str(t["decisions_without_valid_citation"]), "Decision sans preuve valide", "objectif : 0"),
        (f"{o['latency_ms_mean']:.0f} ms", "Par dossier", f"p95 {o['latency_ms_p95']:.0f} ms, CPU"),
        ("0 EUR", "Cout par dossier", "modeles locaux"),
    ])

st.markdown("#### Comment un dossier est traite")
ui.pipeline()
st.markdown("**Les modeles lisent et redigent ; ce sont des regles qui decident.** L'arbitre ne voit que le carnet "
            "de preuves, jamais les pieces brutes, et toute citation est verifiee automatiquement.")

st.markdown("#### Espaces")
c1, c2, c3 = st.columns(3)
with c1.container(border=True):
    st.markdown("**Espace client**")
    st.caption("Declarer un sinistre, avec verification en direct pendant la saisie.")
    st.page_link("pages/1_Client.py", label="Declarer un sinistre", icon=":material/edit_note:")
with c2.container(border=True):
    st.markdown("**Espace gestionnaire**")
    st.caption("File de revue, decision expliquee, preuves cliquables, actions.")
    st.page_link("pages/2_Gestionnaire.py", label="Ouvrir la file", icon=":material/fact_check:")
with c3.container(border=True):
    st.markdown("**Evaluation**")
    st.caption("Exactitude, routage, detection du risque, latence, limites.")
    st.page_link("pages/3_Evaluation.py", label="Voir les mesures", icon=":material/monitoring:")

st.markdown("#### Dossiers de reference")
st.caption("Les 4 dossiers synthetiques officiels et le dossier de demonstration.")
if st.button("Traiter les dossiers de reference", type="primary", icon=":material/play_arrow:"):
    warm_up()
    with st.spinner("Traitement en cours..."):
        st.session_state.home_results = []
        for claim in official_claims() + [sample_claim()]:
            res = run_claim(claim)
            save(res)
            st.session_state.home_results.append((res.decision.model_dump(mode="json"), res.total_ms,
                                                  res.claim.description))

for i in range(0, len(st.session_state.get("home_results", [])), 3):
    cols = st.columns(3)
    for col, (d, ms, desc) in zip(cols, st.session_state.home_results[i:i + 3]):
        with col.container(border=True):
            amount = f"{d['eligible_amount_eur']:.0f} EUR" if d["eligible_amount_eur"] is not None else "-"
            st.markdown(f"**{d['claim_id']}**  \n<span class='vc-muted'>{ui.esc(desc or '')}</span>",
                        unsafe_allow_html=True)
            st.markdown(ui.decision_badge(d["decision"]) + " " + ui.route_badge(d["route"]), unsafe_allow_html=True)
            st.markdown(f"Montant **{amount}** &middot; risque **{d['fraud_score']:.2f}** &middot; {ms:.0f} ms  \n"
                        f"<span class='vc-muted'>{', '.join(c for c in d['citations'] if c.startswith('C-'))}</span>",
                        unsafe_allow_html=True)
