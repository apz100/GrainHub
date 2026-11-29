"""The Arthur Companies (ND) cash-bid collector — own-domain WordPress AJAX board.

The grain page (arthurcompanies.com/products-services/grain/)
renders an empty ``bushel-bids-container`` shell; the bids are
loaded by the site's own JavaScript from the company's OWN
WordPress AJAX endpoint — no Bushel/Barchart/DTN host is fetched
by the browser or by this collector:

  GET https://arthurcompanies.com/wp-admin/admin-ajax.php
      ?action=bushel_get_bids&location=<town>

which returns JSON ``{"success": true, "data": {"html": ...}}``
where ``html`` is the bid board for that town:
``.bushel-bids-wrapper[data-location]`` holding a location
``<select>`` and one ``.bushel-bids-group`` per commodity
(``.bushel-bids-title`` + ``table.bushel-bids-table`` with
columns Delivery | Bid | Basis | Futures | Change | Month).

Verified live 2026-11-29: 200, 6 locations in the select
(Anamoose, Arthur, Ayr, Beach, Harvey Elevator, Pillsbury),
4 commodity groups per location (Corn, Soy, Spring Wheat,
High Oleic Sunflowers). Arthur itself: 24 rows. All USD.

Units — all dollars as published: Bid, Basis, Futures and
Change are dollars per bushel, except the sunflower row, whose
Bid (24.00) is per hundredweight — sunflowers are quoted $/cwt
in this market (at $/bu it would be absurd, at $/t absurdly
cheap); the row carries unit "$/cwt" and a note saying so, and
the page itself publishes no unit label. The Change cell
carries a ``pos``/``neg`` class; the sign is taken from the
class when the number itself is unsigned.

Commodity labels: "Corn" -> Corn, "Soy" -> Soybeans,
"Spring Wheat" -> Wheat — HRS, "High Oelic Sunflowers" ->
"Sunflowers — High Oleic" (the page misspells Oleic; the
qualifier is kept, the spelling corrected — noted here).

Note: the research listed further Arthur locations (Fargo,
Buffalo, Idaho) that do NOT appear in this board's location
select — this adapter covers exactly the 6 locations the
board serves.

Rows never contain invented values: unparseable or absent cells
become None, with a ``note`` explaining what is missing.

Return shape (matches the other direct_dict collectors):
{"company", "location", "rows", "status", "notes"} where ``status``
is "ok" (rows found), "empty" (boards present but no parseable
rows) or "unsupported" (a board has no bid groups). ``location``
is the first location seen.
"""

from __future__ import annotations

import re
from typing import Any

import requests
from bs4 import BeautifulSoup

CONTACT_USER_AGENT = "GrainHub-Research/1.0 +https://github.com/apz100/GrainHub"

AJAX_URL = "https://arthurcompanies.com/wp-admin/admin-ajax.php"
COMPANY = "The Arthur Companies"
CURRENCY = "USD"
DEFAULT_LOCATION = "Arthur"

# Board title (lowercased) -> canonical commodity name.
COMMODITY_MAP = {
    "corn": "Corn",
    "soy": "Soybeans",
    "soybeans": "Soybeans",
    "spring wheat": "Wheat — HRS",
    "hard red spring wheat": "Wheat — HRS",
    # The board misspells "Oleic" as "Oelic"; the qualifier is
    # kept, the spelling corrected.
    "high oelic sunflowers": "Sunflowers — High Oleic",
    "high oleic sunflowers": "Sunflowers — High Oleic",
    "sunflowers": "Sunflowers",
    "milo": "Milo",
    "oats": "Oats",
    "barley": "Barley",
}

_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")


def _money(text: Any) -> float | None:
    """Parse a plain dollar number ('3.88' / '-0.75') to float."""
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
    label = str(raw).strip()
    if not label:
        return "Unknown"
    return COMMODITY_MAP.get(label.lower(), label)


