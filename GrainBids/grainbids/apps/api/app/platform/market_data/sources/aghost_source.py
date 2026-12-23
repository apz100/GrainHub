"""DTN AgHost portal cash-bid boards — Ursa Farmers Coop + Michael Foods.

Both boards are DTN AgHost (``aghost.net``) portals whose bid tables
are JS-filled: the static HTML carries the table structure, delivery
months and futures, but Basis and Cash Price arrive only after the
portal script runs, so Playwright is required. Verified live
2026-12-07 via a rendered dump (GitHub Actions run 47747756822).

Ursa (Meyer, IL — default location, ``theLocation=1``) renders all
three commodities at once via ``cmid=all``:

  Delivery | Cash Price | Futures Change | Futures Month | Basis | Futures Price

Michael Foods (Wakefield, NE — default location, ``theLocation=7``,
Corn only) renders one table:

  Delivery | Futures Month | Futures Change | Futures Price | Basis | Cash Price

Futures / change are CBOT fractional-cent quotes (``462'2``,
``2'0``) converted to dollars here (4.6225, 0.02); cash and basis
are dollars as published (4.3755, -0.2470). The commodity is the
``CORN`` / ``SOYBEANS`` / ``WHEAT`` label above each table; the
location comes from the portal's Location select (``theLocation``
value → option text). Other locations sit behind the selector and
are NOT captured — same default-location-only limit as FCS.

No currency label appears anywhere on either page; all locations
are in Illinois / Nebraska / Minnesota (US), so rows carry USD, the
same country-rule treatment as the other US boards. The widget's
DTN Portal key is never called server-side — the browser renders it.

Return shape (matches the other playwright collectors — a DataFrame
with the standard columns, consumed by the poller via CSV upload):
Location, Name, Delivery, Delivery End, Futures Month, Futures
Price, Change, Basis, Bushel Cash Price, MT Cash Price.
"""

from __future__ import annotations

import re
from typing import Optional

import pandas as pd
from bs4 import BeautifulSoup
from playwright.sync_api import TimeoutError as PWTimeout

URSA_URL = (
    "https://www.aghost.net/e0046401/index.cfm"
    "?show=11&mid=3&theLocation=1&cmid=all&layout=19"
)
MICHAEL_URL = (
    "https://michaelfoodscashbids.com/index.cfm"
    "?show=11&mid=3&theLocation=7&cmid=1&layout=19"
)
URSA_COMPANY = "Ursa Farmers Coop"
MICHAEL_COMPANY = "Michael Foods"

_HEADERS_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
)

COMMODITY_MAP = {
    "corn": "Corn",
    "soybeans": "Soybeans",
    "soybean": "Soybeans",
    "wheat": "Wheat",
    # Hensall Co-op legacy AgHost portal (dtn.hdc.on.ca, verified
    # 2026-12-17): grade/class labels above each table.
    "#2 yellow corn": "Corn",
    "soft red wheat": "Wheat — SRW",
    "soft white wheat": "Wheat — SWW",
    "hard red wheat": "Wheat — HRW",
    "hard red spring wheat": "Wheat — HRS",
}

_BU_PER_MT = {
    "corn": 39.3683,
    "soybeans": 36.7437,
    "soybean": 36.7437,
    "wheat": 36.7437,
    "wheat — srw": 36.7437,
    "wheat — sww": 36.7437,
    "wheat — hrw": 36.7437,
    "wheat — hrs": 36.7437,
}

_NUM_RE = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)")
_TICK_RE = re.compile(r"^([+-]?)(\d+)\s*['-]\s*([0-7])s?$", re.IGNORECASE)


def _money(text) -> float | None:
    """Parse a dollar figure ('4.3755' / '-0.2470') to float."""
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


def _fractional_cents_to_dollars(value) -> float | None:
    """Convert a fractional-cent quote to dollars; plain numbers pass through.

    "462'2" -> 4.6225, "2'0" -> 0.02, "-1'6" -> -0.02. A plain dollar
    figure ("4.3755") is returned unchanged — only tick-notation
    values are converted, so a table that already quotes dollars is
    never double-converted.
    """
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    match = _TICK_RE.match(text)
    if not match:
        return _money(text)
    sign = -1 if match.group(1) == "-" else 1
    cents = int(match.group(2)) + int(match.group(3)) / 8
    return round(sign * cents / 100, 4)


def _title_location(raw: str) -> str:
    """'MEYER' -> 'Meyer'; 'Wakefield, NE' -> 'Wakefield' (town only)."""
    name = raw.split(",")[0].strip()
    if name.isupper():
        name = name.title()
    return name


