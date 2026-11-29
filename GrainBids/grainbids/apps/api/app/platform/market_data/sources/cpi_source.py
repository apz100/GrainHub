"""Cooperative Producers, Inc. (CPI Coop, NE) cash-bid collector — own-domain bid tables.

The full bid board (cpicoop.com/grain/bids-futures?board=futures)
is server-rendered HTML on the company's OWN domain: 27 location
tables (class ``bids__table``), one per town, each headed by the
location name, with columns Commodity | Delivery | Basis month |
Basis | Futures | Change | Cash price.

Verified live 2026-11-29: 200, 27 locations, 147 rows (Soybeans
60, Corn 49, Wheat — HRW 28, Milo/Sorghum 10), USD/bu. The page
also carries 5 ``futures__table`` tables (Month / Last / Change /
High / Low) — futures quotes, not bids; they are ignored.

Units — documented conversions, not guesses: ``Cash price`` is
already dollars per bushel ("$12.41"). ``Basis`` is integer cents
("-25" -> -$0.25). ``Futures`` is a CBOT fractional-cent quote
with a dash separator ("1266-2" -> 1266 2/8 cents -> $12.6625),
the same eighths notation as the Bushel collector's "433-2".
``Change`` is "▲ up 22-2" / "▼ down …" — an arrow + a word + a
fractional-cent tick; the sign comes from the word/arrow and the
magnitude is converted to dollars the same way. The conversions
are checked against the published values: cash = futures + basis
holds on the live rows (e.g. Hastings Soybeans Nov 2026: $12.6625
- $0.25 = $12.4125 ~ $12.41 published). NOTE: every change in the
live 2026-11-29 snapshot was "up" (futures up across the board
that day), so the down/unchanged branches are inferred from the
field's meaning, not observed live — covered by a synthetic test.

Commodity labels arrive as "Soybeans (#2 Yellow)", "Corn
(#2 Yellow)", "Wheat (Hard Red Winter, Kansas City)" and
"Milo/Sorghum". The parenthetical grade is stripped and the base
name mapped ("Wheat (Hard Red Winter, Kansas City)" ->
"Wheat — HRW"); "Milo/Sorghum" is kept as published — it names
both synonyms at once and the codebase keeps Milo and Grain
Sorghum as distinct canonical names, so no guess is made.

The footer credits Barchart for market data ("All quote data is
provided and hosted by Barchart Market Data Solutions"), but the
bid values are served in the page HTML from cpicoop.com itself —
no Barchart/DTN host is fetched (no iframe, no barchart.com
script or data endpoint in the page). Same own-domain rule as
Agtegra / Midland: the widget lives on the company's domain, so
it is buildable. Two of the 27 locations are third-party buyer
boards listed on CPI's page (AGP David City, AGP Hastings);
their rows are recorded exactly as published, like Mid Iowa's
ADM/Cargill/POET rows.

Rows never contain invented values: unparseable or absent cells
become None, with a ``note`` explaining what is missing.

Return shape (matches the other direct_dict collectors):
{"company", "location", "rows", "status", "notes"} where ``status``
is "ok" (rows found), "empty" (tables present but no parseable
rows) or "unsupported" (no ``bids__table`` found). ``location``
is the first location seen on the page.
"""

from __future__ import annotations

import re
from typing import Any

import requests
from bs4 import BeautifulSoup

CONTACT_USER_AGENT = "GrainHub-Research/1.0 +https://github.com/apz100/GrainHub"

BOARD_URL = "https://cpicoop.com/grain/bids-futures?board=futures"
COMPANY = "Cooperative Producers, Inc."
CURRENCY = "USD"

