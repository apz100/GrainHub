"""Bunge Moose Jaw Terminal opening/closing net cash prices.

Bunge Canada's own per-location bids sit behind the myBunge
account portal (former Viterra; no public board found
2026-12-17, and the legacy bungeag.com location URLs are dead).
The proven public path is SaskAgToday's daily republication of
Bunge's Moose Jaw Terminal board: "Opening/Closing grain
prices" articles on saskagtoday.com/grain-prices (HTTP 200,
latest = closing Dec 16, 2026, verified 2026-12-17) listing
10 crops' net cash prices. Values are $CAD/t (magnitudes and
corroborating republications; the article itself prints bare
numbers). The adapter discovers the newest article from the
grain-prices index — closing preferred over opening same day
by index order — and never guesses a URL.

Rows are a real terminal's posted net cash price but carry no
basis/futures month, so price_kind is "posted_cash" (gate
relaxed like regional_average/trade; never an average).
Location "Moose Jaw", company "Bunge".
"""
from __future__ import annotations
import re
from typing import Any
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

INDEX_URL = "https://www.saskagtoday.com/grain-prices"
COMPANY = "Bunge"
LOCATION = "Moose Jaw"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
           "Accept-Language": "en-CA,en;q=0.9",
           "From": "GrainHub-Research/1.0 +https://github.com/apz100/GrainHub"}
CROPS = {"amber durum": "Durum", "feed barley": "Feed Barley", "canola": "Canola",
         "kabuli chickpeas": "Kabuli Chickpeas", "flax": "Flax", "red lentils": "Red Lentils",
         "oats": "Oats", "large yellow peas": "Yellow Peas", "feed wheat": "Feed Wheat",
         "1 red spring wheat": "Wheat — CWRS"}
_LINE = re.compile(r"^(.+?):\s*([\d,]+\.\d{2})\s*(?:\((up|down)\s+([\d.]+)(?:\s+cents)?\))?$", re.I)

def latest_article_url(index_html: str) -> str | None:
    soup = BeautifulSoup(index_html, "html.parser")
    for a in soup.find_all("a", href=True):
        if re.search(r"(opening|closing) grain prices", a.get_text(" ", strip=True), re.I) \
           and "/grain-prices/" in a["href"]:
            return urljoin(INDEX_URL, a["href"])
    return None

def parse_bunge_moose_jaw_html(html: str, *, article_url: str | None = None) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text("\n", strip=True)
    if "Moose Jaw" not in text:
        return {"company": COMPANY, "location": LOCATION, "rows": [], "status": "unsupported",
                "notes": ["no Bunge Moose Jaw board in article"]}
    kind = "closing" if "closing net cash" in text.lower() else "opening"
    rows = []
    for line in text.splitlines():
        m = _LINE.match(line.strip())
        if not m: continue
        commodity = CROPS.get(m.group(1).strip().lower())
        if not commodity: continue
        change = None
        if m.group(3):
            change = float(m.group(4)) * (1 if m.group(3).lower() == "up" else -1)
            if "cents" in line.lower(): change /= 100
        rows.append({"company": COMPANY, "location": LOCATION, "commodity": commodity,
            "delivery_month": None, "delivery_start": None, "delivery_end": None,
            "delivery_label": "Spot", "cash_price": None,
            "cash_price_mt": float(m.group(2).replace(",", "")), "basis": None,
            "futures_price": None, "futures_month": None, "futures_change": None,
            "change": change, "currency": "CAD", "unit": "$/t", "price_kind": "posted_cash",
            "note": f"Bunge Moose Jaw Terminal {kind} net cash price ($CAD/t), via SaskAgToday"})
    notes = [f"{len(rows)} posted cash price(s), {kind} board"]
    if article_url: notes.append(f"article: {article_url}")
    return {"company": COMPANY, "location": LOCATION, "rows": rows,
            "status": "ok" if rows else "empty", "notes": notes}

def _get(url: str) -> str:
    r = requests.get(url, headers=HEADERS, timeout=30); r.raise_for_status(); return r.text

def fetch_bunge_moose_jaw() -> dict[str, Any]:
    url = latest_article_url(_get(INDEX_URL))
    if not url:
        return {"company": COMPANY, "location": LOCATION, "rows": [], "status": "unsupported",
                "notes": [f"no opening/closing grain prices article in {INDEX_URL}"]}
    return parse_bunge_moose_jaw_html(_get(url), article_url=url)
