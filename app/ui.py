"""Visual components shared by the pages (style "pro assurance").
Pure presentation: no decision logic here."""

from __future__ import annotations

import html
import re

import streamlit as st

INK = "#0B1F3A"
INDIGO = "#2B3A8C"
TEAL = "#12B3A8"
AMBER = "#F5A524"
GREEN = "#1E9E6A"
RED = "#E5484D"
VIOLET = "#7B5CC4"
BG = "#F4F6FB"
NAVY, BLUE = INK, INDIGO  # kept for the other pages
ROUTE = {
    "automatic": ("Automatique", "#1E8E5A", "#E8F6EE"),
    "human_review": ("Revue humaine", "#C26A12", "#FDF1E4"),
    "fraud_review": ("Revue fraude", "#B83227", "#FBEAE8"),
}
DECISION = {
    "covered": ("Couvert", "#1E8E5A"),
    "not_covered": ("Non couvert", "#5B6474"),
    "undetermined": ("Non déterminé", "#C26A12"),
}
RISK = {"low": ("Faible", "#1E8E5A"), "medium": ("Moyen", "#C26A12"), "high": ("Élevé", "#B83227"),
        "unknown": ("Non évalué", "#5B6474")}

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
html, body, [class*="st-"], .stMarkdown, button, input, textarea, select {{
  font-family: 'Plus Jakarta Sans', 'Segoe UI', system-ui, sans-serif !important;}}
[data-testid="stIconMaterial"], [data-testid="stExpanderIcon"], span[translate="no"], .material-symbols-rounded {{
  font-family: 'Material Symbols Rounded' !important;}}
header[data-testid="stHeader"] {{background: transparent;}}
.stApp {{background:
  radial-gradient(1100px 500px at 100% -10%, rgba(18,179,168,.10), transparent 60%),
  radial-gradient(900px 500px at -10% 10%, rgba(43,58,140,.10), transparent 60%), {BG};}}
.block-container {{padding-top: 3.4rem; max-width: 1280px;}}
h1, h2, h3, h4, h5 {{color: {INK}; letter-spacing: -0.02em; font-weight: 800 !important;}}
@keyframes vcUp {{from {{opacity: 0; transform: translateY(10px);}} to {{opacity: 1; transform: none;}}}}
@keyframes vcPop {{0% {{transform: scale(.4); opacity: 0;}} 70% {{transform: scale(1.12);}} 100% {{transform: scale(1); opacity: 1;}}}}

