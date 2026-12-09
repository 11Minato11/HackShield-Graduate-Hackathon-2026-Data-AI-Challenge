"""VeriClaim - home page.   Run: streamlit run app/Accueil.py"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from common import DECISION_LABEL, ROUTE_LABEL, warm_up  # noqa: E402

from vericlaim.graph import run_claim, save  # noqa: E402
from vericlaim.loaders import official_claims, sample_claim  # noqa: E402

st.set_page_config(page_title="VeriClaim", page_icon=":car:", layout="wide")
st.title("VeriClaim - traitement explicable des sinistres auto")
st.markdown("""
Chaque dossier traverse une chaine fixe :

**Validation** -> lecture en parallele (**formulaire**, **description** avec MiniLM fine-tune, **devis** par regex,
**photos** : vision a brancher) -> **carnet de preuves** (EvidenceStore) -> **coherence**, **score de risque**,
**RAG contrat** -> **arbitre** (regles, ne lit que les preuves) -> **verification des citations** -> **lettre**.

*Les modeles lisent et redigent ; ce sont des regles qui decident.*
""")

c1, c2, c3 = st.columns(3)
c1.page_link("pages/1_Client.py", label="Espace client : declarer un sinistre", icon=":material/edit_note:")
c2.page_link("pages/2_Gestionnaire.py", label="Espace gestionnaire : file de revue", icon=":material/fact_check:")
c3.page_link("pages/3_Evaluation.py", label="Evaluation : metriques", icon=":material/monitoring:")

st.divider()
st.subheader("Dossiers de reference")
if st.button("Traiter les 4 dossiers officiels et le dossier de demonstration", type="primary"):
    warm_up()
    rows = []
    with st.spinner("Traitement..."):
        for claim in official_claims() + [sample_claim()]:
            res = run_claim(claim)
            save(res)
            d = res.decision
            rows.append({"Dossier": d.claim_id, "Decision": DECISION_LABEL[d.decision],
                         "Route": ROUTE_LABEL[d.route], "Score de risque": d.fraud_score,
                         "Montant (EUR)": d.eligible_amount_eur, "Citations": ", ".join(d.citations),
                         "Temps (ms)": res.total_ms})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.success("Resultats ecrits dans results/. Ouvrez l'espace gestionnaire pour le detail.")
