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
I = ui.icon

# ------------------------------------------------------------------ hero
ui_mock = (
    '<div class="vc-mock"><div class="hd"><span>DOSSIER CLM-SYN-001</span>' + ui.badge("Automatique", ui.GREEN) + "</div>"
    f'<div class="big">{I("check", 20, ui.GREEN, 2.6)} Collision couverte</div>'
    '<div class="amt">1 550 €</div>'
    '<div class="ln"><span>Date dans la période du contrat</span><b>✓ <code>C-01</code></b></div>'
    '<div class="ln"><span>Devis 1 850 € = montant réclamé</span><b>✓ <code>ev-pdf-estimate-amount</code></b></div>'
    '<div class="ln"><span>Franchise de 300 € déduite</span><b>✓ <code>C-05</code></b></div>'
    '<div class="ln"><span>Score de risque</span><b>0,00</b></div></div>')
st.markdown(
    '<div class="vc-landing"><div class="grid"><div>'
    '<span class="eyebrow"><i></i>HackShield 2026 · Data &amp; AI</span>'
    "<div class=\"ttl\">Des décisions de sinistre<br><span class=\"grad\">vérifiables, preuve par preuve.</span></div>"
    '<p class="lead">VeriClaim lit le dossier (formulaire, récit, devis, photos), confronte les pièces, applique '
    "le contrat clause par clause et décide : couvert, non couvert ou revue humaine. Chaque conclusion cite "
    "sa preuve ; chaque doute est confié à un humain.</p>"
    f'<div class="vc-cta"><a class="p" href="Client" target="_self">{I("form", 18)} Déclarer un sinistre</a>'
    f'<a class="s" href="Gestionnaire" target="_self">{I("users", 18)} File de revue</a>'
    f'<a class="s" href="Evaluation" target="_self">{I("chart", 18)} Mesures</a></div>'
    f"</div><div>{ui_mock}</div></div></div>", unsafe_allow_html=True)

# ------------------------------------------------------------------ key figures
metrics_file = config.RESULTS_DIR / "metrics.json"
ext_file = config.RESULTS_DIR / "metrics_extended.json"
if metrics_file.exists():
    m = load_json(metrics_file)
    t, o = m["splits"]["test"], m["operations"]
    ext = load_json(ext_file) if ext_file.exists() else None
    cells = [
        (f"{t['decision_accuracy']:.0%}", "Décisions exactes", f"jeu de test ({t['n']} dossiers)"),
        (str(t["decisions_without_valid_citation"]), "Citation inventée", "toutes vérifiées"),
        (f"{t['fraud']['f1']:.2f}".replace(".", ","), "F1 détection du risque", f"rappel {t['fraud']['recall']:.0%}"),
        (f"{o['latency_ms_mean']:.0f} ms", "Par dossier", f"p95 {o['latency_ms_p95']:.0f} ms, CPU"),
        ("0 €", "Coût par dossier", "modèles locaux"),
        ((f"{ext['amount_accuracy']:.0%}" if ext else "-"), "Montants exacts", "contrat étendu, 24 clauses"),
    ]
    st.markdown('<div class="vc-band">' + "".join(f"<div><b>{ui.esc(v)}</b><span>{ui.esc(l)}</span>"
                                                  f"<small>{ui.esc(s)}</small></div>" for v, l, s in cells)
                + "</div>", unsafe_allow_html=True)

# ------------------------------------------------------------------ how it works
ui.heading("Comment ça marche", "Quatre étapes, une seule règle d'or",
           "Les modèles d'IA lisent et rédigent ; des règles déterministes décident. L'arbitre ne voit jamais les "
           "pièces brutes, seulement le carnet de preuves.")
STAGES = [
    ("brain", ui.VIOLET, "Lire", "Quatre agents en parallèle extraient des preuves : formulaire, récit (encodeur "
     "fine-tuné), devis, photos. Chaque preuve a un identifiant et une confiance.",
     [("IA", "ai"), ("règles", "ru")]),
    ("scale", ui.INDIGO, "Confronter", "Sept règles comparent les pièces entre elles (montant, dates, type, zone, "
     "gravité). Chaque contradiction devient un signal pondéré et explicable.", [("règles", "ru")]),
    ("book", "#0E8C87", "Appliquer le contrat", "La recherche retrouve les clauses du dossier ; l'arbitre applique "
     "leurs règles : garantie, période, plainte, délai, plafond, vétusté, franchise.", [("recherche", "ai"),
                                                                                       ("règles", "ru")]),
    ("mail", "#C27A0E", "Expliquer", "Décision, montant, clauses et preuves citées, vérifiées automatiquement. "
     "Lettre au client ; les cas douteux partent chez un gestionnaire.", [("règles", "ru"), ("SLM optionnel", "ai")]),
]
st.markdown('<div class="vc-stages">' + "".join(
    f'<div class="vc-stage"><span class="n">0{i}</span><div class="ic" style="background:{c}">{I(ic, 22)}</div>'
    f"<b>{ui.esc(t)}</b><p>{ui.esc(x)}</p>" + "".join(f'<span class="tag {k}">{ui.esc(n)}</span>' for n, k in tags)
    + "</div>" for i, (ic, c, t, x, tags) in enumerate(STAGES, 1)) + "</div>", unsafe_allow_html=True)