/* sidebar */
[data-testid="stSidebar"] {{background: linear-gradient(185deg, {INK} 0%, #14275E 60%, #0F3B57 100%);}}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] *, [data-testid="stSidebarNav"] *,
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] * {{color: #E6ECF7 !important;}}
[data-testid="stSidebarNav"] a[aria-current="page"] {{background: linear-gradient(90deg, rgba(18,179,168,.35), rgba(18,179,168,.05)) !important;
  border-left: 3px solid {TEAL};}}
[data-testid="stSidebar"] button {{background: rgba(255,255,255,.10) !important; border: 1px solid rgba(255,255,255,.28) !important;}}
[data-testid="stSidebar"] button:hover {{background: rgba(18,179,168,.35) !important; border-color: {TEAL} !important;}}
[data-testid="stSidebar"] button * {{color: white !important;}}
.vc-brand {{display: flex; align-items: center; gap: 12px; margin: 4px 0 2px;}}
.vc-brand .name {{font-size: 1.35rem; font-weight: 800; color: white !important; letter-spacing: -0.02em;}}
.vc-brand .name span {{color: {TEAL} !important;}}
.vc-brand .tag {{font-size: .76rem; color: #A9B8D3 !important;}}

/* hero */
.vc-hero {{position: relative; overflow: hidden; border-radius: 22px; padding: 30px 34px; margin-bottom: 20px;
  background: linear-gradient(120deg, {INK} 0%, {INDIGO} 52%, #0E8C87 100%); color: white;
  box-shadow: 0 18px 40px -18px rgba(11,31,58,.55); animation: vcUp .45s ease-out;}}
.vc-hero::before {{content: ""; position: absolute; width: 380px; height: 380px; right: -90px; top: -160px;
  border-radius: 50%; background: radial-gradient(circle, rgba(245,165,36,.35), transparent 65%);}}
.vc-hero::after {{content: ""; position: absolute; width: 300px; height: 300px; left: 35%; bottom: -200px;
  border-radius: 50%; background: radial-gradient(circle, rgba(18,179,168,.45), transparent 65%);}}
.vc-hero .in {{position: relative; z-index: 1; display: flex; align-items: center; justify-content: space-between; gap: 24px;}}
.vc-hero .eyebrow {{display: inline-block; font-size: .74rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase;
  background: rgba(255,255,255,.14); border: 1px solid rgba(255,255,255,.25); padding: 4px 11px; border-radius: 999px; margin-bottom: 10px;}}
.vc-hero h1 {{color: white !important; margin: 0 0 8px; font-size: 2.3rem; line-height: 1.1;}}
.vc-hero p {{color: #DCE6F5; margin: 0; font-size: 1.02rem; max-width: 720px;}}
.vc-hero svg {{flex-shrink: 0; filter: drop-shadow(0 10px 20px rgba(0,0,0,.25));}}

/* cards: bordered containers */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]),
div[data-testid="stVerticalBlock"][class*="border"] {{
  background: rgba(255,255,255,.92); border: 1px solid #E4E9F2 !important; border-radius: 18px !important;
  box-shadow: 0 1px 2px rgba(11,31,58,.04), 0 12px 28px -16px rgba(11,31,58,.18); animation: vcUp .4s ease-out;}}
.vc-sec {{display: flex; align-items: center; gap: 12px; margin: 2px 0 10px;}}
.vc-sec .n {{width: 34px; height: 34px; border-radius: 11px; display: flex; align-items: center; justify-content: center;
  color: white; font-weight: 800; background: linear-gradient(135deg, {INDIGO}, {TEAL}); box-shadow: 0 6px 14px -6px {TEAL};}}
.vc-sec b {{display: block; color: {INK}; font-size: 1.05rem;}}
.vc-sec small {{color: #7A859A; font-size: .8rem;}}

/* inputs and buttons */
div[data-baseweb="input"], div[data-baseweb="select"] > div, div[data-baseweb="textarea"], .stDateInput div[data-baseweb="input"] {{
  background: #F6F8FC !important; border-color: #E1E7F1 !important; border-radius: 12px !important;}}
[data-testid="stFileUploaderDropzone"] {{background: linear-gradient(180deg, #F7FAFF, #F1F6FD) !important;
  border: 1.5px dashed #B9C7E0 !important; border-radius: 14px !important;}}
button[kind="primary"], [data-testid="stBaseButton-primary"] {{
  background: linear-gradient(120deg, {INDIGO} 0%, {TEAL} 100%) !important; border: 0 !important; border-radius: 12px !important;
  box-shadow: 0 10px 22px -10px {TEAL}; transition: transform .15s, box-shadow .15s; font-weight: 700 !important;}}
button[kind="primary"]:hover, [data-testid="stBaseButton-primary"]:hover {{transform: translateY(-1px);
  box-shadow: 0 14px 26px -10px {TEAL};}}
[data-testid="stProgress"] div[role="progressbar"] > div > div {{background: linear-gradient(90deg, {INDIGO}, {TEAL}, {AMBER}) !important;}}

/* kpis, badges, banner */
.vc-kpis {{display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 14px; margin: 6px 0 16px;}}
.vc-kpi {{position: relative; overflow: hidden; background: white; border: 1px solid #E4E9F2; border-radius: 16px; padding: 16px 18px;
  box-shadow: 0 10px 24px -18px rgba(11,31,58,.35); animation: vcUp .4s ease-out;}}
.vc-kpi::before {{content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; background: linear-gradient({TEAL}, {INDIGO});}}
.vc-kpi .v {{font-size: 1.75rem; font-weight: 800; color: {INK}; line-height: 1.1;}}
.vc-kpi .l {{font-size: .82rem; color: #5B6474; margin-top: 4px; font-weight: 600;}}
.vc-kpi .s {{font-size: .75rem; color: #8A93A3;}}
.vc-badge {{display: inline-block; padding: 4px 12px; border-radius: 999px; font-weight: 700; font-size: .8rem;}}
.vc-banner {{border-radius: 18px; padding: 18px 22px; margin: 8px 0 14px; display: flex; gap: 16px;
  align-items: center; flex-wrap: wrap; box-shadow: 0 12px 26px -18px rgba(11,31,58,.35); animation: vcUp .35s ease-out;}}
.vc-banner .t {{font-size: 1.35rem; font-weight: 800;}}
.vc-banner .m {{color: #3A4354; font-size: .95rem;}}

/* pipeline, decision path */
.vc-flow {{display: flex; align-items: stretch; gap: 6px; flex-wrap: wrap; margin: 8px 0 4px;}}
.vc-step {{flex: 1; min-width: 118px; background: white; border: 1px solid #E4E9F2; border-radius: 14px;
  padding: 11px 10px; text-align: center; font-size: .78rem; color: #4A5468; box-shadow: 0 8px 18px -16px rgba(11,31,58,.4);}}
.vc-step b {{display: block; color: {INK}; font-size: .88rem; margin-bottom: 2px;}}
.vc-step.ai {{border-top: 3px solid {VIOLET}; background: linear-gradient(180deg, #F6F2FE, white 45%);}}
.vc-step.rule {{border-top: 3px solid {TEAL}; background: linear-gradient(180deg, #EEFAF9, white 45%);}}
.vc-arrow {{align-self: center; color: #9AA4B5; font-weight: 700;}}
.vc-q {{display: flex; gap: 8px; flex-wrap: wrap; margin: 6px 0;}}
.vc-q div {{flex: 1; min-width: 150px; border-radius: 12px; padding: 10px 12px; font-size: .8rem; border: 1px solid #E4E9F2;}}
.vc-q .ok {{background: #F1FAF6; color: #2E5E45;}}
.vc-q .hit {{background: #FDECEC; border-color: #F2B8B8; color: #8A1F1F; font-weight: 600;}}
.vc-q .skip {{background: #F6F7F9; color: #9AA4B5;}}
.vc-q .end {{background: linear-gradient(135deg, #E6F8F6, #EEF0FB); border-color: #A9DDD8; color: {INK}; font-weight: 700;}}
.vc-q b {{display: block; font-size: .9rem;}}

/* evidence, clauses, signals */
.vc-ev {{border: 1px solid #E4E9F2; border-left: 4px solid {TEAL}; border-radius: 12px; padding: 10px 14px;
  margin-bottom: 8px; background: white;}}
.vc-ev .id {{font-family: ui-monospace, Consolas, monospace; font-size: .78rem; color: #0E8C87;}}
.vc-ev .c {{font-size: .92rem; color: #1B2433; margin: 2px 0;}}
.vc-ev .meta {{font-size: .75rem; color: #8A93A3;}}
.vc-ev.clause {{border-left-color: {VIOLET};}}
.vc-ev.clause .id {{color: {VIOLET};}}
.vc-bar {{margin: 7px 0;}}
.vc-bar .lbl {{display: flex; justify-content: space-between; font-size: .82rem; color: #3A4354;}}
.vc-bar .track {{background: #EEF1F6; border-radius: 6px; height: 9px; margin-top: 3px;}}
.vc-bar .fill {{height: 9px; border-radius: 6px;}}

/* live checks */
.vc-check {{display: flex; gap: 11px; align-items: flex-start; padding: 9px 12px; border-radius: 12px;
  margin-bottom: 7px; font-size: .87rem; background: white; border: 1px solid #E8EDF5; animation: vcUp .3s ease-out;}}
.vc-check b {{flex-shrink: 0; width: 22px; height: 22px; border-radius: 50%; display: flex; align-items: center;
  justify-content: center; font-size: .75rem; color: white;}}
.vc-check.ok b {{background: {GREEN};}} .vc-check.warn b {{background: {AMBER};}}
.vc-check.err b {{background: {RED};}} .vc-check.info b {{background: #6C8EBF;}}
.vc-check.warn {{background: #FFF9EE; border-color: #F7DFB0;}} .vc-check.err {{background: #FFF3F3; border-color: #F5C6C6;}}
.vc-letter {{background: #FFFDF8; border: 1px solid #ECE4D3; border-radius: 14px; padding: 20px 24px;
  font-family: Georgia, serif !important; font-size: .93rem; white-space: pre-wrap; color: #2B2B2B;}}
.vc-muted {{color: #8A93A3; font-size: .8rem;}}

/* form stepper, checklist */
.vc-steps {{display: flex; gap: 10px; margin: 0 0 18px;}}
.vc-steps div {{flex: 1; padding: 11px 14px; font-size: .86rem; font-weight: 600; color: #7A859A; background: white;
  border: 1px solid #E4E9F2; border-radius: 14px; display: flex; align-items: center;
  box-shadow: 0 8px 18px -16px rgba(11,31,58,.4); transition: all .25s;}}
.vc-steps .n {{display: inline-flex; width: 26px; height: 26px; border-radius: 50%; align-items: center;
  justify-content: center; font-size: .78rem; font-weight: 800; margin-right: 10px; background: #EEF1F6; color: #5B6474;}}
.vc-steps .done {{color: #106B5E; background: linear-gradient(135deg, #E9F9F6, #FFFFFF); border-color: #B5E6DF;}}
.vc-steps .done .n {{background: linear-gradient(135deg, {GREEN}, {TEAL}); color: white;}}
.vc-steps .todo .n {{background: linear-gradient(135deg, {INDIGO}, #4C5FD5); color: white;}}
.vc-list {{background: white; border: 1px solid #E4E9F2; border-radius: 16px; padding: 14px 16px; margin: 10px 0 12px;
  box-shadow: 0 10px 24px -18px rgba(11,31,58,.35);}}
.vc-list .ttl {{font-size: .74rem; font-weight: 800; letter-spacing: .08em; text-transform: uppercase; color: #7A859A; margin-bottom: 4px;}}
.vc-list .row {{display: flex; justify-content: space-between; font-size: .88rem; padding: 6px 0;
  border-bottom: 1px dashed #EEF1F6;}}
.vc-list .row:last-child {{border-bottom: 0;}}
.vc-list .y {{color: {GREEN}; font-weight: 700;}} .vc-list .x {{color: #C27A0E; font-weight: 700;}}

/* client result */
.vc-result {{position: relative; overflow: hidden; border-radius: 22px; padding: 30px 34px; margin: 4px 0 18px;
  display: flex; gap: 26px; align-items: center; animation: vcUp .45s ease-out;
  box-shadow: 0 22px 44px -24px rgba(11,31,58,.45);}}
.vc-result::after {{content: ""; position: absolute; right: -80px; top: -80px; width: 260px; height: 260px; border-radius: 50%;
  background: radial-gradient(circle, rgba(255,255,255,.7), transparent 70%);}}
.vc-result .ico {{font-size: 2.2rem; width: 76px; height: 76px; border-radius: 50%; display: flex; position: relative; z-index: 1;
  align-items: center; justify-content: center; color: white; flex-shrink: 0; animation: vcPop .6s ease-out;}}
.vc-result > div:last-child {{position: relative; z-index: 1;}}
.vc-result h2 {{margin: 0 0 6px; font-size: 1.6rem;}}
.vc-result p {{margin: 0; color: #3A4354;}}
.vc-result .amt {{font-size: 2.8rem; font-weight: 800; margin-top: 6px; letter-spacing: -0.03em;
  background: linear-gradient(90deg, #0F7A55, {TEAL}); -webkit-background-clip: text; background-clip: text; color: transparent !important;}}
.vc-time {{display: flex; gap: 10px; margin: 0 0 16px;}}
.vc-time div {{flex: 1; background: white; border: 1px solid #E4E9F2; border-top: 4px solid {GREEN}; border-radius: 12px;
  padding: 10px 12px; font-size: .8rem; color: #5B6474;}}
.vc-time div.wait {{border-top-color: {AMBER};}}
.vc-time b {{display: block; font-size: .9rem; color: {INK};}}

/* clause grid */
.vc-cg {{width: 100%; border-collapse: separate; border-spacing: 0 6px; font-size: .84rem;}}
.vc-cg th {{text-align: left; font-size: .72rem; text-transform: uppercase; letter-spacing: .06em; color: #7A859A;
  padding: 0 10px;}}
.vc-cg td {{background: white; padding: 10px; border-top: 1px solid #E8EDF5; border-bottom: 1px solid #E8EDF5;
  vertical-align: top;}}
.vc-cg td:first-child {{border-left: 4px solid {TEAL}; border-radius: 10px 0 0 10px; white-space: nowrap;}}
.vc-cg td:last-child {{border-right: 1px solid #E8EDF5; border-radius: 0 10px 10px 0;}}
.vc-cg tr.ko td:first-child {{border-left-color: {RED};}}
.vc-cg .cid {{font-weight: 800; color: {INDIGO};}} .vc-cg .ttl {{color: #5B6474; font-size: .76rem;}}
.vc-cg .rule {{color: #7A859A; font-size: .76rem; margin-top: 3px;}}
.vc-cg .res {{font-weight: 800; white-space: nowrap;}} .vc-cg .ok {{color: {GREEN};}} .vc-cg .no {{color: {RED};}}
.vc-cg code {{font-size: .72rem; background: #F1F4F9; padding: 1px 5px; border-radius: 5px; color: #0E8C87;}}
</style>
"""


def setup(title: str, icon: str = ":material/shield:") -> None:
    st.set_page_config(page_title=f"VeriClaim - {title}", page_icon=icon, layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(PRO_CSS, unsafe_allow_html=True)
    with st.sidebar:
        st.markdown(f'<div class="vc-brand">{LOGO}<div><div class="name">Veri<span>Claim</span></div>'
                    '<div class="tag">Sinistres auto explicables</div></div></div>', unsafe_allow_html=True)


def esc(text) -> str:
    return html.escape(str(text))


LOGO = ('<svg width="40" height="40" viewBox="0 0 40 40"><defs><linearGradient id="lg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#12B3A8"/><stop offset="1" stop-color="#4C5FD5"/></linearGradient></defs>'
        '<path d="M20 3 34 8v10c0 9-6 16-14 19C12 34 6 27 6 18V8z" fill="url(#lg)"/>'
        '<path d="m13 20 5 5 9-10" stroke="white" stroke-width="3.2" fill="none" stroke-linecap="round" '
        'stroke-linejoin="round"/></svg>')

ART = ('<svg width="210" height="130" viewBox="0 0 210 130" aria-hidden="true">'
       '<defs><linearGradient id="car" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#FFFFFF"/>'
       '<stop offset="1" stop-color="#CFE3F7"/></linearGradient><linearGradient id="sh" x1="0" y1="0" x2="1" y2="1">'
       '<stop offset="0" stop-color="#F5A524"/><stop offset="1" stop-color="#F07A3A"/></linearGradient></defs>'
       '<ellipse cx="92" cy="112" rx="78" ry="8" fill="rgba(0,0,0,.18)"/>'
       '<path d="M22 92c0-9 6-14 14-16l18-4 18-20c4-4 9-6 15-6h34c7 0 12 3 16 8l14 18 14 3c8 2 12 8 12 15v8'
       'c0 4-3 6-6 6H28c-4 0-6-3-6-6z" fill="url(#car)"/>'
       '<path d="M78 54c3-3 6-5 10-5h20v22H62zM114 49h14c5 0 8 2 11 6l11 16h-36z" fill="#2B3A8C" opacity=".55"/>'
       '<circle cx="56" cy="104" r="13" fill="#0B1F3A"/><circle cx="56" cy="104" r="6" fill="#9FB3D1"/>'
       '<circle cx="142" cy="104" r="13" fill="#0B1F3A"/><circle cx="142" cy="104" r="6" fill="#9FB3D1"/>'
       '<path d="M176 8 200 17v17c0 15-10 26-24 31-14-5-24-16-24-31V17z" fill="url(#sh)"/>'
       '<path d="m165 35 8 8 15-17" stroke="white" stroke-width="4.5" fill="none" stroke-linecap="round" '
       'stroke-linejoin="round"/></svg>')


def hero(title: str, subtitle: str, eyebrow: str | None = None) -> None:
    eb = f'<span class="eyebrow">{esc(eyebrow)}</span>' if eyebrow else ""
    st.markdown(f'<div class="vc-hero"><div class="in"><div>{eb}<h1>{esc(title)}</h1><p>{esc(subtitle)}</p></div>'
                f'{ART}</div></div>', unsafe_allow_html=True)


def section(n: int | str, title: str, subtitle: str = "") -> None:
    sub = f"<small>{esc(subtitle)}</small>" if subtitle else ""
    st.markdown(f'<div class="vc-sec"><div class="n">{esc(n)}</div><div><b>{esc(title)}</b>{sub}</div></div>',
                unsafe_allow_html=True)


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
    if risk == "unknown":
        return badge(f"Risque non évalué (score {score:.2f})", color)
    return badge(f"Risque {label.lower()} - {score:.2f}", color)


def banner(d: dict) -> None:
    label, color, bg = ROUTE[d["route"]]
    amount = (f"{d['eligible_amount_eur']:,.0f} EUR".replace(",", " ")
              if d.get("eligible_amount_eur") is not None else "-")
    st.markdown(
        f'<div class="vc-banner" style="background:{bg};border:1px solid {color}40">'
        f'<div class="t" style="color:{color}">{esc(d["claim_id"])}</div>'
        f'{decision_badge(d["decision"])} {route_badge(d["route"])} {risk_badge(d["fraud_risk"], d["fraud_score"])}'
        f'<div class="m">Montant éligible : <b>{amount}</b> &nbsp;|&nbsp; confiance {d["confidence"]:.2f}</div>'
        "</div>", unsafe_allow_html=True)


def pipeline(trace: list[dict] | None = None) -> None:
    steps = [("Validation", "rule", "pièces, police"), ("Formulaire", "rule", "lecture directe"),
             ("Description", "ai", "MiniLM 4 têtes"), ("Devis", "rule", "regex"),
             ("Photos", "ai", "CLIP + couche photo + CNN"), ("Cohérence", "rule", "R1 à R7"),
             ("Risque", "rule", "signaux pondérés"), ("Contrat", "ai", "RAG BM25 + embeddings"),
             ("Arbitre", "rule", "Q1 à Q5, aveugle"), ("Lettre", "rule", "template / SLM")]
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
                '<div class="vc-muted">Bordure violette : modèle d\'IA (lit ou classe) - bordure bleue : règle '
                "déterministe (décide).</div>", unsafe_allow_html=True)


def decision_path(path: list[str]) -> None:
    """Q1..Q5 as a horizontal track; the decisive question is highlighted."""
    names = {"Q1": "Pièces", "Q2": "Exclusion", "Q3": "Période", "Q4": "Risque", "Q5": "Fiabilité"}
    boxes, decided = [], False
    for q in ["Q1", "Q2", "Q3", "Q4", "Q5"]:
        line = next((p for p in path if p.startswith(q)), None)
        if line is None:
            boxes.append(f'<div class="skip"><b>{q} {names[q]}</b>non examinée</div>')
            continue
        detail = line.split(":", 1)[1].strip() if ":" in line else line
        hit = detail.startswith("oui")
        decided |= hit
        boxes.append(f'<div class="{"hit" if hit else "ok"}"><b>{q} {names[q]} {"✗" if hit else "✓"}</b>'
                     f"{esc(detail[:110])}</div>")
    final = next((p for p in path if p.startswith("Decision")), None)
    if final:
        boxes.append(f'<div class="end"><b>Décision</b>{esc(final.split(":", 1)[1].strip())}</div>')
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
                f'<div class="c">{esc(text)}</div><div class="meta">contrat synthétique</div></div>',
                unsafe_allow_html=True)


def signal_bars(signals: list[dict], score: float) -> None:
    if not signals:
        st.markdown('<div class="vc-check ok">✓ Aucun signal de risque détecté.</div>', unsafe_allow_html=True)
        return
    rows = []
    for s in signals:
        w = s["weight"]
        rows.append(f'<div class="vc-bar"><div class="lbl"><span>{esc(s["explanation"])}</span>'
                    f'<b>+{w:.2f}</b></div><div class="track"><div class="fill" '
                    f'style="width:{min(100, w * 100):.0f}%;background:#D0614F"></div></div></div>')
    color = "#B83227" if score >= 0.5 else "#C26A12" if score >= 0.3 else "#1E8E5A"
    rows.append(f'<div class="vc-bar"><div class="lbl"><b>Score total (plafonné à 1)</b><b style="color:{color}">'
                f'{score:.2f}</b></div><div class="track"><div class="fill" style="width:{score * 100:.0f}%;'
                f'background:{color}"></div></div></div>')
    st.markdown("".join(rows), unsafe_allow_html=True)
    st.caption("Un signal de risque n'est pas une preuve de fraude (C-04) : il déclenche un examen humain.")


def check(kind: str, text: str) -> None:
    icon = {"ok": "✓", "warn": "⚠", "err": "✗", "info": "ℹ"}[kind]
    st.markdown(f'<div class="vc-check {kind}"><b>{icon}</b><span>{esc(text)}</span></div>', unsafe_allow_html=True)


def letter(text: str) -> None:
    st.markdown(f'<div class="vc-letter">{esc(text)}</div>', unsafe_allow_html=True)


def strip_ids(text: str) -> str:
    return re.sub(r"\s*\[ev-[a-z0-9-]+\]", "", text)


def steps(states: list[tuple[str, bool]]) -> None:
    """Horizontal form progress: (label, complete)."""
    cells = "".join(f'<div class="{"done" if ok else "todo"}"><span class="n">{"✓" if ok else i}</span>{esc(lbl)}</div>'
                    for i, (lbl, ok) in enumerate(states, 1))
    st.markdown(f'<div class="vc-steps">{cells}</div>', unsafe_allow_html=True)


def checklist(items: list[tuple[str, bool, str]]) -> None:
    """(label, ok, status text) rows."""
    rows = "".join(f'<div class="row"><span>{esc(lbl)}</span><span class="{"y" if ok else "x"}">'
                   f'{"✓" if ok else "•"} {esc(txt)}</span></div>' for lbl, ok, txt in items)
    st.markdown(f'<div class="vc-list"><div class="ttl">Votre dossier</div>{rows}</div>', unsafe_allow_html=True)


def eur(x: float) -> str:
    return f"{x:,.0f} €".replace(",", "\u202f")


def calculation(path: list[str]) -> str:
    """Readable amount calculation from the arbiter's last decision_path line."""
    line = next((p for p in reversed(path) if p.startswith("Decision : couvert, ")), "")
    if not line:
        return ""
    text = line.split("couvert, ", 1)[1].replace(" EUR", " €")
    text = re.sub(r"min\(devis (\d+), reclame (\d+)\) = (\d+)", r"montant retenu \3 €", text)
    text = re.sub(r"plafond (\d+)", r"plafond de garantie \1 €", text)
    text = re.sub(r"vetuste (\d+)% \(-(\d+)\)", r"vétusté \1 % (−\2 €)", text)
    text = re.sub(r"franchise (\d+)", r"franchise −\1 €", text)
    text = re.sub(r"^(\d+) - (\d+) = ", r"montant retenu \1 € · franchise −\2 € = ", text)
    return text.replace(" ; ", " · ")


def client_result(d: dict, deductible: float | None) -> None:
    """Client-facing outcome. Never shows fraud scores: those are for the claims handler."""
    route, decision, amount = d["route"], d["decision"], d.get("eligible_amount_eur")
    reason = strip_ids(d.get("explanation", ""))
    if route == "automatic" and decision == "covered" and amount:
        ico, col, bg, title = "✓", "#1E9E6A", "linear-gradient(120deg,#E3F8EF,#EAF6FB)", "Votre sinistre est pris en charge"
        body = "Montant de votre indemnisation, calculé selon votre contrat :"
        calc = calculation(d.get("decision_path", []))
        extra = (f'<div class="amt" style="color:{col}">{eur(amount)}</div>'
                 + (f'<p style="margin-top:4px;font-size:.88rem">Calcul : {esc(calc)}</p>' if calc else ""))
        last = ("Indemnisation", False)
    elif route == "automatic" and decision == "covered":
        ico, col, bg, title = "✓", "#2B3A8C", "linear-gradient(120deg,#EEF0FB,#F4F6FB)", "Votre sinistre est couvert"
        body = ("Le montant des réparations ne dépasse pas votre franchise"
                f"{' (' + eur(deductible) + ')' if deductible else ''} : aucune indemnité n'est versée.")
        extra, last = "", ("Dossier clôturé", True)
    elif route == "automatic":
        ico, col, bg, title = "✗", "#5B6474", "linear-gradient(120deg,#F1F3F7,#FAFBFD)", "Votre sinistre n'est pas couvert par votre contrat"
        body, extra, last = reason, "", ("Dossier clôturé", True)
    elif route == "human_review":
        ico, col, bg, title = "⏳", "#D98A0B", "linear-gradient(120deg,#FFF4DF,#FFF9F0)", "Votre dossier est transmis à un gestionnaire"
        body = "Un gestionnaire va l'examiner et pourra vous demander une pièce complémentaire."
        extra, last = (f'<p style="margin-top:8px"><b>Motif :</b> {esc(reason)}</p>' if reason else ""), \
            ("Examen par un gestionnaire", False)
    else:  # fraud_review: neutral wording for the customer
        ico, col, bg, title = "⏳", "#D98A0B", "linear-gradient(120deg,#FFF4DF,#FFF9F0)", "Votre dossier nécessite un examen complémentaire"
        body = "Certains éléments doivent être vérifiés par un gestionnaire. Il reviendra vers vous rapidement."
        extra, last = "", ("Examen par un gestionnaire", False)
    st.markdown(f'<div class="vc-result" style="background:{bg};border:1px solid {col}40">'
                f'<div class="ico" style="background:{col};box-shadow:0 12px 24px -10px {col}">{ico}</div><div><h2 style="color:{col}">{esc(title)}</h2>'
                f'<p>{esc(body)}</p>{extra}</div></div>', unsafe_allow_html=True)
    st.markdown('<div class="vc-time"><div><b>Déclaration reçue</b>dossier ' + esc(d["claim_id"]) + '</div>'
                '<div><b>Analyse automatique</b>pièces, récit et contrat vérifiés</div>'
                f'<div class="{"" if last[1] else "wait"}"><b>{esc(last[0])}</b>'
                f'{"terminé" if last[1] else "en cours"}</div></div>', unsafe_allow_html=True)


def clause_grid(checks: list[dict], clauses: dict) -> None:
    """One row per contract condition checked by the arbiter."""
    rows = []
    for c in checks:
        cl = clauses.get(c["clause"])
        rule = next((r for r in (cl.rules if cl else []) if r.get("if")), None)
        rule_txt = f'<div class="rule">si {esc(rule["if"])} → {esc(rule["then"])}</div>' if rule else ""
        ok = c["result"]
        found = {True: badge("trouvée", GREEN), False: badge("non trouvée", "#7A859A"), None: ""}[c.get("found_by_search")]
        ev = " ".join(f"<code>{esc(e)}</code>" for e in c.get("evidence", []))
        rows.append(f'<tr class="{"" if ok else "ko"}"><td><span class="cid">{esc(c["clause"])}</span><br>'
                    f'<span class="ttl">{esc(cl.title if cl else "")}</span></td>'
                    f'<td>{esc(c["condition"])}{rule_txt}</td>'
                    f'<td class="res {"ok" if ok else "no"}">{"✓ oui" if ok else "✗ non"}</td>'
                    f'<td>{esc(c.get("detail", ""))}</td><td>{ev}</td><td>{found}</td></tr>')
    st.markdown('<table class="vc-cg"><tr><th>Clause</th><th>Condition vérifiée</th><th>Résultat</th>'
                '<th>Détail</th><th>Preuves</th><th>Recherche</th></tr>' + "".join(rows) + "</table>",
                unsafe_allow_html=True)


# ============================================================== landing / pro components
ICONS = {
    "form": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
    "users": '<circle cx="9" cy="8" r="3.2"/><path d="M3.5 20c.6-3.4 2.8-5.2 5.5-5.2s4.9 1.8 5.5 5.2"/>'
             '<path d="M16 5.2a3 3 0 0 1 0 5.6M17.5 14.9c1.8.6 2.8 2.3 3 5.1"/>',
    "chart": '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    "brain": '<path d="M9 4a3 3 0 0 0-3 3 3 3 0 0 0-2 5 3 3 0 0 0 2 5 3 3 0 0 0 3 3h1V4z"/>'
             '<path d="M15 4a3 3 0 0 1 3 3 3 3 0 0 1 2 5 3 3 0 0 1-2 5 3 3 0 0 1-3 3h-1V4z"/>',
    "scale": '<path d="M12 3v18M5 7h14M7 21h10"/><path d="m5 7-3 7a3 3 0 0 0 6 0zM19 7l-3 7a3 3 0 0 0 6 0z"/>',
    "book": '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5z"/><path d="M8 7h8M8 11h6"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
    "camera": '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>',
    "shield": '<path d="M12 3 20 6v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="m8.5 12 2.5 2.5 4.5-5"/>',
    "alert": '<path d="M12 3 2 20h20z"/><path d="M12 10v4M12 17v.5"/>',
    "doc": '<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 12h7M9 16h5"/>',
    "check": '<path d="m5 12 4.5 4.5L19 7"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
}


def icon(name: str, size: int = 22, color: str = "currentColor", width: float = 1.9) -> str:
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')


PRO_CSS = f"""
<style>
[data-testid="stToolbar"], [data-testid="stDecoration"], #MainMenu {{display: none !important;}}
.vc-landing {{position: relative; overflow: hidden; border-radius: 26px; padding: 46px 48px 40px; margin-bottom: 22px;
  background: radial-gradient(700px 380px at 85% 10%, rgba(245,165,36,.30), transparent 60%),
              radial-gradient(600px 400px at 60% 120%, rgba(18,179,168,.45), transparent 60%),
              linear-gradient(125deg, {INK} 0%, #1A2A6C 55%, #0E6F7A 100%);
  color: white; box-shadow: 0 30px 60px -30px rgba(11,31,58,.7); animation: vcUp .5s ease-out;}}
.vc-landing .grid {{display: grid; grid-template-columns: 1.35fr 1fr; gap: 30px; align-items: center; position: relative; z-index: 1;}}
.vc-landing .eyebrow {{display: inline-flex; gap: 8px; align-items: center; font-size: .75rem; font-weight: 700;
  letter-spacing: .09em; text-transform: uppercase; background: rgba(255,255,255,.12); border: 1px solid rgba(255,255,255,.22);
  padding: 5px 12px; border-radius: 999px;}}
.vc-landing .eyebrow i {{width: 8px; height: 8px; border-radius: 50%; background: {TEAL}; box-shadow: 0 0 0 4px rgba(18,179,168,.25);}}
.vc-landing .ttl {{color: white; font-size: 3.1rem; font-weight: 800; line-height: 1.06; margin: 16px 0 14px; letter-spacing: -0.035em;}}
.vc-landing .ttl .grad {{background: linear-gradient(90deg, #7FF0E6, {AMBER}); -webkit-background-clip: text;
  background-clip: text; color: transparent;}}
.vc-landing p.lead {{color: #D5E0F2; font-size: 1.1rem; line-height: 1.55; margin: 0 0 24px; max-width: 620px;}}
.vc-cta {{display: flex; gap: 12px; flex-wrap: wrap;}}
.vc-cta a {{display: inline-flex; align-items: center; gap: 9px; padding: 12px 20px; border-radius: 13px; font-weight: 700;
  text-decoration: none !important; font-size: .95rem; transition: transform .15s, box-shadow .15s;}}
.vc-cta a:hover {{transform: translateY(-2px);}}
.vc-cta a.p {{background: white; color: {INK} !important; box-shadow: 0 12px 26px -12px rgba(0,0,0,.6);}}
.vc-cta a.s {{background: rgba(255,255,255,.1); color: white !important; border: 1px solid rgba(255,255,255,.3);}}
.vc-mock {{background: rgba(255,255,255,.96); border-radius: 18px; padding: 18px 18px 14px; color: {INK};
  box-shadow: 0 24px 50px -20px rgba(0,0,0,.55); transform: rotate(1.2deg);}}
.vc-mock .hd {{display: flex; justify-content: space-between; align-items: center; font-size: .78rem; color: #7A859A;
  font-weight: 700; margin-bottom: 10px;}}
.vc-mock .big {{font-size: 1.05rem; font-weight: 800; color: #1E9E6A; display: flex; gap: 8px; align-items: center;}}
.vc-mock .amt {{font-size: 2rem; font-weight: 800; letter-spacing: -0.03em; margin: 2px 0 8px;}}
.vc-mock .ln {{display: flex; justify-content: space-between; font-size: .78rem; padding: 6px 0; border-top: 1px dashed #E4E9F2;}}
.vc-mock .ln b {{color: #0E8C87;}} .vc-mock .ln code {{font-size: .7rem; background: #EEF6F6; color: #0E8C87; padding: 1px 6px; border-radius: 6px;}}

.vc-band {{display: grid; grid-template-columns: repeat(6, 1fr); background: white; border: 1px solid #E4E9F2;
  border-radius: 20px; margin: 0 0 34px; box-shadow: 0 16px 34px -24px rgba(11,31,58,.45); overflow: hidden;}}
.vc-band div {{padding: 18px 18px; border-right: 1px solid #EEF1F6;}}
.vc-band div:last-child {{border-right: 0;}}
.vc-band b {{display: block; font-size: 1.9rem; font-weight: 800; letter-spacing: -0.03em;
  background: linear-gradient(90deg, {INK}, {INDIGO}); -webkit-background-clip: text; background-clip: text; color: transparent;}}
.vc-band span {{display: block; font-size: .8rem; font-weight: 700; color: #3A4354; margin-top: 2px;}}
.vc-band small {{font-size: .72rem; color: #8A93A3;}}

.vc-h {{margin: 8px 0 16px;}}
.vc-h .k {{font-size: .74rem; font-weight: 800; letter-spacing: .1em; text-transform: uppercase; color: #0E8C87;}}
.vc-h h2 {{margin: 4px 0 4px !important; font-size: 1.75rem !important; color: {INK};}}
.vc-h p {{margin: 0; color: #5B6474; max-width: 760px;}}

.vc-stages {{display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 14px;}}
.vc-stage {{position: relative; background: white; border: 1px solid #E4E9F2; border-radius: 18px; padding: 20px 18px 16px;
  box-shadow: 0 14px 30px -24px rgba(11,31,58,.5); animation: vcUp .45s ease-out;}}
.vc-stage .ic {{width: 44px; height: 44px; border-radius: 13px; display: flex; align-items: center; justify-content: center;
  color: white; margin-bottom: 12px;}}
.vc-stage .n {{position: absolute; top: 16px; right: 18px; font-size: 1.9rem; font-weight: 800; color: #EEF1F6;}}
.vc-stage b {{display: block; color: {INK}; font-size: 1.05rem; margin-bottom: 4px;}}
.vc-stage p {{margin: 0 0 10px; color: #5B6474; font-size: .86rem; line-height: 1.45;}}
.vc-stage .tag {{display: inline-block; font-size: .7rem; font-weight: 800; padding: 3px 9px; border-radius: 999px; margin: 0 4px 4px 0;}}
.vc-stage .ai {{background: #F1ECFC; color: {VIOLET};}} .vc-stage .ru {{background: #E6F7F5; color: #0E8C87;}}
.vc-quote {{display: flex; gap: 16px; align-items: center; background: linear-gradient(120deg, #0B1F3A, #1D2E78);
  color: white; border-radius: 18px; padding: 18px 24px; margin: 6px 0 34px;}}
.vc-quote b {{font-size: 1.15rem;}} .vc-quote span {{color: #C9D6EE; font-size: .9rem;}}

.vc-feats {{display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin-bottom: 34px;}}
.vc-feat {{display: block; text-decoration: none !important; background: white; border: 1px solid #E4E9F2; border-radius: 18px;
  padding: 22px; transition: transform .18s, box-shadow .18s, border-color .18s; box-shadow: 0 14px 30px -26px rgba(11,31,58,.5);}}
.vc-feat:hover {{transform: translateY(-3px); border-color: {TEAL}; box-shadow: 0 22px 40px -24px rgba(18,179,168,.55);}}
.vc-feat .ic {{width: 46px; height: 46px; border-radius: 14px; display: flex; align-items: center; justify-content: center; margin-bottom: 14px;}}
.vc-feat b {{display: block; color: {INK}; font-size: 1.1rem;}}
.vc-feat p {{color: #5B6474; font-size: .88rem; margin: 6px 0 14px; line-height: 1.5;}}
.vc-feat ul {{margin: 0 0 14px; padding-left: 18px; color: #3A4354; font-size: .84rem;}}
.vc-feat .go {{display: inline-flex; gap: 6px; align-items: center; font-weight: 800; color: #0E8C87; font-size: .88rem;}}

.vc-demo {{display: grid; grid-template-columns: repeat(4, 1fr); gap: 0; margin-bottom: 34px; background: white;
  border: 1px solid #E4E9F2; border-radius: 18px; overflow: hidden;}}
.vc-demo div {{padding: 18px; border-right: 1px solid #EEF1F6; position: relative;}}
.vc-demo div:last-child {{border-right: 0;}}
.vc-demo .s {{display: inline-flex; width: 30px; height: 30px; border-radius: 50%; align-items: center; justify-content: center;
  font-weight: 800; color: white; background: linear-gradient(135deg, {INDIGO}, {TEAL}); margin-bottom: 10px;}}
.vc-demo b {{display: block; color: {INK};}} .vc-demo p {{margin: 4px 0 8px; color: #5B6474; font-size: .84rem;}}
.vc-demo code {{font-size: .74rem; background: #F1F4F9; padding: 2px 7px; border-radius: 6px; color: {INDIGO};}}

.vc-cases {{display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 34px;}}
.vc-case {{background: white; border: 1px solid #E4E9F2; border-radius: 16px; padding: 16px; position: relative; overflow: hidden;}}
.vc-case::before {{content: ""; position: absolute; left: 0; right: 0; top: 0; height: 4px;}}
.vc-case.automatic::before {{background: {GREEN};}} .vc-case.human_review::before {{background: {AMBER};}}
.vc-case.fraud_review::before {{background: {RED};}}
.vc-case .id {{font-weight: 800; color: {INK};}} .vc-case .sc {{font-size: .8rem; color: #5B6474; margin: 2px 0 10px;}}
.vc-case .row {{display: flex; justify-content: space-between; font-size: .8rem; padding: 4px 0; border-top: 1px dashed #EEF1F6;}}
.vc-case .ok {{color: {GREEN}; font-weight: 800;}}

.vc-limits {{display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px 14px; margin-bottom: 30px;}}
.vc-limit {{display: flex; gap: 12px; background: white; border: 1px solid #F0E3C8; border-left: 4px solid {AMBER};
  border-radius: 12px; padding: 12px 14px; font-size: .86rem; color: #3A4354;}}
.vc-limit b {{color: {INK};}}
.vc-foot {{margin: 10px 0 0; padding: 18px 0 8px; border-top: 1px solid #E4E9F2; display: flex; justify-content: space-between;
  color: #8A93A3; font-size: .8rem;}}

.vc-dossier {{display: grid; grid-template-columns: repeat(6, 1fr); background: white; border: 1px solid #E4E9F2;
  border-radius: 16px; margin: 0 0 12px; overflow: hidden;}}
.vc-dossier div {{padding: 12px 14px; border-right: 1px solid #EEF1F6;}} .vc-dossier div:last-child {{border-right: 0;}}
.vc-dossier small {{display: block; font-size: .7rem; text-transform: uppercase; letter-spacing: .07em; color: #8A93A3; font-weight: 700;}}
.vc-dossier b {{color: {INK}; font-size: .95rem;}}
.vc-agent {{background: white; border: 1px solid #E4E9F2; border-radius: 16px; padding: 14px 16px; margin-bottom: 14px;}}
.vc-agent .hd {{display: flex; align-items: center; gap: 12px; margin-bottom: 8px;}}
.vc-agent .ic {{width: 38px; height: 38px; border-radius: 11px; display: flex; align-items: center; justify-content: center; color: white;}}
.vc-agent .hd b {{color: {INK};}} .vc-agent .hd small {{display: block; color: #7A859A; font-size: .78rem;}}
.vc-agent .hd .r {{margin-left: auto;}}
.vc-agent .ev {{display: grid; grid-template-columns: 210px 1fr 70px; gap: 10px; font-size: .83rem; padding: 7px 0;
  border-top: 1px dashed #EEF1F6; align-items: start;}}
.vc-agent .ev code {{font-size: .72rem; color: #0E8C87; background: #EEF6F6; padding: 1px 6px; border-radius: 6px;}}
.vc-agent .ev .c {{text-align: right; font-weight: 800;}}
</style>
"""

AGENTS = [  # (prefix, title, subtitle, icon, colour, kind)
    ("ev-form-attachments", "Validation", "pièces présentes et lisibles", "shield", "#5B6474", "règle"),
    ("ev-form-description", "Encodeur de description", "MiniLM fine-tuné, 4 têtes, abstention < 0,6", "brain", VIOLET, "IA"),
    ("ev-form-", "Formulaire", "lecture directe des champs déclarés", "form", INDIGO, "règle"),
    ("ev-policy-", "Police du client", "conditions particulières (policies.json)", "book", "#0E8C87", "règle"),
    ("ev-pdf-", "Lecteur de devis", "extraction montant, date, zone", "doc", "#C27A0E", "règle"),
    ("ev-image-", "Vision", "photos des dégâts (CLIP, couche photo, CNN VehiDE)", "camera", "#B83227", "IA"),
]


def pro_css() -> None:
    st.markdown(PRO_CSS, unsafe_allow_html=True)


def heading(kicker: str, title: str, text: str = "") -> None:
    st.markdown(f'<div class="vc-h"><div class="k">{esc(kicker)}</div><h2>{esc(title)}</h2>'
                + (f"<p>{esc(text)}</p>" if text else "") + "</div>", unsafe_allow_html=True)


def agent_groups(evidences: list[dict]) -> None:
    """Evidence grouped by the specialist agent that produced it."""
    groups: dict[str, list[dict]] = {a[0]: [] for a in AGENTS}
    for ev in evidences:
        key = next(a[0] for a in AGENTS if ev["evidence_id"].startswith(a[0]))
        groups[key].append(ev)
    for prefix, title, sub, ic, col, kind in AGENTS:
        evs = groups[prefix]
        if not evs and prefix != "ev-image-":
            continue
        rows = "".join(
            f'<div class="ev"><code>{esc(e["evidence_id"])}</code><span>{esc(e["claim"])}</span>'
            f'<span class="c" style="color:{GREEN if e["confidence"] >= .7 else AMBER if e["confidence"] > 0 else "#9AA4B5"}">'
            f'{e["confidence"]:.2f}</span></div>' for e in evs) or \
            '<div class="ev"><span></span><span style="color:#8A93A3">aucune photo analysée</span><span></span></div>'
        st.markdown(f'<div class="vc-agent"><div class="hd"><div class="ic" style="background:{col}">{icon(ic, 20)}</div>'
                    f'<div><b>{esc(title)}</b><small>{esc(sub)}</small></div><span class="r">'
                    f'{badge(kind, VIOLET if kind == "IA" else "#0E8C87")} {badge(f"{len(evs)} preuve(s)", "#5B6474")}'
                    f'</span></div>{rows}</div>', unsafe_allow_html=True)


DAMAGE_FR = {"scratch": "rayure", "dent": "bosse", "tear": "déchirure", "missing_part": "pièce manquante",
             "broken_light": "optique cassée", "puncture": "perforation", "broken_glass": "vitre brisée"}


def vision_summary(attrs: dict) -> str:
    """One line for a photo evidence, in plain French."""
    if attrs.get("status") != "ok":
        return {"model_unavailable": "photo reçue, non analysée", "low_quality": "photo floue",
                "svg_render_unavailable": "illustration non convertie"}.get(attrs.get("status"), "photo illisible")
    if attrs.get("damaged") is False:
        return "aucun dégât visible"
    parts = ["dégât détecté"]
    if attrs.get("damage_types"):
        parts.append(", ".join(DAMAGE_FR.get(t, t) for t in attrs["damage_types"]))
    sev = {"minor": "légère", "moderate": "moyenne", "major": "importante"}.get(attrs.get("severity"))
    if sev:
        parts.append(f"gravité {sev}")
    zone = {"front": "vue avant", "rear": "vue arrière", "side": "vue de côté", "left": "côté gauche",
            "right": "côté droit"}.get(attrs.get("zone"))
    if zone:
        parts.append(zone)
    return " · ".join(parts)


LIMITS = [
    ("Vision", "sur les dessins, CLIP rate des dégâts orange ou à l'arrière (rappel 0,63) ; sur les photos réelles, "
               "la couche apprise juge abîmé / intact (94,5 %) mais la vue n'est pas apprise faute de photos "
               "étiquetées, donc R5 ne lit pas les photos réelles ; le CNN ne s'applique pas aux dessins."),
    ("Données synthétiques", "dossiers, contrats et tests sont fictifs : les chiffres mesurent le respect des règles, "
                             "pas la performance sur de vrais dossiers clients."),
    ("Encodeur évalué par ses auteurs", "les phrases d'entraînement et de validation ont le même auteur : "
                                        "la validation est optimiste ; la gravité reste la tête la plus faible (F1 0,85)."),
    ("Règles écrites à la main", "chaque clause appliquée a sa règle rédigée par l'équipe ; 10 clauses du contrat "
                                 "étendu (incendie, alcool…) ne sont pas appliquées automatiquement."),
    ("Lettre", "le contrôle automatique porte sur les citations, pas encore sur les montants écrits dans la lettre ; "
               "la rédaction par SLM local est optionnelle et n'a pas été évaluée."),
    ("Un faux positif connu", "CLM-GEN-TYPE-05 (type contradictoire) part en revue fraude au lieu de la revue humaine ; "
                              "non corrigé pour ne pas régler le système sur le jeu de test."),
]


def limits() -> None:
    st.markdown('<div class="vc-limits">' + "".join(
        f'<div class="vc-limit">{icon("alert", 20, AMBER)}<div><b>{esc(t)}</b><br>{esc(x)}</div></div>'
        for t, x in LIMITS) + "</div>", unsafe_allow_html=True)


def footer() -> None:
    st.markdown('<div class="vc-foot"><span>VeriClaim · prototype HackShield Graduate Hackathon 2026 · équipe '
                'Mohammadia Shields</span><span>Données 100 % synthétiques · aucun appel d\'API · 0 € par dossier'
                '</span></div>', unsafe_allow_html=True)
