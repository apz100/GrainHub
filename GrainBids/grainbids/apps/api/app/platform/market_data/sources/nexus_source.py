"""Nexus Cooperative cash-bid board collector (nexus.coop).

The board at https://nexus.coop/cash-bids/ is server-rendered static
HTML — no JavaScript widget, no login, no paywall (verified live
2026-12-06, one polite GET). The page carries one
``<section class="location">`` per delivery point (36 sections), each
with a ``<div class="cashbids_table">`` per commodity headed by the
commodity name, holding a plain ``<table>``:

  Delivery Start | Delivery End | Basis Month | Futures Price |
  Basis | Cash Price | Futures Change

All money values are dollars per bushel as published (futures
4.6025, basis -0.65, cash $3.95). The location filter lists 38
options (All Locations + 37 points); the static page renders every
location's tables, so one GET covers the whole board — 659 data rows
across 36 locations on 2026-12-06, Corn + Soybeans. Reference-buyer
locations (AGP, Cargill, POET, Valero, Absolute Energy, ...) are
recorded exactly as published, the same way the Mid Iowa AgriCharts
embed records its ADM / Cargill / POET reference points.

Market data is provided by StoneX (page footer: "All market data is
provided by StoneX. All prices delayed 10 minutes.") — the board
itself is served from nexus.coop. No currency label appears anywhere
on the page; all locations are in Iowa / Minnesota (US), so rows
carry USD, the same country-rule treatment as the other US boards.

Return shape (matches the other direct_dict collectors):
{"company", "location", "rows", "status", "notes"} where ``status``
is "ok" (rows found), "empty" (page present but no parseable rows)
or "unsupported" (no location sections found).
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

import requests
from bs4 import BeautifulSoup

CONTACT_USER_AGENT = "GrainHub-Research/1.0 +https://github.com/apz100/GrainHub"

NEXUS_URL = "https://nexus.coop/cash-bids/"
NEXUS_COMPANY = "Nexus Cooperative"

COMMODITY_MAP = {
    "corn": "Corn",
    "soybeans": "Soybeans",
    "soybean": "Soybeans",
}

_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")


def _money(text: Any) -> float | None:
    """Parse a $-prefixed or plain number ('$3.95' / '-0.65') to float."""
    if text is None:
        return None
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return float(text)
    cleaned = str(text).replace("$", "").replace(",", "").strip()
    if cleaned in ("", "-", "—", "--"):
        return None
    match = _NUM_RE.search(cleaned)
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


def _canonical_commodity(raw: Any) -> str:
    if not raw:
        return "Unknown"
    label = str(raw).strip().lower()
    if not label:
        return "Unknown"
    return COMMODITY_MAP.get(label, str(raw).strip().title())


def _delivery_month(delivery_start: Any) -> str | None:
    """'12/01/2026' -> 'Dec 2026' (delivery label for the row)."""
    if not delivery_start:
        return None
    text = str(delivery_start).strip()
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m-%d-%Y"):
        try:
            return datetime.strptime(text, fmt).strftime("%b %Y")
        except ValueError:
            continue
    return text or None


def parse_nexus_html(html: str) -> dict[str, Any]:
    """Parse a nexus.coop/cash-bids page into normalized bid rows."""
    soup = BeautifulSoup(html, "lxml")
    sections = soup.find_all("section", class_="location")
    if not sections:
        return {
            "company": NEXUS_COMPANY,
            "location": None,
            "rows": [],
            "status": "unsupported",
            "notes": [
                "no <section class=\"location\"> blocks found on the "
                "Nexus cash-bids page (expected one per delivery point)"
            ],
        }

    rows: list[dict[str, Any]] = []
    for section in sections:
        heading = section.find("h1", recursive=False)
        location = heading.get_text(" ", strip=True) if heading else None
        for block in section.find_all("div", class_="cashbids_table"):
            commodity_heading = block.find("h1", recursive=False)
            commodity = _canonical_commodity(
                commodity_heading.get_text(" ", strip=True)
                if commodity_heading
                else None
            )
            table = block.find("table")
            if table is None:
                continue
            for tr in table.find_all("tr"):
                cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
                if len(cells) < 7:
                    continue
                delivery_start, delivery_end, futures_month = cells[0], cells[1], cells[2]
                futures_price = _money(cells[3])
                basis = _money(cells[4])
                cash_price = _money(cells[5])
                futures_change = _money(cells[6])
                if all(
                    value is None
                    for value in (cash_price, basis, futures_price, futures_change)
                ):
                    continue
                missing = [
                    label
                    for label, value in (
                        ("basis", basis),
                        ("futures", futures_price),
                        ("change", futures_change),
                    )
                    if value is None
                ]
                note = ""
                if missing:
                    if cash_price is not None and len(missing) == 3:
                        note = (
                            "Bid only — no basis / futures / change "
                            "published for this row"
                        )
                    else:
                        note = "Missing: " + ", ".join(missing)
                rows.append(
                    {
                        "company": NEXUS_COMPANY,
                        "location": location,
                        "commodity": commodity,
                        "delivery_month": _delivery_month(delivery_start),
                        "delivery_start": delivery_start or None,
                        "delivery_end": delivery_end or None,
                        "cash_price": cash_price,
                        "cash_price_mt": None,
                        "basis": basis,
                        "futures_price": futures_price,
                        "futures_month": futures_month or None,
                        "futures_symbol": None,
                        "futures_change": futures_change,
                        "change": futures_change,
                        "currency": "USD",
                        "unit": "$/bu",
                        "note": note,
                    }
                )

    location = rows[0]["location"] if rows else None
    if not rows:
        return {
            "company": NEXUS_COMPANY,
            "location": location,
            "rows": [],
            "status": "empty",
            "notes": ["location sections present but no bid rows parsed"],
        }
    return {
        "company": NEXUS_COMPANY,
        "location": location,
        "rows": rows,
        "status": "ok",
        "notes": [],
    }


def fetch_nexus_html(url: str = NEXUS_URL, timeout: int = 30) -> str:
    """One polite GET with the contact User-Agent."""
    response = requests.get(
        url, headers={"User-Agent": CONTACT_USER_AGENT}, timeout=timeout
    )
    response.raise_for_status()
    return response.text


def fetch_nexus() -> dict[str, Any]:
    """Fetch Nexus Cooperative (Iowa / Minnesota, ~36 locations).

    Verified live 2026-12-06: 200, server-rendered tables, 659 rows
    (Corn + Soybeans), USD/bu. Sample: Wells Corn Dec 2026 cash 3.95,
    basis -0.65, futures 4.6025.
    """
    return parse_nexus_html(fetch_nexus_html())