def _parse_board(
    html: str,
    *,
    company: str = COMPANY,
    currency: str = CURRENCY,
) -> tuple[list[str], list[dict[str, Any]], str | None]:
    """Parse one location's board HTML.

    Returns (locations_in_select, rows, board_location). The
    select lists every location the board serves; ``rows`` are
    this board's rows only.
    """
    soup = BeautifulSoup(html, "html.parser")
    locations: list[str] = []
    select = soup.find("select", id="bushel-location-select")
    if select is not None:
        for option in select.find_all("option"):
            value = (option.get("value") or option.get_text(" ", strip=True)).strip()
            if value:
                locations.append(value)
    wrapper = soup.find("div", class_="bushel-bids-wrapper")
    board_location = (
        wrapper.get("data-location") if wrapper is not None else None
    )
    rows: list[dict[str, Any]] = []
    for group in soup.find_all("div", class_="bushel-bids-group"):
        title = group.find("div", class_="bushel-bids-title")
        commodity = _canonical_commodity(
            title.get_text(" ", strip=True) if title is not None else None
        )
        table = group.find("table")
        if table is None:
            continue
        is_sunflower = "sunflower" in commodity.lower()
        for tr in table.find_all("tr"):
            cells = tr.find_all(["th", "td"])
            if not cells:
                continue
            texts = [c.get_text(" ", strip=True) for c in cells]
            if len(texts) < 6 or texts[0].lower() == "delivery":
                continue
            cash_price = _money(texts[1])
            basis = _money(texts[2])
            futures_price = _money(texts[3])
            change = _money(texts[4])
            if change is not None:
                classes = " ".join(cells[4].get("class") or [])
                if "neg" in classes and change > 0:
                    change = -change
                elif "pos" in classes and change < 0:
                    change = abs(change)
            if all(
                value is None
                for value in (cash_price, basis, futures_price, change)
            ):
                continue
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
                    note = (
                        "Bid only — no basis / futures / change published "
                        "for this row"
                    )
                else:
                    note = "Missing: " + ", ".join(missing)
            if is_sunflower:
                unit = "$/cwt"
                note = (
                    (note + "; " if note else "")
                    + "Sunflower bid as published; sunflowers are quoted "
                    "per hundredweight"
                )
            else:
                unit = "$/bu"
            rows.append(
                {
                    "company": company,
                    "location": board_location,
                    "commodity": commodity,
                    "delivery_month": texts[0] or None,
                    "delivery_start": None,
                    "delivery_end": None,
                    "cash_price": cash_price,
                    "cash_price_mt": None,
                    "basis": basis,
                    "futures_price": futures_price,
                    "futures_month": texts[5] or None,
                    "futures_change": change,
                    "change": change,
                    "currency": currency,
                    "unit": unit,
                    "note": note,
                }
            )
    return locations, rows, board_location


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


def parse_arthur_json(
    text: str,
    *,
    company: str = COMPANY,
    currency: str = CURRENCY,
) -> dict[str, Any]:
    """Parse one AJAX JSON response (one location's board).

    Returns {"company", "location", "rows", "status", "notes"} plus
    a ``locations`` key listing every location in the board's
    select, so the caller can fetch the rest. ``status`` is "ok"
    (rows found), "empty" (board present but no rows) or
    "unsupported" (not the expected AJAX payload).
    """
    notes: list[str] = []
    try:
        import json

        payload = json.loads(text)
    except (ValueError, TypeError):
        return _result(
            company=company,
            location=None,
            rows=[],
            status="unsupported",
            notes=notes + ["response is not valid JSON"],
        ) | {"locations": []}
    data = payload.get("data") if isinstance(payload, dict) else None
    html = data.get("html") if isinstance(data, dict) else None
    if not html or not payload.get("success"):
        return _result(
            company=company,
            location=None,
            rows=[],
            status="unsupported",
            notes=notes + ["response has no board HTML (expected the Arthur AJAX payload)"],
        ) | {"locations": []}
    locations, rows, board_location = _parse_board(
        html, company=company, currency=currency
    )
    notes.append(f"{len(locations)} location(s) in the board select")
    if not rows:
        return _result(
            company=company,
            location=board_location,
            rows=[],
            status="empty",
            notes=notes + ["board present but no bid rows parsed"],
        ) | {"locations": locations}
    return _result(
        company=company,
        location=board_location,
        rows=rows,
        status="ok",
        notes=notes,
    ) | {"locations": locations}


def fetch_arthur_location_json(location: str, timeout: int = 30) -> str:
    """One polite GET of the Arthur AJAX endpoint for one town."""
    response = requests.get(
        AJAX_URL,
        params={"action": "bushel_get_bids", "location": location},
        headers={"User-Agent": CONTACT_USER_AGENT},
        timeout=timeout,
    )
    response.raise_for_status()
    return response.text


def fetch_arthur(*, locations: list[str] | None = None) -> dict[str, Any]:
    """Fetch and parse The Arthur Companies cash bids for all board locations.

    Verified live 2026-11-29: 200, 6 locations, 4 commodity
    groups each (Corn, Soy, Spring Wheat, High Oleic Sunflowers),
    USD. Arthur itself: 24 rows.
    """
    first = parse_arthur_json(fetch_arthur_location_json(DEFAULT_LOCATION))
    if first["status"] == "unsupported":
        return first
    wanted = locations if locations is not None else first.get("locations") or [
        DEFAULT_LOCATION
    ]
    rows: list[dict[str, Any]] = list(first["rows"])
    notes: list[str] = list(first["notes"])
    for location in wanted:
        if location == DEFAULT_LOCATION:
            continue
        board = parse_arthur_json(fetch_arthur_location_json(location))
        if board["status"] == "ok":
            rows.extend(board["rows"])
        else:
            notes.append(f"{location}: {board['status']} — no rows from this board")
    location = rows[0]["location"] if rows else None
    if not rows:
        return _result(
            company=COMPANY,
            location=location,
            rows=[],
            status="empty",
            notes=notes + ["boards present but no bid rows parsed"],
        )
    return _result(
        company=COMPANY, location=location, rows=rows, status="ok", notes=notes
    )
