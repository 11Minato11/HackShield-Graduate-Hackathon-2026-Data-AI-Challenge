"""Customer portal: declare a claim with live checks (PLAN 7.12, page 1).

Rule: the app WARNS, it never BLOCKS. An incomplete claim can be sent; the
pipeline then routes it to a human. The customer never sees fraud scores.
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

EVENTS = {"collision": "Collision", "mechanical_failure": "Panne mécanique", "theft": "Vol",
          "glass": "Bris de glace", "vandalism": "Vandalisme", "other": "Autre (grêle, tempête...)"}
ZONES = {"front": "avant", "rear": "arrière", "left": "côté gauche", "right": "côté droit", "roof": "toit",
         "unknown": "non précisée"}
SEVERITY = {"none": "aucune", "minor": "légère", "moderate": "moyenne", "major": "importante",
            "unknown": "non déterminée"}
DEMO_DIR = Path(__file__).resolve().parents[2] / "demo"
DEFAULTS = {"policy": "POL-SYN-AUTO-001", "incident_date": date(2026, 11, 17), "event": "collision",
            "amount": 1850.0, "description": "", "police_report": False}

policies = load_policies()
ss = st.session_state


def demo_scenarios() -> list[dict]:
    path = DEMO_DIR / "scenarios.json"
    return json.loads(path.read_text(encoding="utf-8"))["scenarios"] if path.exists() else []


def new_claim() -> None:
    """Fresh form: new claim id, default values, empty uploaders (new widget keys)."""
    ss.claim_id = f"CLM-PORTAL-{datetime.now():%Y%m%d%H%M%S}"
    ss.form_key = ss.get("form_key", 0) + 1
    ss.demo_files = []
    ss.pop("result", None)
    for key, value in DEFAULTS.items():
        ss[key] = value


def load_demo() -> None:
    s = next((x for x in demo_scenarios() if x["id"] == ss.get("demo_choice")), None)
    if s is None:
        return
    new_claim()
    ss.update(policy=s["policy_id"], incident_date=date.fromisoformat(s["date"]), event=s["type"],
              amount=float(s["amount"]), description=s["description"], police_report=bool(s.get("police_report")))
    ss.demo_files = [("photo", n) for n in s["photos"]] + ([("devis", s["estimate"])] if s["estimate"] else [])


def files() -> tuple[list[tuple[str, bytes]], tuple[str, bytes] | None]:
    """(photos, estimate) as (name, bytes), from the uploaders and the demo files."""
    photos = [(f.name, f.getvalue()) for f in ss.get(f"photos_{ss.form_key}") or []]
    up = ss.get(f"estimate_{ss.form_key}")
    estimate = (up.name, up.getvalue()) if up else None
    for kind, name in ss.demo_files:
        data = (DEMO_DIR / "files" / name).read_bytes()
        if kind == "photo":
            photos.append((name, data))
        elif estimate is None:
            estimate = (name, data)
    return photos, estimate


def submit() -> None:
    """Runs before the page is redrawn (button callback): the page then shows the result."""
    work_dir = config.PORTAL_DIR / ss.claim_id
    work_dir.mkdir(parents=True, exist_ok=True)
    photos, estimate = files()
    names = []
    for name, data in photos + ([estimate] if estimate else []):
        (work_dir / name).write_bytes(data)
        names.append(name)
    raw = {"claim_id": ss.claim_id, "policy_id": ss.policy,
           "incident": {"date": ss.incident_date.isoformat(), "type": ss.event, "description": ss.description},
           "estimated_amount_eur": ss.amount, "reported_by": "policyholder", "attachments": names}
    if ss.event in ("theft", "vandalism"):
        raw["incident"]["police_report"] = bool(ss.get("police_report"))
    claim_file = work_dir / "claim.json"
    claim_file.write_text(json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8")
    res = run_claim(load_claims_file(claim_file)[0])
    save(res)
    ss.result = {"decision": res.decision.model_dump(mode="json"), "letter": ui.strip_ids(res.letter["letter"]),
                 "deductible": policies[ss.policy].deductible_eur}


if "claim_id" not in ss:
    new_claim()

ui.setup("Espace client", ":material/edit_note:")
warm_up()

with st.sidebar:
    st.markdown("#### Mode démonstration")
    scenarios = demo_scenarios()
    st.selectbox("Scénario de test", [s["id"] for s in scenarios], key="demo_choice",
                 format_func=lambda i: next(f"{s['id']} - {s['title']}" for s in scenarios if s["id"] == i))
    st.button("Charger le scénario", on_click=load_demo, icon=":material/play_circle:", width="stretch")
    st.caption("Remplit le formulaire et joint les fichiers de demo/files. Voir demo/SCENARIOS.md.")

ui.hero("Déclarer un sinistre", "Vos informations sont vérifiées pendant la saisie. Vous pouvez envoyer votre "
                                "déclaration à tout moment, même incomplète.", eyebrow="Espace client · en ligne 24h/24")

# ---------------------------------------------------------------- result view
if "result" in ss:
    r = ss.result
    ui.client_result(r["decision"], r["deductible"])
    with st.expander("Voir le courrier", icon=":material/mail:"):
        ui.letter(r["letter"])
    c1, c2 = st.columns(2)
    c1.button("Nouvelle déclaration", on_click=new_claim, type="primary", icon=":material/add:", width="stretch")
    try:
        c2.page_link("pages/2_Gestionnaire.py", label="Voir le dossier côté gestionnaire", icon=":material/fact_check:")
    except Exception:  # page registry unavailable (headless test of this page alone)
        c2.caption("Le dossier est visible dans l'Espace gestionnaire.")
    st.stop()

# ------------------------------------------------------------------ form view
policy = policies[ss.policy]
stepper = st.empty()
form_col, live_col = st.columns([3, 2], gap="large")

with form_col:
    with st.container(border=True):
        ui.section(1, "Votre contrat et l'événement", "Quand et comment est-ce arrivé ?")
        st.selectbox("Contrat", list(policies), key="policy",
                     format_func=lambda p: f"{p} - {policies[p].product} - franchise "
                                           f"{policies[p].deductible_eur:.0f} €")
        c1, c2, c3 = st.columns(3)
        c1.date_input("Date du sinistre", key="incident_date", format="DD/MM/YYYY")
        c2.selectbox("Type de sinistre", list(EVENTS), format_func=EVENTS.get, key="event")
        c3.number_input("Montant réclamé (€)", min_value=0.0, step=50.0, key="amount")
        if ss.event in ("theft", "vandalism"):
            st.checkbox("J'ai déposé plainte (récépissé disponible)", key="police_report")
    with st.container(border=True):
        ui.section(2, "Ce qui s'est passé", "Racontez avec vos mots : lieu, manœuvre, partie touchée")
        st.text_area("Description", label_visibility="collapsed", height=110, key="description",
                     placeholder="Ex. : en me garant, j'ai heurté un poteau avec le côté gauche.")
    with st.container(border=True):
        ui.section(3, "Pièces justificatives", "Photos des dégâts et devis du garagiste")
        p1, p2 = st.columns(2)
        p1.file_uploader("Photos des dégâts", type=["png", "jpg", "jpeg", "svg"], accept_multiple_files=True,
                         key=f"photos_{ss.form_key}")
        p2.file_uploader("Devis du garagiste", type=["txt", "pdf"], key=f"estimate_{ss.form_key}")
        if ss.demo_files:
            names = ", ".join(n for _, n in ss.demo_files)
            d1, d2 = st.columns([3, 1], vertical_alignment="center")
            d1.info(f"Fichiers de démonstration joints : {names}", icon=":material/attach_file:")
            if d2.button("Retirer", width="stretch"):
                ss.demo_files = []
                st.rerun()

event, amount, incident_date, description = ss.event, ss.amount, ss.incident_date, ss.description
photos, estimate = files()
work_dir = config.PORTAL_DIR / ss.claim_id
work_dir.mkdir(parents=True, exist_ok=True)

with live_col:
    ui.section("✓", "Vérification en direct", "Mise à jour à chaque saisie")
    status = {}
    messages = st.container()

    with messages:
        if incident_date > date.today():
            ui.check("err", "La date du sinistre est dans le futur.")
            status["date"] = (False, "dans le futur")
        elif policy.effective_from and not policy.effective_from <= incident_date <= policy.effective_to:
            ui.check("warn", f"Date hors de la période de votre contrat "
                             f"({policy.effective_from:%d/%m/%Y} au {policy.effective_to:%d/%m/%Y}).")
            status["date"] = (True, "hors période")
        else:
            ui.check("ok", "Date comprise dans la période de votre contrat.")
            status["date"] = (True, "dans la période")

        if len(description.strip()) >= 8:
            status["récit"] = (True, "renseigné")
            pred = classify(description)
            if pred["status"] != "ok":
                ui.check("info", "Analyse automatique de la description indisponible.")
            else:
                ui.check("ok", f"Compris : {EVENTS.get(pred['event_type'], 'type non déterminé').lower()}, zone "
                               f"{ZONES[pred['zone']]}, gravité {SEVERITY.get(pred['severity'], 'non déterminée')}.")
                if pred["zone"] == "unknown" and event in ("collision", "glass", "vandalism"):
                    ui.check("warn", "Précisez la zone touchée : avant, arrière, côté gauche ou côté droit ?")
                if pred["event_type"] not in ("unknown", event):
                    ui.check("warn", f"Votre récit évoque plutôt : {EVENTS[pred['event_type']].lower()}. "
                                     "Vérifiez le type choisi.")
                if pred["vague"] is True:
                    ui.check("info", "Votre récit semble incertain : indiquez les faits dont vous êtes sûr.")
        else:
            status["récit"] = (False, "à compléter")
            ui.check("info", "Décrivez l'événement en quelques mots.")

        good_photos = 0
        for name, data in photos:
            path = work_dir / name
            path.write_bytes(data)
            att = Attachment(path=str(path), name=name, kind="image")
            if not is_readable(att):
                ui.check("err", f"{name} : fichier illisible, merci de le reprendre.")
                continue
            ev = analyse_image(att)
            state = ev.attributes["status"]
            if state == "low_quality":
                ui.check("warn", f"{name} : photo floue, merci de la reprendre.")
            elif ev.attributes.get("damaged") is False:
                ui.check("warn", f"{name} : aucun dégât visible sur cette photo.")
            elif state in ("model_unavailable", "svg_render_unavailable"):
                ui.check("ok", f"{name} : photo reçue.")
            else:
                ui.check("ok", f"{name} : dégât détecté, zone {ZONES.get(ev.attributes['zone'], '?')}.")
            good_photos += 1
        photo_needed = event in config.PHOTO_REQUIRED_FOR
        if photo_needed and not good_photos:
            ui.check("info", "Ajoutez au moins une photo des dégâts.")
        status["photo"] = ((True, f"{good_photos} reçue(s)") if good_photos else
                           (not photo_needed, "manquante" if photo_needed else "facultative"))

        status["devis"] = (False, "manquant")
        if estimate:
            path = work_dir / estimate[0]
            path.write_bytes(estimate[1])
            att = Attachment(path=str(path), name=estimate[0], kind="document")
            ext = extract_estimate(att) if is_readable(att) else {"amount_eur": None}
            if ext.get("amount_eur") is None:
                ui.check("err", "Devis illisible : merci de le déposer à nouveau.")
                status["devis"] = (False, "illisible")
            else:
                ui.check("ok", f"Devis lu : {ext['amount_eur']:.0f} €, daté du {ext.get('estimate_date', '?')}, "
                               f"zone {ZONES.get(ext.get('zone'), '?')}.")
                status["devis"] = (True, f"{ext['amount_eur']:.0f} €")
                if amount and abs(amount - ext["amount_eur"]) / ext["amount_eur"] > config.AMOUNT_TOLERANCE:
                    ui.check("warn", f"Le montant réclamé ({amount:.0f} €) diffère du devis "
                                     f"({ext['amount_eur']:.0f} €).")
        else:
            ui.check("info", "Ajoutez le devis du garagiste.")

    ui.checklist([("Date du sinistre", *status["date"]), ("Récit", *status["récit"]),
                  ("Photo", *status["photo"]), ("Devis", *status["devis"])])
    done = sum(ok for ok, _ in status.values())
    st.progress(done / len(status), text=f"Dossier complet à {done / len(status):.0%}")
    st.button("Envoyer ma déclaration", type="primary", icon=":material/send:", width="stretch", on_click=submit)
    st.caption("L'envoi n'est jamais bloqué : un dossier incomplet est confié à un gestionnaire.")

with stepper:
    ui.steps([("Contrat et événement", status["date"][0]), ("Récit", status["récit"][0]),
              ("Pièces", status["photo"][0] and status["devis"][0]), ("Envoi", False)])