# Base commodity name (lowercased, grade parenthetical stripped) ->
# canonical commodity name. "Milo/Sorghum" is deliberately absent:
# it names both synonyms and is kept as published.
COMMODITY_MAP = {
    "corn": "Corn",
    "soybeans": "Soybeans",
    "soybean": "Soybeans",
    "wheat": "Wheat",
    "wheat (hard red winter, kansas city)": "Wheat — HRW",
    "hard red winter wheat": "Wheat — HRW",
    "milo": "Milo",
    "grain sorghum": "Grain Sorghum",
    "sorghum": "Grain Sorghum",
    "oats": "Oats",
    "barley": "Barley",
    "sunflowers": "Sunflowers",
}

_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")
# CBOT fractional-cent quote with a dash separator: "1266-2"
# (= 1266 2/8 cents), "-2-2". Same notation as the Bushel
# collector's _FRAC_RE.
_FRAC_RE = re.compile(r"^([+-]?)(\d+)-([0-7])$")
_PAREN_RE = re.compile(r"\s*\([^)]*\)\s*$")


def _money(text: Any) -> float | None:
    """Parse a plain dollar number ('$12.41' / '4.27') to float."""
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


def _cents_to_dollars(text: Any) -> float | None:
    """Parse an integer-cent figure ('-25') to dollars (-0.25)."""
    value = _money(text)
    return None if value is None else value / 100.0


def _tick_dollars(text: Any) -> float | None:
    """Convert a CBOT fractional-cent tick quote to dollars.

    "1266-2" -> 1266.25 cents -> $12.6625. A plain number in this
    field is likewise cents (the board publishes futures in cents).
    """
    if text is None:
        return None
    cleaned = str(text).replace("$", "").replace(",", "").strip()
    if cleaned in ("", "-", "—", "--"):
        return None
    tick = _FRAC_RE.match(cleaned)
    if tick:
        sign, whole, eighths = tick.groups()
        cents = float(whole) + int(eighths) / 8
        return -cents / 100.0 if sign == "-" else cents / 100.0
    num = _money(cleaned)
    return None if num is None else num / 100.0


def _change_dollars(text: Any) -> float | None:
    """Convert a change cell ('▲ up 22-2' / '▼ down 3-4') to dollars.

    The sign comes from the word (up/down) or the arrow (▲/▼);
    the magnitude is a fractional-cent tick. A bare signed number
    is read as cents. None when the cell carries no number.
    """
    if text is None:
        return None
    cleaned = str(text).strip()
    if cleaned in ("", "-", "—", "--"):
        return None
    low = cleaned.lower()
    if "unchanged" in low or low in ("0", "0-0", "unch"):
        return 0.0
    sign = 1
    if "down" in low or "▼" in cleaned or "▽" in cleaned:
        sign = -1
    # The tick is the last number-like token ("22-2" in "▲ up 22-2").
    tokens = re.findall(r"[+-]?\d+-[0-7]|[+-]?\d+(?:\.\d+)?", cleaned)
    if not tokens:
        return None
    magnitude = _tick_dollars(tokens[-1])
    if magnitude is None:
        return None
    return sign * abs(magnitude)


def _canonical_commodity(raw: Any) -> str:
    if not raw:
        return "Unknown"
    label = str(raw).strip()
    if not label:
        return "Unknown"
    # Try the full label first ("Wheat (Hard Red Winter, Kansas City)").
    hit = COMMODITY_MAP.get(label.lower())
    if hit:
        return hit
    # Otherwise strip the grade parenthetical and map the base name.
    base = _PAREN_RE.sub("", label).strip()
    return COMMODITY_MAP.get(base.lower(), base)


