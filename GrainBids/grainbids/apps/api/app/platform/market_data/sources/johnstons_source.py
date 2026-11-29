"""Johnston's Grain (Calgary AB / Welwyn SK) daily trade prints — own-domain.

Johnston's Grain is a grain broker (Calgary + Welwyn offices).
Each business day it publishes a "Johnston's Daily" edition at
johnstonsgrain.com/johnstons-daily/<month>-<day>(st|nd|rd|th)-<year>/
(e.g. .../november-27th-2026/), and each edition carries a "Trades
Update" table: the grain trades done through its offices that day.

The table is server-rendered HTML on the company's OWN domain —
no Barchart/DTN host is fetched — so the adapter rule is
satisfied. Verified live 2026-11-29: HTTP 200 at the index and
at the Nov 27 edition, 6 trades (Yellow Peas 10.00, Canary Seed
0.20/lb, Feed Barley 5.00, Feed Rye 5.30, Corn 6.00 x2), CAD.

MODELLING — these are TRADES, not a bid board (price_kind
"trade", migration 0024), and the rows say so:
- ``location`` is the SELLER TOWN as published ("Regina, SK") —
  where the grain sits, not an elevator posting a bid.
- ``cash_price`` is the CONTRACTED price. Most trades quote
  $/bu FOB Farm; Canary Seed quotes $/lb, converted to $/bu at
  the standard 50 lb/bu canaryseed bushel weight (documented
  below, not guessed per-trade).
- ``delivery_start`` / ``delivery_end`` are the SHIPMENT WINDOW
  as published ("01/04/27 – 03/31/27"); ``delivery_label`` keeps
  the published range. There is no futures month and no basis —
  a trade has neither — so both are None (the ingestion gate is
  relaxed for price_kind "trade").
- ``quantity`` and ``grade`` are NOT stored: the price schema has
  no columns for them. They are carried in the row ``note`` (and
  the adapter result notes) so the loss is visible, not silent.
  Two trades for the same town/commodity/price/window collapse
  to one stored row (same composite key) — the Nov 27 edition
  has exactly such a pair (2x Corn, Glen Ewen, $6.00/bu, same
  window, different quantities) — the price signal is identical,
  the quantities differ. 6 trades -> 5 stored rows.

NOT built, on the same pages, by design:
- "Johnstons Connected" listings table (delivered offers to a
  destination town, $/MT): offers, not trades and not bids — a
  third kind ("listing") for a later batch, not shoehorned here.
- The per-town FOB bid-RANGE table (Feed Barley "$5.15-$5.45"
  per town): a range is not a price point, and recording the
  midpoint would invent a price nobody quoted. Needs low/high
  columns before it can be modelled honestly.

Return shape (matches the other direct_dict collectors):
{"company", "location", "rows", "status", "notes"} where ``status``
is "ok" (trades found), "empty" (trades table present but no
parseable trades) or "unsupported" (no trades table / no dated
edition found). ``location`` is the first seller town seen.
"""

from __future__ import annotations

from datetime import date
import re
from typing import Any

import requests
from bs4 import BeautifulSoup

CONTACT_USER_AGENT = "GrainHub-Research/1.0 +https://github.com/apz100/GrainHub"

INDEX_URL = "https://johnstonsgrain.com/johnstons-daily/"
COMPANY = "Johnston's Grain"
CURRENCY = "CAD"

# Dated edition slugs on the index page, e.g.
# /johnstons-daily/november-27th-2026/ (the index lists newest
# first, but the adapter picks the max date, not the first link).
_EDITION_RE = re.compile(
    r"/johnstons-daily/([a-z]+)-(\d{1,2})(?:st|nd|rd|th)-(\d{4})/",
    re.IGNORECASE,
)
_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5,
    "june": 6, "july": 7, "august": 8, "september": 9, "october": 10,
    "november": 11, "december": 12,
}
_TRADES_HEADER = ["commodity", "contract date", "grade", "price", "quantity", "seller location", "shipment"]

