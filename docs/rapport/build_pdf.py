"""Render docs/rapport/rapport.html to PDF (headless Chromium, Playwright).

    python docs/rapport/build_pdf.py

Two files:
  VeriClaim_Rapport.pdf         public copy, in Git: no e-mail address (no personal data on GitHub)
  VeriClaim_Rapport_remise.pdf  copy to submit, with the members' e-mails read from team.local.json
                                (both files are gitignored), e.g. {"othmane": "...", "yassine": "..."}
"""
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
FOOTER = ('<div style="width:100%;font-size:7.5pt;color:#5b6478;padding:0 17mm;display:flex;justify-content:space-between;'
          'font-family:Segoe UI,Arial,sans-serif"><span>VeriClaim · équipe Mohammadia Shields · HackShield 2026</span>'
          '<span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>')
FILL = """emails => document.querySelectorAll('td.email').forEach(td => {
  td.textContent = emails[td.dataset.member] || 'communiqué dans la version remise'; })"""


def render(page, emails: dict, out: Path) -> None:
    page.goto((HERE / "rapport.html").as_uri())
    page.wait_for_load_state("networkidle")
    page.evaluate(FILL, emails)
    page.pdf(path=str(out), format="A4", print_background=True, prefer_css_page_size=True,
             display_header_footer=True, header_template="<div></div>", footer_template=FOOTER)
    print(out)


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    render(page, {}, HERE / "VeriClaim_Rapport.pdf")
    team = HERE / "team.local.json"
    if team.exists():
        render(page, json.loads(team.read_text(encoding="utf-8")), HERE / "VeriClaim_Rapport_remise.pdf")
    else:
        print(f"no {team.name}: submission copy with e-mails not built")
    browser.close()