with st.expander("Voir le détail des 10 étapes du pipeline", icon=":material/account_tree:"):
    ui.pipeline()
st.markdown(f'<div class="vc-quote">{I("shield", 34, "#7FF0E6", 1.7)}<div><b>Aucune décision sans preuve.</b><br>'
            "<span>Toute citation est contrôlée : une preuve ou une clause inexistante bloque la décision et le dossier "
            "part chez un humain. Un signal de risque n'est jamais présenté comme une fraude.</span></div></div>",
            unsafe_allow_html=True)

# ------------------------------------------------------------------ spaces
ui.heading("Trois espaces", "Le même moteur, trois points de vue")
FEATS = [
    ("Client", "form", ui.INDIGO, "Espace client", "Déclarer un sinistre en ligne, avec vérification en direct.",
     ["récit compris pendant la saisie", "pièces contrôlées à l'envoi", "résultat clair, sans jargon"]),
    ("Gestionnaire", "users", "#0E8C87", "Espace gestionnaire", "File de revue triée par risque, décision expliquée.",
     ["contrat appliqué clause par clause", "preuves par agent, source surlignée", "validation ou correction"]),
    ("Evaluation", "chart", "#C27A0E", "Évaluation", "Mesures sur des dossiers à réponse connue.",
     ["décision, routage, F1 fraude", "matrice de confusion, seuil", "latence, coût, limites"]),
]
st.markdown('<div class="vc-feats">' + "".join(
    f'<a class="vc-feat" href="{href}" target="_self"><div class="ic" style="background:{c}1A;color:{c}">{I(ic, 24)}</div>'
    f"<b>{ui.esc(t)}</b><p>{ui.esc(x)}</p><ul>" + "".join(f"<li>{ui.esc(b)}</li>" for b in bullets)
    + f'</ul><span class="go">Ouvrir {I("arrow", 16)}</span></a>' for href, ic, c, t, x, bullets in FEATS)
    + "</div>", unsafe_allow_html=True)

# ------------------------------------------------------------------ demo path
ui.heading("Parcours de démonstration", "Quatre dossiers pour tout voir en 5 minutes",
           "Dans l'espace client, barre latérale « Mode démonstration » : choisir le scénario, Charger, Envoyer.")
DEMO = [("Dossier normal", "Collision complète : couvert, franchise déduite.", "S01"),
        ("Dossier suspect", "Devis daté avant l'accident : revue fraude, sans accusation.", "S03"),
        ("Cas dégradé", "Photo illisible : le système explique et confie à un humain.", "S05"),
        ("Contrat réaliste", "Vétusté, plafond et franchise par garantie, clause par clause.", "S11")]
st.markdown('<div class="vc-demo">' + "".join(
    f'<div><span class="s">{i}</span><b>{ui.esc(t)}</b><p>{ui.esc(x)}</p><code>scénario {s}</code></div>'
    for i, (t, x, s) in enumerate(DEMO, 1)) + "</div>", unsafe_allow_html=True)

# ------------------------------------------------------------------ official cases
ui.heading("Dossiers officiels", "Les 4 cas du kit : attendu et obtenu")
EXPECTED = {"CLM-SYN-001": ("covered", "automatic", "Collision complète"),
            "CLM-SYN-002": ("undetermined", "human_review", "Devis manquant"),
            "CLM-SYN-003": ("undetermined", "fraud_review", "Montant et dates contradictoires"),
            "CLM-SYN-004": ("not_covered", "automatic", "Panne mécanique exclue")}
if st.button("Retraiter les dossiers officiels", icon=":material/play_arrow:"):
    warm_up()
    with st.spinner("Traitement en cours..."):
        for claim in official_claims() + [sample_claim()]:
            save(run_claim(claim))
cards = []
for cid, (dec, route, scen) in EXPECTED.items():
    f = config.RESULTS_DIR / cid / "decision.json"
    if not f.exists():
        continue
    d = load_json(f)
    ok = d["decision"] == dec and d["route"] == route
    amount = f"{d['eligible_amount_eur']:.0f} €" if d.get("eligible_amount_eur") is not None else "-"
    cards.append(
        f'<div class="vc-case {d["route"]}"><div class="id">{cid}</div><div class="sc">{ui.esc(scen)}</div>'
        f'{ui.decision_badge(d["decision"])} {ui.route_badge(d["route"])}'
        f'<div class="row" style="margin-top:10px"><span>Montant</span><b>{amount}</b></div>'
        f'<div class="row"><span>Score de risque</span><b>{d["fraud_score"]:.2f}</b></div>'
        f'<div class="row"><span>Clauses</span><b>{", ".join(c for c in d["citations"] if not c.startswith("ev-"))}</b></div>'
        f'<div class="row"><span>Conforme à l\'attendu</span><span class="ok">{"✓ oui" if ok else "✗ non"}</span></div></div>')
if cards:
    st.markdown('<div class="vc-cases">' + "".join(cards) + "</div>", unsafe_allow_html=True)
else:
    st.info("Cliquez sur « Retraiter les dossiers officiels ».")

# ------------------------------------------------------------------ limits
ui.heading("Limites connues", "Ce que le prototype ne fait pas encore",
           "Affichées volontairement : une solution traçable doit dire où elle peut se tromper.")
ui.limits()
ui.footer()