def _location_from_select(soup: BeautifulSoup, location_value: str) -> str | None:
    """Map the portal's Location select value to its town name."""
    for sel in soup.find_all("select"):
        options = sel.find_all("option")
        if not options:
            continue
        mapping = {
            (o.get("value") or "").strip(): o.get_text(strip=True)
            for o in options
        }
        if location_value in mapping:
            return _title_location(mapping[location_value])
    return None


def parse_aghost_html(html: str, location_value: str, default_location: str) -> pd.DataFrame:
    """Parse a rendered AgHost cash-bids page (detail view).

    ``location_value`` is the ``theLocation`` URL parameter; the town
    name is read from the page's Location select. ``default_location``
    is used only if the select cannot be read.
    """
    soup = BeautifulSoup(html, "lxml")
    location = _location_from_select(soup, location_value) or default_location
    rows: list[dict] = []
    for table in soup.find_all("table"):
        trs = table.find_all("tr")
        if not trs:
            continue
        # Header is not always row 0: Whiteleather puts a location
        # row ("", "Minerva") above it (2026-12-18 probe).
        header_idx = None
        header: list[str] = []
        for idx, tr in enumerate(trs[:3]):
            cells = [c.get_text(" ", strip=True).lower() for c in tr.find_all(["th", "td"])]
            if "cash price" in cells:
                header_idx, header = idx, cells
                break
        if header_idx is None:
            continue
        # Whiteleather/Tharaldson homepage variant: header starts at
        # Futures Month, each data row carries an extra leading
        # delivery cell (6 cells vs 5 headers).
        homepage_variant = header[:1] == ["futures month"] and "cash price" in header
        if not homepage_variant and ("delivery" not in header or "cash price" not in header):
            continue
        if len(header) > 7:
            continue

        def col(*names: str) -> int | None:
            for name in names:
                if name in header:
                    return header.index(name)
            return None

        if homepage_variant:
            i_delivery, i_month, i_change, i_futures, i_basis, i_cash = 0, 1, 2, 3, 4, 5
        else:
            i_delivery = col("delivery")
            i_cash = col("cash price")
            i_change = col("futures change", "change")
            i_month = col("futures month")
            i_basis = col("basis")
            i_futures = col("futures price")
        i_mt = col("converted price (tonnes)", "converted cash price", "price / (tonnes)")
        if i_delivery is None or i_cash is None:
            continue
        # Commodity label: the CORN / SOYBEANS / WHEAT text above the table.
        commodity = "Unknown"
        label = table.find_previous(string=lambda s: s and s.strip().lower() in COMMODITY_MAP)
        if label:
            commodity = COMMODITY_MAP[label.strip().lower()]
        else:
            # Homepage variant heading is "CORN Minerva" as one string.
            heading = table.find_previous(
                string=lambda s: bool(s) and s.strip().split()[:1] and s.strip().split()[0].lower() in COMMODITY_MAP and len(s.strip()) < 40
            )
            if heading:
                commodity = COMMODITY_MAP[heading.strip().split()[0].lower()]
        # The first section label can also sit inside the table,
        # above the header row (Whiteleather single-table layout).
        for tr in trs[:header_idx]:
            for cell in tr.find_all(["th", "td"]):
                text = cell.get_text(" ", strip=True).lower()
                words = text.replace("-", " ").split()
                if text in COMMODITY_MAP:
                    commodity = COMMODITY_MAP[text]
                elif len(words) <= 3 and words and words[0] in COMMODITY_MAP:
                    commodity = COMMODITY_MAP[words[0]]
        for tr in trs[header_idx + 1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if not any(cells):
                continue
            # One table can carry several commodity sections
            # (Whiteleather homepage: CORN rows, then a SOYBEANS
            # section row, location row and repeated header, then
            # soybean rows — 2026-12-23 hero showed the soybean
            # cash/basis labelled Corn because every row inherited
            # the first section's commodity). A section row switches
            # the commodity for the rows below it; repeated header
            # rows are never data.
            lowered = [c.lower() for c in cells if c]
            if "cash price" in lowered and "futures month" in lowered:
                continue
            section = None
            for cell in lowered:
                words = cell.replace("-", " ").split()
                if cell in COMMODITY_MAP:
                    section = COMMODITY_MAP[cell]
                    break
                if len(words) <= 3 and words and words[0] in COMMODITY_MAP and _money(cell) is None:
                    section = COMMODITY_MAP[words[0]]
                    break
            if section is not None and len(lowered) <= 2:
                commodity = section
                continue

            def at(idx: int | None) -> str:
                return cells[idx] if idx is not None and idx < len(cells) else ""

            delivery = at(i_delivery)
            cash = _money(at(i_cash))
            basis = _money(at(i_basis))
            futures = _fractional_cents_to_dollars(at(i_futures))
            change = _fractional_cents_to_dollars(at(i_change))
            mt = _money(at(i_mt))
            if not delivery or (cash is None and futures is None):
                continue
            # Futures-symbol cross-check: @C/@S/@W symbols name the
            # commodity outright. A row whose symbol contradicts its
            # section label is a mislabelled row (the Whiteleather
            # soybean-as-corn hero) — exclude it honestly rather
            # than publish it under the wrong commodity.
            symbol = re.match(r"@([CSW])\d", at(i_month).strip(), re.IGNORECASE)
            if symbol:
                symbol_commodity = {"C": "Corn", "S": "Soybeans", "W": "Wheat"}[
                    symbol.group(1).upper()
                ]
                if commodity == "Unknown":
                    commodity = symbol_commodity
                elif not commodity.lower().startswith(symbol_commodity.lower()):
                    continue
            rows.append(
                {
                    "Location": location,
                    "Name": commodity,
                    "Delivery": delivery,
                    "Delivery End": delivery,
                    "Futures Month": at(i_month),
                    "Futures Price": futures if futures is not None else "",
                    "Change": change if change is not None else "",
                    "Basis": basis if basis is not None else "",
                    "Bushel Cash Price": cash if cash is not None else "",
                    "MT Cash Price": (
                        mt
                        if mt is not None
                        else round(cash * _BU_PER_MT.get(commodity.lower(), 39.3683), 2)
                        if cash is not None
                        else ""
                    ),
                }
            )
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)[
        [
            "Location",
            "Name",
            "Delivery",
            "Delivery End",
            "Futures Month",
            "Futures Price",
            "Change",
            "Basis",
            "Bushel Cash Price",
            "MT Cash Price",
        ]
    ]