def _make_row(
    *,
    company: str,
    location: str | None,
    cells: list[str],
    currency: str,
) -> dict[str, Any] | None:
    """Build one normalized row from a 7-cell bid row.

    Cells: Commodity | Delivery | Basis month | Basis | Futures |
    Change | Cash price. None if it carries no usable money value.
    """
    if len(cells) < 7:
        return None
    commodity = _canonical_commodity(cells[0])
    cash_price = _money(cells[6])
    basis = _cents_to_dollars(cells[3])
    futures_price = _tick_dollars(cells[4])
    change = _change_dollars(cells[5])
    if all(
        value is None for value in (cash_price, basis, futures_price, change)
    ):
        return None
    missing = [
        label
        for label, value in (
            ("basis", basis),
            ("futures", futures_price),
            ("change", change),
        )
        if value is None
    ]
    note = ""
    if missing:
        if cash_price is not None and len(missing) == 3:
            note = "Bid only — no basis / futures / change published for this row"
        else:
            note = "Missing: " + ", ".join(missing)
    return {
        "company": company,
        "location": location,
        "commodity": commodity,
        "delivery_month": cells[1] or None,
        "delivery_start": None,
        "delivery_end": None,
        "cash_price": cash_price,
        "cash_price_mt": None,
        "basis": basis,
        "futures_price": futures_price,
        "futures_month": cells[2] or None,
        "futures_change": change,
        "change": change,
        "currency": currency,
        "unit": "$/bu",
        "note": note,
    }


def _result(
    *,
    company: str,
    location: str | None,
    rows: list[dict[str, Any]],
    status: str,
    notes: list[str],
) -> dict[str, Any]:
    return {
        "company": company,
        "location": location,
        "rows": rows,
        "status": status,
        "notes": notes,
    }


def parse_cpi_html(
    html: str,
    *,
    company: str = COMPANY,
    currency: str = CURRENCY,
) -> dict[str, Any]:
    """Parse a CPI bid-board page into normalized rows.

    ``html`` is the raw response body of GET ``BOARD_URL``, so tests
    can use a recorded fixture without network. Returns {"company",
    "location", "rows", "status", "notes"}; see the module docstring.
    """
    notes: list[str] = []
    soup = BeautifulSoup(html, "html.parser")
    tables = soup.find_all("table", class_="bids__table")
    if not tables:
        return _result(
            company=company,
            location=None,
            rows=[],
            status="unsupported",
            notes=notes + ["no bids__table found (expected the CPI bid board)"],
        )
    rows: list[dict[str, Any]] = []
    locations: list[str] = []
    for table in tables:
        heading = table.find_previous(["h1", "h2", "h3", "h4"])
        location = heading.get_text(" ", strip=True) if heading else None
        if location:
            locations.append(location)
        body_rows = table.find_all("tr")
        if not body_rows:
            continue
        header = [
            cell.get_text(" ", strip=True).lower()
            for cell in body_rows[0].find_all(["th", "td"])
        ]
        if "cash price" not in header:
            continue
        for tr in body_rows[1:]:
            cells = [
                cell.get_text(" ", strip=True)
                for cell in tr.find_all(["th", "td"])
            ]
            if not any(cells):
                continue
            row = _make_row(
                company=company,
                location=location,
                cells=cells,
                currency=currency,
            )
            if row is not None:
                rows.append(row)
    notes.append(f"{len(locations)} location table(s) on the board")
    location = rows[0]["location"] if rows else None
    if not rows:
        return _result(
            company=company,
            location=location,
            rows=[],
            status="empty",
            notes=notes + ["bid tables present but no bid rows parsed"],
        )
    return _result(
        company=company, location=location, rows=rows, status="ok", notes=notes
    )


def fetch_cpi_html(url: str = BOARD_URL, timeout: int = 30) -> str:
    """One polite GET of the CPI bid board with the contact User-Agent."""
    response = requests.get(
        url, headers={"User-Agent": CONTACT_USER_AGENT}, timeout=timeout
    )
    response.raise_for_status()
    return response.text


def fetch_cpi() -> dict[str, Any]:
    """Fetch and parse Cooperative Producers cash bids from its own board.

    Verified live 2026-11-29: 200, 27 locations, 147 bids
    (Soybeans 60, Corn 49, Wheat — HRW 28, Milo/Sorghum 10),
    USD/bu.
    """
    return parse_cpi_html(fetch_cpi_html())