# Standard bushel weights (lb/bu) for the $/lb -> $/bu conversion
# below. Only canary seed trades in $/lb on this board; its 50
# lb/bu is the Canadian Grain Commission standard bushel weight.
# Any other $/lb commodity is skipped, not converted on a guess.
_LB_PER_BU = {"canary seed": 50.0}

_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")
_PRICE_RE = re.compile(
    r"CAD\s*\$?\s*([-+]?\d+(?:\.\d+)?)\s*/\s*(bu|lb|MT|t)\b", re.IGNORECASE
)
_SHIP_RE = re.compile(
    r"(\d{1,2})/(\d{1,2})/(\d{2})\s*[–\-—]\s*(\d{1,2})/(\d{1,2})/(\d{2})"
)


def _money(text: Any) -> float | None:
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


def _parse_ship_window(raw: str | None) -> tuple[str | None, str | None]:
    """'01/04/27 – 03/31/27' -> ('2027-01-04', '2027-03-31')."""
    if not raw:
        return None, None
    match = _SHIP_RE.search(raw)
    if not match:
        return None, None
    m1, d1, y1, m2, d2, y2 = (int(g) for g in match.groups())
    try:
        start = date(2000 + y1, m1, d1)
        end = date(2000 + y2, m2, d2)
    except ValueError:
        return None, None
    return start.isoformat(), end.isoformat()


def _parse_price(raw: str | None, commodity: str) -> tuple[float | None, str | None, str]:
    """Price cell -> (cash_price $/bu, cash_price_mt, unit label).

    "$/bu" is native. "$/lb" converts at the documented bushel
    weight for that commodity (canary seed only); anything else in
    $/lb is unparseable rather than guessed. "$/MT" converts at
    2204.62 lb/t via the $/bu figure using the same bushel weight
    the ingestion factor table uses — in practice the trades table
    quotes $/bu and $/lb only.
    """
    if not raw:
        return None, None, ""
    match = _PRICE_RE.search(str(raw))
    if not match:
        return None, None, ""
    value = float(match.group(1))
    unit = match.group(2).lower()
    if unit == "bu":
        return value, None, "$/bu"
    if unit == "lb":
        lb_per_bu = _LB_PER_BU.get(commodity.strip().lower())
        if lb_per_bu is None:
            return None, None, "$/lb (no bushel weight on file — skipped)"
        return value * lb_per_bu, None, f"$/lb -> $/bu @ {lb_per_bu:g} lb/bu"
    # $/MT: convert to $/bu through the tonne (2204.62 lb/t) and
    # the commodity's bushel weight; same weight table as $/lb.
    lb_per_bu = _LB_PER_BU.get(commodity.strip().lower())
    if lb_per_bu is None:
        return None, value, "$/MT"
    return value * lb_per_bu / 2204.62, value, f"$/MT -> $/bu @ {lb_per_bu:g} lb/bu"


def _latest_edition_url(index_html: str) -> str | None:
    """Newest dated edition link on the Johnston's Daily index."""
    soup = BeautifulSoup(index_html, "html.parser")
    best: tuple[date, str] | None = None
    for a in soup.find_all("a", href=True):
        match = _EDITION_RE.search(a["href"])
        if not match:
            continue
        month_name, day, year = match.groups()
        month = _MONTHS.get(month_name.lower())
        if month is None:
            continue
        try:
            edition_date = date(int(year), month, int(day))
        except ValueError:
            continue
        href = a["href"]
        if not href.startswith("http"):
            href = "https://johnstonsgrain.com" + href
        if best is None or edition_date > best[0]:
            best = (edition_date, href)
    return best[1] if best else None


def _find_trades_table(soup: BeautifulSoup):
    """The table whose header row is the Daily Trades header."""
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue
        header = [
            cell.get_text(" ", strip=True).lower()
            for cell in rows[0].find_all(["th", "td"])
        ]
        if header == _TRADES_HEADER:
            return table
    return None


