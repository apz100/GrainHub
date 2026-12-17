"""PGQ (Producteurs de grains du Québec) Quebec local-market prices.

PGQ publishes a monthly "Tendances des prix des grains" page
(pgq.ca/les-tendances, HTTP 200 verified 2026-12-17) whose
"Marché local (FAB Ferme)" table gives, for corn (harvest
delivery) and soybeans (harvest/immediate delivery), the local
basis in $CA/bu and the price in $CA/t for three reference
weeks. The adapter takes the LATEST week column only.

PGQ also has a daily "Marché local" page per grain, but its
chart is an iframe on marche.pgq.ca, which was unreachable from
the build environment (connection reset, 2026-12-17) — so the
daily series is NOT built; this monthly table is the proven
public path. Rows are regional_average (Quebec FAB-ferme
average, not a bid at a place), location "Quebec (province
average)" matching GrainWiz, cash_price_mt verbatim $CA/t,
basis = published $CA/bu basis. No futures month is published
for the local rows, so it stays None.
"""
from __future__ import annotations
import re
from typing import Any
import requests
from bs4 import BeautifulSoup

URL = "https://pgq.ca/les-tendances"
COMPANY = "PGQ"
LOCATION = "Quebec (province average)"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
           "Accept-Language": "fr-CA,fr;q=0.9,en;q=0.8",
           "From": "GrainHub-Research/1.0 +https://github.com/apz100/GrainHub"}
_SECTIONS = {"maïs": ("Corn", "Harvest delivery"), "soya": ("Soybeans", "Harvest / immediate delivery")}

def _clean(t): return re.sub(r"\s+", " ", str(t or "").replace("\xa0", " ")).strip()
def _num(t):
    try: return float(_clean(t).replace(" ", "").replace(",", "."))
    except ValueError: return None

def parse_pgq_html(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    table = None
    for tb in soup.find_all("table"):
        rows = [[_clean(c.get_text(" ", strip=True)) for c in tr.find_all(["th", "td"])] for tr in tb.find_all("tr")]
        if rows and "marché local" in rows[0][0].lower():
            table = rows; break
    if not table:
        return {"company": COMPANY, "location": LOCATION, "rows": [], "status": "unsupported",
                "notes": ["no Marché local (FAB Ferme) table found"]}
    week = table[0][-1] if len(table[0]) > 1 else ""
    rows, section = [], None
    for cells in table[1:]:
        if not cells: continue
        label = cells[0].lower()
        hit = next((v for k, v in _SECTIONS.items() if label.startswith(k)), None)
        if hit: section = {"commodity": hit[0], "delivery_label": hit[1], "basis": None}; continue
        if section is None or len(cells) < 2: continue
        value = _num(cells[-1])
        if value is None: continue
        if label.startswith("base $ ca"):
            section["basis"] = value
        elif label.startswith("prix $ ca"):
            rows.append({"company": COMPANY, "location": LOCATION, "commodity": section["commodity"],
                "delivery_month": None, "delivery_start": None, "delivery_end": None,
                "delivery_label": section["delivery_label"], "cash_price": None, "cash_price_mt": value,
                "basis": section["basis"], "futures_price": None, "futures_month": None,
                "futures_change": None, "change": None, "currency": "CAD", "unit": "$/t",
                "price_kind": "regional_average",
                "note": f"PGQ Quebec FAB-ferme average, {week}" if week else "PGQ Quebec FAB-ferme average"})
    return {"company": COMPANY, "location": LOCATION, "rows": rows,
            "status": "ok" if rows else "empty",
            "notes": [f"latest week column: {week}", f"{len(rows)} average(s)"]}

def fetch_pgq() -> dict[str, Any]:
    r = requests.get(URL, headers=HEADERS, timeout=30); r.raise_for_status()
    return parse_pgq_html(r.text)
