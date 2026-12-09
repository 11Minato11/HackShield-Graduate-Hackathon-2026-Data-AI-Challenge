"""Visual components shared by the pages (style "pro assurance").
Pure presentation: no decision logic here."""

from __future__ import annotations

import html
import re

import streamlit as st

NAVY = "#14325C"
BLUE = "#1D4E89"
ROUTE = {
    "automatic": ("Automatique", "#1E8E5A", "#E8F6EE"),
    "human_review": ("Revue humaine", "#C26A12", "#FDF1E4"),
    "fraud_review": ("Revue fraude", "#B83227", "#FBEAE8"),
}
DECISION = {
    "covered": ("Couvert", "#1E8E5A"),
    "not_covered": ("Non couvert", "#5B6474"),
    "undetermined": ("Non determine", "#C26A12"),
}
RISK = {"low": ("Faible", "#1E8E5A"), "medium": ("Moyen", "#C26A12"), "high": ("Eleve", "#B83227"),
        "unknown": ("Inconnu", "#5B6474")}

CSS = f"""
<style>
.block-container {{padding-top: 1.6rem; max-width: 1250px;}}
h1, h2, h3 {{color: {NAVY}; letter-spacing: -0.01em;}}
[data-testid="stSidebar"] {{background: {NAVY};}}
[data-testid="stSidebar"] * {{color: #E9EEF6 !important;}}
.vc-hero {{background: linear-gradient(120deg, {NAVY} 0%, {BLUE} 100%); color: white; border-radius: 14px;
          padding: 26px 30px; margin-bottom: 18px;}}
.vc-hero h1 {{color: white; margin: 0 0 6px 0; font-size: 2rem;}}
.vc-hero p {{color: #D8E3F2; margin: 0; font-size: 1.02rem;}}
.vc-kpis {{display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin: 6px 0 14px;}}
.vc-kpi {{background: white; border: 1px solid #E3E8F0; border-radius: 12px; padding: 14px 16px;
         box-shadow: 0 1px 2px rgba(20,50,92,.05);}}
.vc-kpi .v {{font-size: 1.65rem; font-weight: 700; color: {NAVY}; line-height: 1.1;}}
.vc-kpi .l {{font-size: .82rem; color: #5B6474; margin-top: 4px;}}
.vc-kpi .s {{font-size: .75rem; color: #8A93A3;}}
.vc-badge {{display: inline-block; padding: 3px 11px; border-radius: 999px; font-weight: 600; font-size: .82rem;}}
.vc-banner {{border-radius: 12px; padding: 18px 22px; margin: 8px 0 14px; display: flex; gap: 18px;
            align-items: center; flex-wrap: wrap;}}
.vc-banner .t {{font-size: 1.35rem; font-weight: 700;}}
.vc-banner .m {{color: #3A4354; font-size: .95rem;}}
.vc-flow {{display: flex; align-items: stretch; gap: 6px; flex-wrap: wrap; margin: 8px 0 4px;}}
.vc-step {{flex: 1; min-width: 118px; background: white; border: 1px solid #E3E8F0; border-radius: 10px;
          padding: 10px 10px; text-align: center; font-size: .8rem; color: #3A4354;}}
.vc-step b {{display: block; color: {NAVY}; font-size: .86rem; margin-bottom: 2px;}}
.vc-step.ai {{border-top: 3px solid #7B5CC4;}}
.vc-step.rule {{border-top: 3px solid {BLUE};}}
.vc-arrow {{align-self: center; color: #9AA4B5; font-weight: 700;}}
.vc-q {{display: flex; gap: 8px; flex-wrap: wrap; margin: 6px 0;}}
.vc-q div {{flex: 1; min-width: 150px; border-radius: 10px; padding: 9px 11px; font-size: .8rem; border: 1px solid #E3E8F0;}}
.vc-q .ok {{background: #F3F8F5; color: #2E5E45;}}
.vc-q .hit {{background: #FBEAE8; border-color: #E9B6B0; color: #7A221A; font-weight: 600;}}
.vc-q .skip {{background: #F6F7F9; color: #9AA4B5;}}
.vc-q .end {{background: #E8F6EE; border-color: #A9D9BF; color: #1E6B45; font-weight: 600;}}
.vc-q b {{display: block; font-size: .9rem;}}
.vc-ev {{border: 1px solid #E3E8F0; border-left: 4px solid {BLUE}; border-radius: 10px; padding: 10px 14px;
        margin-bottom: 8px; background: white;}}
.vc-ev .id {{font-family: ui-monospace, Consolas, monospace; font-size: .78rem; color: {BLUE};}}
.vc-ev .c {{font-size: .92rem; color: #1B2433; margin: 2px 0;}}
.vc-ev .meta {{font-size: .75rem; color: #8A93A3;}}
.vc-ev.clause {{border-left-color: #7B5CC4;}}
.vc-ev.clause .id {{color: #7B5CC4;}}
.vc-bar {{margin: 7px 0;}}
.vc-bar .lbl {{display: flex; justify-content: space-between; font-size: .82rem; color: #3A4354;}}
.vc-bar .track {{background: #EEF1F6; border-radius: 6px; height: 9px; margin-top: 3px;}}
.vc-bar .fill {{height: 9px; border-radius: 6px;}}
.vc-check {{display: flex; gap: 10px; align-items: flex-start; padding: 8px 10px; border-radius: 9px;
           margin-bottom: 6px; font-size: .88rem;}}
.vc-check.ok {{background: #F0F8F3;}} .vc-check.warn {{background: #FDF4E7;}}
.vc-check.err {{background: #FBEAE8;}} .vc-check.info {{background: #EEF3FA;}}
.vc-letter {{background: #FFFDF8; border: 1px solid #ECE4D3; border-radius: 10px; padding: 18px 22px;
            font-family: Georgia, serif; font-size: .93rem; white-space: pre-wrap; color: #2B2B2B;}}
.vc-muted {{color: #8A93A3; font-size: .8rem;}}
</style>
"""


