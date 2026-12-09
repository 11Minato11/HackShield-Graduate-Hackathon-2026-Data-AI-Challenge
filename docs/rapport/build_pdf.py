"""Render docs/rapport/rapport.html to docs/rapport/VeriClaim_Rapport.pdf (headless Chromium, Playwright).

    python docs/rapport/build_pdf.py
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
FOOTER = ('<div style="width:100%;font-size:7.5pt;color:#5b6478;padding:0 17mm;display:flex;justify-content:space-between;'
          'font-family:Segoe UI,Arial,sans-serif"><span>VeriClaim · équipe Mohammadia Shields · HackShield 2026</span>'
          '<span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>')

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto((HERE / "rapport.html").as_uri())
    page.wait_for_load_state("networkidle")
    page.pdf(path=str(HERE / "VeriClaim_Rapport.pdf"), format="A4", print_background=True,
             prefer_css_page_size=True, display_header_footer=True,
             header_template="<div></div>", footer_template=FOOTER)
    browser.close()
print(HERE / "VeriClaim_Rapport.pdf")
