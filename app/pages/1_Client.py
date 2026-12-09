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

import ui  # noqa: E402
from common import warm_up  # noqa: E402

from vericlaim import config  # noqa: E402
from vericlaim.graph import run_claim, save  # noqa: E402
from vericlaim.loaders import load_claims_file, load_policies  # noqa: E402
from vericlaim.nodes.description_agent import classify  # noqa: E402
from vericlaim.nodes.doc_agent import extract_estimate  # noqa: E402
from vericlaim.nodes.validate import is_readable  # noqa: E402
from vericlaim.nodes.vision_agent import analyse_image  # noqa: E402
from vericlaim.schemas import Attachment  # noqa: E402

EVENTS = {"collision": "Collision", "mechanical_failure": "Panne mecanique", "theft": "Vol", "glass": "Bris de glace",
          "vandalism": "Vandalisme", "other": "Autre (grele, tempete...)"}
ZONES = {"front": "avant", "rear": "arriere", "left": "cote gauche", "right": "cote droit", "roof": "toit",
         "unknown": "non precisee"}

ui.setup("Espace client", ":material/edit_note:")
warm_up()
ui.hero("Declarer un sinistre", "Vos informations sont verifiees pendant la saisie. Vous pouvez envoyer votre "
                                "declaration a tout moment, meme incomplete.")

if "claim_id" not in st.session_state:
    st.session_state.claim_id = f"CLM-PORTAL-{datetime.now():%Y%m%d%H%M%S}"
claim_id = st.session_state.claim_id
work_dir = config.PORTAL_DIR / claim_id
work_dir.mkdir(parents=True, exist_ok=True)

policies = load_policies()
checks: dict[str, bool] = {}
form_col, live_col = st.columns([3, 2], gap="large")

with form_col:
    with st.container(border=True):
        st.markdown("##### 1. Votre contrat et l'evenement")
        policy_id = st.selectbox("Contrat", list(policies),
                                 format_func=lambda p: f"{p} - {policies[p].product} - franchise "
                                                       f"{policies[p].deductible_eur:.0f} EUR")
        policy = policies[policy_id]
        c1, c2, c3 = st.columns(3)
        incident_date = c1.date_input("Date du sinistre", value=date(2026, 11, 17))
        event = c2.selectbox("Type de sinistre", list(EVENTS), format_func=EVENTS.get)
        amount = c3.number_input("Montant reclame (EUR)", min_value=0.0, value=1850.0, step=50.0)
    with st.container(border=True):
        st.markdown("##### 2. Ce qui s'est passe")
        description = st.text_area("Description", label_visibility="collapsed", height=110,
                                   placeholder="Ex. : en me garant, j'ai heurte un poteau avec le cote gauche.")
    with st.container(border=True):
        st.markdown("##### 3. Pieces justificatives")
        p1, p2 = st.columns(2)
        photos = p1.file_uploader("Photos des degats", type=["png", "jpg", "jpeg", "svg"],
                                  accept_multiple_files=True)
        estimate = p2.file_uploader("Devis du garagiste", type=["txt", "pdf"])