def _fetch_aghost(url: str, company: str, location_value: str, default_location: str, playwright) -> pd.DataFrame:
    if playwright is None:
        print(
            f"[AGHOST WARN] {company}: no browser render available — "
            "AgHost portal is JS-filled, returning no rows"
        )
        return pd.DataFrame()
    try:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(user_agent=_HEADERS_UA)
        page = context.new_page()
        for attempt in range(2):
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=60_000)
                break
            except PWTimeout:
                break
            except Exception:
                if attempt == 1:
                    raise
                page.wait_for_timeout(5_000)
        try:
            page.wait_for_selector("table", timeout=60_000)
        except PWTimeout:
            print(f"[AGHOST WARN] {company}: no table appeared after waiting")
        # The portal fills Basis / Cash Price after the static table
        # appears (verified 2026-12-07: filled within ~15s).
        page.wait_for_timeout(15_000)
        html = page.content()
        context.close()
        browser.close()
        df = parse_aghost_html(html, location_value, default_location)
        if df.empty:
            print(f"[AGHOST WARN] {company}: no bid table found in rendered page")
            return pd.DataFrame()
        print(f"[AGHOST OK] {company}: {len(df)} rows")
        return df
    except Exception as e:
        print(f"[AGHOST ERR] {company}: {e}")
        return pd.DataFrame()


def fetch_ursa(playwright=None) -> pd.DataFrame:
    """Fetch Ursa Farmers Coop (Meyer, IL; Corn + Soybeans + Wheat)."""
    return _fetch_aghost(URSA_URL, URSA_COMPANY, "1", "Meyer", playwright)


def fetch_michael_foods(playwright=None) -> pd.DataFrame:
    """Fetch Michael Foods (Wakefield, NE; Corn only)."""
    return _fetch_aghost(MICHAEL_URL, MICHAEL_COMPANY, "7", "Wakefield", playwright)


WHITELEATHER_URL = "https://www.whiteleathergrain.com/"
THARALDSON_URL = "http://www.cmgtharaldsonethanol.com/"


def fetch_whiteleather(playwright=None) -> pd.DataFrame:
    """Fetch Whiteleather Grain (Minerva, OH) homepage AgHost table.

    Static page verified 2026-12-17: CORN/SOYBEANS Minerva tables,
    Basis/Cash Price JS-filled. Playwright render required.
    """
    return _fetch_aghost(WHITELEATHER_URL, "Whiteleather Grain", "", "Minerva", playwright)


def fetch_tharaldson(playwright=None) -> pd.DataFrame:
    """Fetch Tharaldson Ethanol (Casselton, ND) homepage AgHost table.

    Search-index verified current 2026-12-16 (corn delivery dates
    through 2028), but direct fetches from the build VM timed out;
    toggle stays off until a production render proves it.
    """
    return _fetch_aghost(THARALDSON_URL, "Tharaldson Ethanol", "", "Casselton", playwright)
