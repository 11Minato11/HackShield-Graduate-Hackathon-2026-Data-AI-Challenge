"""Customer portal: declare a claim with live checks (PLAN 7.12, page 1).

Rule: the app WARNS, it never BLOCKS. An incomplete claim can be sent; the
pipeline then routes it to a human.
"""

from __future__ import annotations

import json
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st  # noqa: E402

from common import DECISION_LABEL, badge, warm_up  # noqa: E402

from vericlaim import config  # noqa: E402
from vericlaim.graph import run_claim, save  # noqa: E402
from vericlaim.loaders import load_claims_file, load_policies  # noqa: E402
from vericlaim.nodes.description_agent import classify  # noqa: E402
from vericlaim.nodes.doc_agent import extract_estimate  # noqa: E402
from vericlaim.nodes.validate import is_readable  # noqa: E402
from vericlaim.nodes.vision_agent import analyse_image  # noqa: E402
from vericlaim.schemas import Attachment, EventType  # noqa: E402

st.set_page_config(page_title="Espace client", page_icon=":material/edit_note:", layout="wide")
warm_up()
st.title("Declarer un sinistre automobile")

if "claim_id" not in st.session_state:
    st.session_state.claim_id = f"CLM-PORTAL-{datetime.now():%Y%m%d%H%M%S}"
claim_id = st.session_state.claim_id
work_dir = config.PORTAL_DIR / claim_id
work_dir.mkdir(parents=True, exist_ok=True)

policies = load_policies()
checks: dict[str, bool] = {}
left, right = st.columns([3, 2])

with left:
    st.caption(f"Dossier {claim_id}")
    policy_id = st.selectbox("Votre contrat", list(policies))
    policy = policies[policy_id]
    c1, c2, c3 = st.columns(3)
    incident_date = c1.date_input("Date du sinistre", value=date(2026, 11, 17))
    event = c2.selectbox("Type de sinistre", [e.value for e in EventType])
    amount = c3.number_input("Montant reclame (EUR)", min_value=0.0, value=1850.0, step=50.0)
    description = st.text_area("Decrivez ce qui s'est passe", placeholder="Ex. : choc lateral gauche en me garant.")
    photos = st.file_uploader("Photos des degats", type=["png", "jpg", "jpeg", "svg"], accept_multiple_files=True)
    estimate = st.file_uploader("Devis du garagiste", type=["txt", "pdf"])

with right:
    st.subheader("Verification en direct")

    # -- date and policy period
    if incident_date > date.today():
        st.error("La date du sinistre est dans le futur.")
        checks["date"] = False
    elif policy.effective_from and not policy.effective_from <= incident_date <= policy.effective_to:
        st.warning(f"La date est hors de la periode de votre contrat ({policy.effective_from} - "
                   f"{policy.effective_to}).")
        checks["date"] = True
    else:
        st.success("Date dans la periode du contrat.")
        checks["date"] = True
    checks["montant"] = amount > 0

    # -- description (MiniLM, 4 heads)
    if len(description.strip()) >= 8:
        pred = classify(description)
        checks["description"] = True
        if pred["status"] != "ok":
            st.info("Analyse automatique de la description indisponible.")
        else:
            st.write(f"Compris : evenement **{pred['event_type']}**, zone **{pred['zone']}**, "
                     f"gravite **{pred['severity']}**")
            if pred["zone"] == "unknown" and event in ("collision", "glass", "vandalism"):
                st.warning("Precisez la zone touchee : avant, arriere, cote gauche ou cote droit ?")
            if pred["event_type"] not in ("unknown", event):
                st.warning(f"Votre description evoque plutot '{pred['event_type']}' que '{event}'. "
                           "Verifiez le type choisi.")
            if pred["vague"] is True:
                st.info("Votre recit semble incertain : ajoutez les faits dont vous etes sur.")
    else:
        checks["description"] = False
        st.info("Ajoutez une description de l'evenement.")

    # -- photos (quality + vision when plugged)
    saved_photos = []
    for up in photos or []:
        path = work_dir / up.name
        path.write_bytes(up.getvalue())
        att = Attachment(path=str(path), name=up.name, kind="image")
        if not is_readable(att):
            st.error(f"{up.name} : fichier illisible, a reprendre.")
            continue
        ev = analyse_image(att)
        status = ev.attributes["status"]
        if status == "low_quality":
            st.warning(f"{up.name} : photo floue, a reprendre.")
        elif ev.attributes.get("damaged") is False:
            st.warning(f"{up.name} : aucun degat visible sur cette photo.")
        elif status in ("model_unavailable", "svg_render_unavailable"):
            st.info(f"{up.name} : recue (analyse automatique des images non disponible).")
        else:
            st.success(f"{up.name} : degat detecte, zone {ev.attributes['zone']}.")
        saved_photos.append(up.name)
    needs_photo = event in config.PHOTO_REQUIRED_FOR
    checks["photo"] = bool(saved_photos) or not needs_photo

    # -- estimate (regex)
    saved_estimate = None
    if estimate:
        path = work_dir / estimate.name
        path.write_bytes(estimate.getvalue())
        att = Attachment(path=str(path), name=estimate.name, kind="document")
        ext = extract_estimate(att) if is_readable(att) else {"status": "unreadable"}
        if ext.get("amount_eur") is None:
            st.error("Devis illisible : merci de le redeposer.")
            checks["devis"] = False
        else:
            st.success(f"Devis lu : {ext['amount_eur']:.0f} EUR, date {ext.get('estimate_date', '?')}, "
                       f"zone {ext.get('zone')}.")
            if amount and abs(amount - ext["amount_eur"]) / ext["amount_eur"] > config.AMOUNT_TOLERANCE:
                st.warning(f"Le montant reclame ({amount:.0f} EUR) differe du devis ({ext['amount_eur']:.0f} EUR).")
            checks["devis"] = True
        saved_estimate = estimate.name
    else:
        checks["devis"] = False

    done = sum(checks.values())
    st.progress(done / len(checks), text=f"{done} elements sur {len(checks)} valides")

st.divider()
if st.button("Envoyer ma declaration", type="primary"):
    raw = {"claim_id": claim_id, "policy_id": policy_id,
           "incident": {"date": incident_date.isoformat(), "type": event, "description": description},
           "estimated_amount_eur": amount, "reported_by": "policyholder",
           "attachments": saved_photos + ([saved_estimate] if saved_estimate else [])}
    claim_file = work_dir / "claim.json"
    claim_file.write_text(json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8")
    with st.spinner("Analyse du dossier..."):
        res = run_claim(load_claims_file(claim_file)[0])
        save(res)
    d = res.decision
    st.markdown(f"### Etat de votre dossier : {DECISION_LABEL[d.decision]} - {badge(d.route)}")
    if d.eligible_amount_eur is not None and d.decision == "covered":
        st.metric("Montant pris en charge", f"{d.eligible_amount_eur:.2f} EUR")
    st.text(res.letter["letter"])
    st.session_state.pop("claim_id")