def parse_johnstons_html(
    html: str,
    *,
    company: str = COMPANY,
    currency: str = CURRENCY,
    edition_url: str | None = None,
) -> dict[str, Any]:
    """Parse a Johnston's Daily edition page into trade rows.

    ``html`` is the raw response body of the edition page, so tests
    can use a recorded fixture without network. Returns {"company",
    "location", "rows", "status", "notes"}; see the module docstring.
    """
    notes: list[str] = []
    if edition_url:
        notes.append(f"edition: {edition_url}")
    soup = BeautifulSoup(html, "html.parser")
    table = _find_trades_table(soup)
    if table is None:
        return {
            "company": company,
            "location": None,
            "rows": [],
            "status": "unsupported",
            "notes": notes + ["no Daily Trades table found (expected the trades header)"],
        }
    rows: list[dict[str, Any]] = []
    skipped: list[str] = []
    for tr in table.find_all("tr")[1:]:
        cells = [cell.get_text(" ", strip=True) for cell in tr.find_all(["th", "td"])]
        if len(cells) < 7 or not any(cells):
            continue
        commodity, contract_date, grade, price_raw, quantity, seller_town, shipment = cells[:7]
        if not commodity or commodity.lower() == "commodity":
            continue
        cash_price, cash_price_mt, unit_note = _parse_price(price_raw, commodity)
        if cash_price is None and cash_price_mt is None:
            skipped.append(f"{commodity} @ {seller_town or '?'}: unparseable price {price_raw!r}")
            continue
        ship_start, ship_end = _parse_ship_window(shipment)
        note_parts = [f"Trade {contract_date or '?'}; {unit_note}" if unit_note else f"Trade {contract_date or '?'}"]
        if grade:
            note_parts.append(f"grade: {grade}")
        if quantity:
            note_parts.append(f"qty: {quantity}")
        rows.append(
            {
                "company": company,
                "location": seller_town or None,
                "commodity": commodity,
                "delivery_month": None,
                "delivery_start": ship_start,
                "delivery_end": ship_end,
                "delivery_label": shipment or None,
                "cash_price": cash_price,
                "cash_price_mt": cash_price_mt,
                "basis": None,
                "futures_price": None,
                "futures_month": None,
                "futures_change": None,
                "change": None,
                "currency": currency,
                "unit": "$/bu",
                "price_kind": "trade",
                "note": "; ".join(note_parts),
            }
        )
    if skipped:
        notes.append(f"skipped {len(skipped)} unparseable trade(s): " + "; ".join(skipped))
    location = rows[0]["location"] if rows else None
    if not rows:
        return {
            "company": company,
            "location": location,
            "rows": [],
            "status": "empty",
            "notes": notes + ["trades table present but no trade rows parsed"],
        }
    notes.append(f"{len(rows)} trade(s) in this edition")
    return {"company": company, "location": location, "rows": rows, "status": "ok", "notes": notes}


def fetch_johnstons_html(url: str = INDEX_URL, timeout: int = 30) -> str:
    """One polite GET with the contact User-Agent."""
    response = requests.get(
        url, headers={"User-Agent": CONTACT_USER_AGENT}, timeout=timeout
    )
    response.raise_for_status()
    return response.text


def fetch_johnstons() -> dict[str, Any]:
    """Fetch the latest Johnston's Daily edition and parse its trades.

    Verified live 2026-11-29: HTTP 200 at the index and at the
    Nov 27, 2026 edition, 6 trades (5 stored rows — the two Corn
    trades from Glen Ewen share one composite key).
    """
    index_html = fetch_johnstons_html(INDEX_URL)
    edition_url = _latest_edition_url(index_html)
    if edition_url is None:
        return {
            "company": COMPANY,
            "location": None,
            "rows": [],
            "status": "unsupported",
            "notes": [f"no dated edition link found on {INDEX_URL}"],
        }
    return parse_johnstons_html(
        fetch_johnstons_html(edition_url), edition_url=edition_url
    )