def setup(title: str, icon: str = ":material/shield:") -> None:
    st.set_page_config(page_title=f"VeriClaim - {title}", page_icon=icon, layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    with st.sidebar:
        st.markdown("### VeriClaim")
        st.caption("Sinistres auto : decisions explicables et tracables")


def esc(text) -> str:
    return html.escape(str(text))


def hero(title: str, subtitle: str) -> None:
    st.markdown(f'<div class="vc-hero"><h1>{esc(title)}</h1><p>{esc(subtitle)}</p></div>', unsafe_allow_html=True)


def kpis(items: list[tuple[str, str, str | None]]) -> None:
    """items: (value, label, sublabel)"""
    cards = "".join(f'<div class="vc-kpi"><div class="v">{esc(v)}</div><div class="l">{esc(l)}</div>'
                    + (f'<div class="s">{esc(s)}</div>' if s else "") + "</div>" for v, l, s in items)
    st.markdown(f'<div class="vc-kpis">{cards}</div>', unsafe_allow_html=True)


def badge(text: str, color: str, bg: str | None = None) -> str:
    return (f'<span class="vc-badge" style="color:{color};background:{bg or color + "18"};'
            f'border:1px solid {color}40">{esc(text)}</span>')


def route_badge(route: str) -> str:
    label, color, bg = ROUTE[route]
    return badge(label, color, bg)


def decision_badge(decision: str) -> str:
    label, color = DECISION[decision]
    return badge(label, color)


def risk_badge(risk: str, score: float) -> str:
    label, color = RISK[risk]
    return badge(f"Risque {label.lower()} - {score:.2f}", color)


def banner(d: dict) -> None:
    label, color, bg = ROUTE[d["route"]]
    amount = (f"{d['eligible_amount_eur']:,.0f} EUR".replace(",", " ")
              if d.get("eligible_amount_eur") is not None else "-")
    st.markdown(
        f'<div class="vc-banner" style="background:{bg};border:1px solid {color}40">'
        f'<div class="t" style="color:{color}">{esc(d["claim_id"])}</div>'
        f'{decision_badge(d["decision"])} {route_badge(d["route"])} {risk_badge(d["fraud_risk"], d["fraud_score"])}'
        f'<div class="m">Montant eligible : <b>{amount}</b> &nbsp;|&nbsp; confiance {d["confidence"]:.2f}</div>'
        "</div>", unsafe_allow_html=True)


def pipeline(trace: list[dict] | None = None) -> None:
    steps = [("Validation", "rule", "pieces, police"), ("Formulaire", "rule", "lecture directe"),
             ("Description", "ai", "MiniLM 4 tetes"), ("Devis", "rule", "regex"),
             ("Photos", "ai", "vision (a brancher)"), ("Coherence", "rule", "R1 a R7"),
             ("Risque", "rule", "signaux ponderes"), ("Contrat", "ai", "RAG BM25 + embeddings"),
             ("Arbitre", "rule", "Q1 a Q5, aveugle"), ("Lettre", "rule", "template / SLM")]
    ms = {}
    for t in trace or []:
        ms[t["node"]] = t["ms"]
    keys = ["validate", "form_agent", "description_agent", "doc_agent", "vision_agent", "consistency",
            "fraud", "contract_rag", "arbiter", "letter"]
    parts = []
    for (name, kind, sub), key in zip(steps, keys):
        timing = f'<div class="vc-muted">{ms[key]:.0f} ms</div>' if key in ms else ""
        parts.append(f'<div class="vc-step {kind}"><b>{name}</b>{sub}{timing}</div>')
    st.markdown('<div class="vc-flow">' + '<span class="vc-arrow">›</span>'.join(parts) + "</div>"
                '<div class="vc-muted">Bordure violette : modele d\'IA (lit ou classe) - bordure bleue : regle '
                "deterministe (decide).</div>", unsafe_allow_html=True)


def decision_path(path: list[str]) -> None:
    """Q1..Q5 as a horizontal track; the decisive question is highlighted."""
    names = {"Q1": "Pieces", "Q2": "Exclusion", "Q3": "Periode", "Q4": "Risque", "Q5": "Fiabilite"}
    boxes, decided = [], False
    for q in ["Q1", "Q2", "Q3", "Q4", "Q5"]:
        line = next((p for p in path if p.startswith(q)), None)
        if line is None:
            boxes.append(f'<div class="skip"><b>{q} {names[q]}</b>non examinee</div>')
            continue
        detail = line.split(":", 1)[1].strip() if ":" in line else line
        hit = detail.startswith("oui")
        decided |= hit
        boxes.append(f'<div class="{"hit" if hit else "ok"}"><b>{q} {names[q]} {"✗" if hit else "✓"}</b>'
                     f"{esc(detail[:110])}</div>")
    final = next((p for p in path if p.startswith("Decision")), None)
    if final:
        boxes.append(f'<div class="end"><b>Decision</b>{esc(final.split(":", 1)[1].strip())}</div>')
    st.markdown('<div class="vc-q">' + "".join(boxes) + "</div>", unsafe_allow_html=True)


def evidence_card(ev: dict) -> None:
    conf = ev["confidence"]
    color = "#1E8E5A" if conf >= 0.7 else "#C26A12" if conf > 0 else "#9AA4B5"
    st.markdown(
        f'<div class="vc-ev"><span class="id">{esc(ev["evidence_id"])}</span>'
        f'<div class="c">{esc(ev["claim"])}</div>'
        f'<div class="meta">{esc(ev["source_type"])} &middot; {esc(ev.get("source_ref", ""))} &middot; '
        f'confiance <b style="color:{color}">{conf:.2f}</b></div></div>', unsafe_allow_html=True)


def clause_card(cid: str, title: str, text: str) -> None:
    st.markdown(f'<div class="vc-ev clause"><span class="id">{esc(cid)} - {esc(title)}</span>'
                f'<div class="c">{esc(text)}</div><div class="meta">contrat synthetique</div></div>',
                unsafe_allow_html=True)


def signal_bars(signals: list[dict], score: float) -> None:
    if not signals:
        st.markdown('<div class="vc-check ok">✓ Aucun signal de risque detecte.</div>', unsafe_allow_html=True)
        return
    rows = []
    for s in signals:
        w = s["weight"]
        rows.append(f'<div class="vc-bar"><div class="lbl"><span>{esc(s["explanation"])}</span>'
                    f'<b>+{w:.2f}</b></div><div class="track"><div class="fill" '
                    f'style="width:{min(100, w * 100):.0f}%;background:#D0614F"></div></div></div>')
    color = "#B83227" if score >= 0.5 else "#C26A12" if score >= 0.3 else "#1E8E5A"
    rows.append(f'<div class="vc-bar"><div class="lbl"><b>Score total (plafonne a 1)</b><b style="color:{color}">'
                f'{score:.2f}</b></div><div class="track"><div class="fill" style="width:{score * 100:.0f}%;'
                f'background:{color}"></div></div></div>')
    st.markdown("".join(rows), unsafe_allow_html=True)
    st.caption("Un signal de risque n'est pas une preuve de fraude (C-04) : il declenche un examen humain.")


def check(kind: str, text: str) -> None:
    icon = {"ok": "✓", "warn": "⚠", "err": "✗", "info": "ℹ"}[kind]
    st.markdown(f'<div class="vc-check {kind}"><b>{icon}</b><span>{esc(text)}</span></div>', unsafe_allow_html=True)


def letter(text: str) -> None:
    st.markdown(f'<div class="vc-letter">{esc(text)}</div>', unsafe_allow_html=True)


def strip_ids(text: str) -> str:
    return re.sub(r"\s*\[ev-[a-z0-9-]+\]", "", text)