with live_col:
    st.markdown("##### Verification en direct")

    if incident_date > date.today():
        ui.check("err", "La date du sinistre est dans le futur.")
        checks["date"] = False
    elif policy.effective_from and not policy.effective_from <= incident_date <= policy.effective_to:
        ui.check("warn", f"Date hors de la periode de votre contrat ({policy.effective_from} au {policy.effective_to}).")
        checks["date"] = True
    else:
        ui.check("ok", "Date comprise dans la periode de votre contrat.")
        checks["date"] = True
    checks["montant"] = amount > 0

    if len(description.strip()) >= 8:
        checks["description"] = True
        pred = classify(description)
        if pred["status"] != "ok":
            ui.check("info", "Analyse automatique de la description indisponible.")
        else:
            ui.check("ok", f"Compris : {EVENTS.get(pred['event_type'], 'type non determine').lower()}, zone "
                           f"{ZONES[pred['zone']]}, gravite {pred['severity']}.")
            if pred["zone"] == "unknown" and event in ("collision", "glass", "vandalism"):
                ui.check("warn", "Precisez la zone touchee : avant, arriere, cote gauche ou cote droit ?")
            if pred["event_type"] not in ("unknown", event):
                ui.check("warn", f"Votre recit evoque plutot : {EVENTS[pred['event_type']].lower()}. "
                                 "Verifiez le type choisi.")
            if pred["vague"] is True:
                ui.check("info", "Votre recit semble incertain : indiquez les faits dont vous etes sur.")
    else:
        checks["description"] = False
        ui.check("info", "Decrivez l'evenement en quelques mots.")

    saved_photos = []
    for up in photos or []:
        path = work_dir / up.name
        path.write_bytes(up.getvalue())
        att = Attachment(path=str(path), name=up.name, kind="image")
        if not is_readable(att):
            ui.check("err", f"{up.name} : fichier illisible, merci de le reprendre.")
            continue
        ev = analyse_image(att)
        status = ev.attributes["status"]
        if status == "low_quality":
            ui.check("warn", f"{up.name} : photo floue, merci de la reprendre.")
        elif ev.attributes.get("damaged") is False:
            ui.check("warn", f"{up.name} : aucun degat visible sur cette photo.")
        elif status in ("model_unavailable", "svg_render_unavailable"):
            ui.check("ok", f"{up.name} : photo recue.")
        else:
            ui.check("ok", f"{up.name} : degat detecte, zone {ZONES.get(ev.attributes['zone'], '?')}.")
        saved_photos.append(up.name)
    if event in config.PHOTO_REQUIRED_FOR and not saved_photos:
        ui.check("info", "Ajoutez au moins une photo des degats.")
    checks["photo"] = bool(saved_photos) or event not in config.PHOTO_REQUIRED_FOR

    saved_estimate = None
    checks["devis"] = False
    if estimate:
        path = work_dir / estimate.name
        path.write_bytes(estimate.getvalue())
        att = Attachment(path=str(path), name=estimate.name, kind="document")
        ext = extract_estimate(att) if is_readable(att) else {"amount_eur": None}
        if ext.get("amount_eur") is None:
            ui.check("err", "Devis illisible : merci de le deposer a nouveau.")
        else:
            ui.check("ok", f"Devis lu : {ext['amount_eur']:.0f} EUR, date {ext.get('estimate_date', '?')}, zone "
                           f"{ZONES.get(ext.get('zone'), '?')}.")
            if amount and abs(amount - ext["amount_eur"]) / ext["amount_eur"] > config.AMOUNT_TOLERANCE:
                ui.check("warn", f"Le montant reclame ({amount:.0f} EUR) differe du devis "
                                 f"({ext['amount_eur']:.0f} EUR).")
            checks["devis"] = True
        saved_estimate = estimate.name
    else:
        ui.check("info", "Ajoutez le devis du garagiste.")

    done = sum(checks.values())
    st.progress(done / len(checks), text=f"Dossier complet a {done / len(checks):.0%} ({done}/{len(checks)})")
    send = st.button("Envoyer ma declaration", type="primary", icon=":material/send:", width="stretch")

if send:
    raw = {"claim_id": claim_id, "policy_id": policy_id,
           "incident": {"date": incident_date.isoformat(), "type": event, "description": description},
           "estimated_amount_eur": amount, "reported_by": "policyholder",
           "attachments": saved_photos + ([saved_estimate] if saved_estimate else [])}
    claim_file = work_dir / "claim.json"
    claim_file.write_text(json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8")
    with st.spinner("Analyse de votre dossier..."):
        res = run_claim(load_claims_file(claim_file)[0])
        save(res)
    st.divider()
    st.markdown("#### Suivi de votre dossier")
    ui.banner(res.decision.model_dump(mode="json"))
    ui.letter(ui.strip_ids(res.letter["letter"]))
    st.session_state.pop("claim_id")
