# us_dtn_source.py
"""
Generic scraper for US grain elevators using the DTN CashBidTable widget.

These sites embed a widget configured like:
    const tableOptions = {
        targetID: "target",
        companyID: 22641,
        ...
    };
    CashBidTable(tableOptions);

The widget renders asynchronously via JavaScript, so Playwright is required.
After rendering, the widget produces an HTML table inside #target (or similar)
which we extract with BeautifulSoup.

Usage (called by GrainBidder.py via the [[us.elevators]] config):
    fetch_us_dtn(url, company_name, playwright) -> pd.DataFrame
"""

from __future__ import annotations

import re
import time
from io import StringIO
from typing import Optional

import pandas as pd
from bs4 import BeautifulSoup
from playwright.sync_api import TimeoutError as PWTimeout

_BU_PER_MT = {
    "corn":      39.3683,
    "soybeans":  36.7437,
    "soybean":   36.7437,
    "wheat":     36.7437,
    "milo":      39.3683,
    "sorghum":   39.3683,
    "ethanol":   39.3683,  # ethanol plants use corn
}

_HEADERS_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
)

# Column name normalisation: maps common DTN table header variants → internal names
_COL_MAP = {
    "commodity":      "Name",
    "name":           "Name",
    "grain":          "Name",
    "location":       "Sub-Location",
    "elevator":       "Sub-Location",
    "site":           "Sub-Location",
    "delivery":       "Delivery",
    "delivery start": "Delivery",
    "delivery end":   "Delivery End",
    # The modern DTN content-services widget (FCS, verified live
    # 2026-12-06) heads its delivery column "DELIVERY LABEL"
    # ("December '26", "New Crop '27") and its contract column
    # "SYMBOL" ("@C7H") — the loader turns the symbol into a month
    # (symbol_to_month_extended), so it maps to Futures Month.
    "delivery label":  "Delivery",
    "delivery period": "Delivery",
    "delivery month":  "Delivery",
    "symbol":          "Futures Month",
    "futures":        "Futures Price",
    "futures price":  "Futures Price",
    "futures month":  "Futures Month",
    "month":          "Futures Month",
    "contract":       "Futures Month",
    "change":         "Change",
    "basis":          "Basis",
    "cash":           "Bushel Cash Price",
    "cash price":     "Bushel Cash Price",
    "cash bid":       "Bushel Cash Price",
    "price":          "Bushel Cash Price",
}


def _header_key(col: object) -> str | None:
    """_COL_MAP key for one column label, or None if unmapped.

    ``pd.read_html`` does not always yield string labels: a table
    with a multi-row header gives tuple (MultiIndex) labels such as
    ``("Cash", "Cash Price")``, and a headerless/numeric first row
    gives int labels. Calling ``.strip()`` on either crashed the
    whole board (2026-12-16 ingestion run 49941397897: brubaker_grain
    and wilton_farmers_union_elevator on tuples, hoffman_ag on ints).

    Tuple labels are flattened to their meaningful text parts —
    non-string parts, blanks, ``Unnamed: ...`` filler from
    read_html, and repeats are dropped — then matched first as the
    joined phrase (``("Futures", "Price")`` -> "futures price") and
    then part by part, last level first, since the deepest header
    row carries the specific name (``("Cash", "Cash Price")`` ->
    "cash price"). Non-string labels (ints) have no header text, so
    they pass through unmapped instead of crashing.
    """
    if isinstance(col, str):
        key = col.strip().lower().rstrip("*").strip()
        return key if key in _COL_MAP else None
    if isinstance(col, tuple):
        parts: list[str] = []
        for part in col:
            if not isinstance(part, str):
                continue
            text = part.strip().lower().rstrip("*").strip()
            if not text or text.startswith("unnamed"):
                continue
            if text not in parts:
                parts.append(text)
        if not parts:
            return None
        joined = " ".join(parts)
        if joined in _COL_MAP:
            return joined
        for text in reversed(parts):
            if text in _COL_MAP:
                return text
    return None


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Rename columns to internal standard names using _COL_MAP."""
    columns = []
    for col in df.columns:
        key = _header_key(col)
        columns.append(_COL_MAP[key] if key is not None else col)
    if columns == list(df.columns):
        return df
    # Assign positionally, not df.rename(columns={...}): rename on a
    # MultiIndex renames per level, so tuple labels would survive
    # unmapped and the required-column checks downstream would miss.
    result = df.copy()
    result.columns = columns
    return result


# CBOT fractional-cent quote: whole cents + eighths, e.g. "460'2"
# (= 460 2/8¢), "-4'6", "433-2". Same notation as the Bushel
# collector's fractional futures/change and the AgriCharts embed's
# futures field. The DTN widget prints futures and change in cents;
# the normalized schema stores dollars, so the conversion is here.
_TICK_RE = re.compile(r"^([+-]?)(\d+)\s*['-]\s*([0-7])s?$", re.IGNORECASE)


def _fractional_cents_to_dollars(value: object) -> object:
    """Convert a fractional-cent quote to dollars; leave the rest alone.

    "460'2" -> 4.6025, "-4'6" -> -0.0475, "1258'0" -> 12.58. Plain
    numbers (already dollars, e.g. 4.23 or "4.60") and blanks pass
    through unchanged — only tick-notation values are converted, so
    a table that already quotes dollars is never double-converted.
    Without this the loader's _parse_decimal would store the cents
    figure verbatim (460.25) — 100x too big.
    """
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    text = str(value).strip()
    if not text:
        return value
    match = _TICK_RE.match(text)
    if not match:
        return value
    sign = -1 if match.group(1) == "-" else 1
    cents = int(match.group(2)) + int(match.group(3)) / 8
    return round(sign * cents / 100, 4)


def _parse_cash_table(html: str, company_name: str) -> pd.DataFrame:
    """Extract all bid tables from rendered HTML and return a normalised DataFrame."""
    soup = BeautifulSoup(html, "lxml")
    tables = soup.find_all("table")
    if not tables:
        return pd.DataFrame()

    all_rows: list[pd.DataFrame] = []
    for tbl in tables:
        try:
            df = pd.read_html(StringIO(str(tbl)), flavor="lxml")[0]
        except Exception:
            continue
        if df.empty or len(df.columns) < 3:
            continue
        df = df.dropna(how="all").reset_index(drop=True)
        df = _normalize_columns(df)
        all_rows.append(df)

    if not all_rows:
        return pd.DataFrame()

    combined = pd.concat(all_rows, ignore_index=True)

    # Ensure required columns exist
    for col in ["Name", "Delivery", "Delivery End", "Futures Month",
                "Futures Price", "Change", "Basis", "Bushel Cash Price"]:
        if col not in combined.columns:
            combined[col] = ""

    # The modern widget carries the delivery window only as a
    # "Delivery Label" ("December '26", "New Crop '27"); the loader
    # maps it to delivery_label, and delivery_end gets the same value
    # so the row is not flagged missing-delivery (the AgriCharts
    # embed does the same with its delivery_month).
    empty_end = (
        combined["Delivery End"].astype(str).str.strip().isin(["", "nan", "None"])
    )
    combined.loc[empty_end, "Delivery End"] = combined.loc[empty_end, "Delivery"]

    # Futures / change are fractional-cent quotes on the widget
    # ("460'2") — convert to dollars (4.6025) before the loader
    # sees them, or it stores the cents figure verbatim.
    for col in ("Futures Price", "Change"):
        if col in combined.columns:
            combined[col] = combined[col].map(_fractional_cents_to_dollars)

    combined["Location"] = company_name

    # Attempt MT cash price from Bushel Cash Price if not present
    if "MT Cash Price" not in combined.columns:
        def _to_mt(row: pd.Series) -> str:
            try:
                price_str = str(row.get("Bushel Cash Price", "")).replace("$", "").strip()
                price_bu  = float(price_str)
                commodity = str(row.get("Name", "")).lower()
                bpu = _BU_PER_MT.get(commodity, 39.3683)
                return str(round(price_bu * bpu, 2))
            except Exception:
                return ""
        combined["MT Cash Price"] = combined.apply(_to_mt, axis=1)

    # Reorder to standard column set
    keep = [c for c in [
        "Location", "Name", "Delivery", "Delivery End",
        "Futures Month", "Futures Price", "Change", "Basis",
        "Bushel Cash Price", "MT Cash Price",
    ] if c in combined.columns]
    return combined[keep]


def fetch_us_dtn(url: str, company_name: str, playwright) -> pd.DataFrame:
    """
    Scrape a US elevator page powered by the DTN CashBidTable widget.

    Args:
        url:          Cash bids page URL
        company_name: Display name for Location column
        playwright:   Playwright instance from sync_playwright context

    Returns:
        Normalised DataFrame.
    """
    if playwright is None:
        # Cycle 20: registry adapters call with no browser (the registry
        # calls fetch_fn() with no arguments and this module must not
        # launch Playwright). The DTN CashBidTable widget renders via
        # JavaScript, so without a render there is nothing to parse.
        # Return empty honestly — never a fake row. A Playwright render
        # check is a later cycle's work.
        print(
            f"[US-DTN WARN] {company_name}: no browser render available — "
            "DTN widget is JS-rendered, returning no rows"
        )
        return pd.DataFrame()

    try:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(user_agent=_HEADERS_UA)
        page    = context.new_page()

        try:
            page.goto(url, wait_until="networkidle", timeout=60_000)
        except PWTimeout:
            # networkidle can time out on heavy pages; proceed anyway
            pass

        # Wait for the DTN widget to render — it injects into a #target div
        # or any div containing a table with bid data
        rendered = False
        for selector in ["#target table", ".cash-bid-table table", "table"]:
            try:
                page.wait_for_selector(selector, timeout=15_000)
                rendered = True
                break
            except PWTimeout:
                continue

        if not rendered:
            print(f"[US-DTN WARN] {company_name}: table did not appear after waiting")

        # Give any pending JS renders a moment to settle
        page.wait_for_timeout(3_000)
        html = page.content()

        context.close()
        browser.close()

        df = _parse_cash_table(html, company_name)
        if df.empty:
            print(f"[US-DTN WARN] {company_name}: no bid table found in rendered page")
            return pd.DataFrame()

        print(f"[US-DTN OK] {company_name}: {len(df)} rows")
        return df

    except Exception as e:
        print(f"[US-DTN ERR] {company_name}: {e}")
        return pd.DataFrame()


# ─── URL-bound registry adapters (Cycle 20) ────────────────────────────────
# Zero-argument wrappers over fetch_us_dtn() for the enabled `dtn`
# entries in us_elevators_urls.toml. The platform registry
# (app/services/source_registry.py) calls fetch_fn() with no arguments,
# so each entry gets its own bound wrapper; the coordinator wires them
# as SourceAdapter rows (mode "direct" — these return a DataFrame).
#
# All 14 entries are JS-only: the DTN widget (classic CashBidTable,
# modern content-services widget, or aghost loader) renders in the
# browser and no static bid rows exist in the page HTML (Cycle 6
# sweep; Sunrise confirmed classic DTN in Cycle 10). The registry
# adapter path has no Playwright render, so every wrapper below calls
# the generic with playwright=None and the generic returns an empty
# DataFrame honestly — never a fake row, and no Playwright is ever
# launched from this module's adapter path. The [sources] toggles for
# these keys are therefore false until a Playwright render check in a
# later cycle proves a page collectable. Live verification of the
# wrappers is a later cycle's GET-probe work; nothing here fetches
# a page.
#
# ONE EXCEPTION (2026-12-06, more-sources boards batch): "fcs"
# (Farmers Cooperative Society) is wired in the registry in mode
# "playwright" with a 180s timeout, and fetch_fcs() passes the live
# Playwright object through — the first real render in this module.
# It stays the exception until another entry proves collectable the
# same way.
#
# SECOND EXCEPTION (2026-12-07, Farmbucks blocked-4 batch):
# "country_visions" is wired the same way (mode "playwright",
# 180s) — same modern DTN widget, one table per location, parsed by
# _parse_country_visions_html so each location keeps its rows.
#
# One exception to the family label: Frontier Coop's widget is
# StoneX, not DTN (Cycle 6/8/9) — the DTN generic path returns empty
# for it too, and a StoneX collector is a separate later-cycle item.

US_DTN_SITES: dict[str, tuple[str, str]] = {
    # key: (company_name, url) — mirrors the enabled `dtn` entries
    # in us_elevators_urls.toml.
    "ag_partners": ("Ag Partners", "https://agpartners.net/cash-bids"),
    "al_corn": ("Al-Corn", "https://www.al-corn.com/cash-bids"),
    "allied_cooperative": ("Allied Cooperative", "https://www.allied.coop/grain/cash-bids"),
    "aurora_coop": ("Aurora Coop", "https://auroracoop.com/markets"),
    "cfs": ("CFS", "https://www.cfscoop.com/products-services/grain"),
    "elite_octane": ("Elite Octane", "https://www.eliteoctane.net/cash-bids"),
    "frontier_coop": ("Frontier Coop", "https://www.frontiercooperative.com/grain/cash-bids"),
    "green_plains": ("Green Plains", "https://gpreinc.com/corn-bids/"),
    "kanza_coop": ("Kanza Coop", "https://www.kanzacoop.com/services/grain"),
    "sunrise": ("Sunrise", "https://www.sunriseco-op.com"),
    "brubaker_grain": ("Brubaker Grain", "https://dtn.brubakergrain.com/"),
    "hoffman_ag": ("Hoffman Ag", "https://dtn.hoffmanag.com/"),
    "wilton_farmers_union_elevator": ("Wilton Farmers Union Elevator", "https://www.wiltonfarmerselevator.com/index.cfm?show=11&mid=5&theLocation=1&cmid=all&layout=19"),
    # 2026-12-06 — more-sources boards batch. NOT the same company as
    # "cfs" above (CFS Coop, aghost widget, parked): this is Farmers
    # Cooperative Society, Sioux Center, IA — modern DTN
    # content-services widget (cash-bids-table-widget-1.0-latest.js
    # from content-services.dtn.com, rendered into #dtnCashBids;
    # siteId/apiKey live in the site's own Vite bundle and are never
    # called server-side — the DTN browser-only-key lesson stands).
    # Verified in a real browser 2026-12-05: live table, Corn Dec
    # '26 cash 4.23, basis -0.37, futures 460'2; widget took ~25s to
    # render. First entry in this module with a real browser render —
    # see fetch_fcs() below.
    "fcs": ("Farmers Cooperative Society", "https://www.farmerscoopsociety.com/cash-bids"),
    # 2026-12-07 — Farmbucks blocked-4 batch (Adam relaxed the
    # own-domain rule 2026-12-05 for these boards). Country Visions
    # Cooperative, Brillion, WI — the SAME modern DTN content-services
    # widget as FCS (cash-bids-table-widget, container
    # #cash-bids-table-widget, siteId e0274901; the widget's apiKey
    # lives in the page and is never called server-side). Unlike FCS
    # it renders one table PER LOCATION (10 on 2026-12-07: Valders,
    # Whitelaw, Chilton, Kiel, Mishicot, Cedar Grove, Random Lake,
    # Readfield, CP Feeds-Valders, Center Valley) — so it gets its
    # own per-location parser below, not the location-collapsing
    # generic. Verified via a rendered dump (GitHub Actions run
    # 47747756822): 65 rows, Corn/Soybeans/Wheat/Oats.
    "country_visions": ("Country Visions Cooperative", "https://www.countryvisionscoop.com/grain"),
    # Next-shortlist batch 2026-12-17.
    # Gateway FS (Red Bud, IL; ~12 grain locations IL/MO): the FS
    # Cooperatives cash-bids page is the same modern DTN widget
    # family as Wanstead/Evergreen FS (LOCATION | DELIVERY LABEL |
    # CASH PRICE | BASIS | SYMBOL ...), JS-rendered — the static
    # page carries no bid rows (verified 2026-12-17). Parsed by
    # _parse_location_tables_html so towns survive.
    "gateway_fs": ("Gateway FS", "https://fscooperatives.com/gatewayfs/agriculture/cash-bids"),
    # Heart of Missouri MFA Agri Services (Boonville / Fayette /
    # Glasgow / Salisbury, MO): classic DTN index.cfm homepage with
    # a "Local Cash Bids" block — one town-headed table per
    # location (Delivery | Cash | Basis), price timestamp current
    # 2026-12-17. MFA Incorporated's own bids sit behind MFA
    # Connect; this affiliate board is the public one. The page
    # also carries futures tables — the parser requires Cash+Basis
    # headers, so futures rows can never leak in as bids.
    "heart_of_missouri_mfa": ("Heart of Missouri MFA", "http://www.heartofmissourimfa.com/index.cfm"),
}


def fetch_ag_partners(playwright=None) -> pd.DataFrame:
    """Fetch Ag Partners via the generic DTN collector.

    JS-only: modern DTN widget (content-services), no static bid
    rows (Cycles 6/8). No browser render on the adapter path, so
    the generic returns an empty DataFrame honestly.
    """
    name, url = US_DTN_SITES["ag_partners"]
    return fetch_us_dtn(url, name, playwright)


def fetch_al_corn(playwright=None) -> pd.DataFrame:
    """Fetch Al-Corn via the generic DTN collector.

    JS-only: classic DTN — <div id="target"> + CashBidTable,
    companyID 239483 (Cycle 6). Exact fit for the generic once
    rendered; no browser render on the adapter path, so the generic
    returns an empty DataFrame honestly.
    """
    name, url = US_DTN_SITES["al_corn"]
    return fetch_us_dtn(url, name, playwright)


def fetch_allied_cooperative(playwright=None) -> pd.DataFrame:
    """Fetch Allied Cooperative via the generic DTN collector.

    JS-only: modern DTN widget (content-services), no static bid
    rows (Cycle 6). No browser render on the adapter path, so the
    generic returns an empty DataFrame honestly.
    """
    name, url = US_DTN_SITES["allied_cooperative"]
    return fetch_us_dtn(url, name, playwright)


def fetch_aurora_coop(playwright=None) -> pd.DataFrame:
    """Fetch Aurora Coop via the generic DTN collector.

    JS-only: modern DTN widget (content-services), no static bid
    rows (Cycle 6). No browser render on the adapter path, so the
    generic returns an empty DataFrame honestly.
    """
    name, url = US_DTN_SITES["aurora_coop"]
    return fetch_us_dtn(url, name, playwright)


def fetch_cfs() -> pd.DataFrame:
    """Fetch CFS via the generic DTN collector.

    JS-only: aghost DTN widget (DtnCashbidDetailsScript.js) with a
    location-cookie flow; the only static table is a futures quotes
    table, not bids (Cycle 6). No browser render on the adapter
    path, so the generic returns an empty DataFrame honestly.
    """
    name, url = US_DTN_SITES["cfs"]
    return fetch_us_dtn(url, name, None)


def fetch_elite_octane(playwright=None) -> pd.DataFrame:
    """Fetch Elite Octane via the generic DTN collector.

    JS-only: <div id="target"> + CIHedging CashBidWidget.js loader,
    no inline tableOptions (Cycle 6). No browser render on the
    adapter path, so the generic returns an empty DataFrame honestly.
    """
    name, url = US_DTN_SITES["elite_octane"]
    return fetch_us_dtn(url, name, playwright)


def fetch_fcs(playwright=None) -> pd.DataFrame:
    """Fetch Farmers Cooperative Society via the generic DTN collector.

    The exception to this module's Cycle-20 rule: the registry calls
    this one in mode "playwright" (timeout 180s), so ``playwright``
    is a live sync_playwright() object and the generic REALLY renders
    the page — the modern DTN content-services widget needs ~25s
    (verified in a real browser 2026-12-05: Sioux Center Corn Dec
    '26 cash 4.23, basis -0.37). Called with no browser it returns
    an empty DataFrame honestly, like every other wrapper here.
    """
    name, url = US_DTN_SITES["fcs"]
    return fetch_us_dtn(url, name, playwright)


def _table_location(table) -> str | None:
    """Location heading for one Country Visions widget table.

    Each location's table sits inside a container ``<div>`` headed by
    the town name (``Valders``, ``WHITELAW``, ``CP Feeds-Valders``).
    Walk up to the nearest ancestor with a direct heading child;
    fall back to the nearest preceding heading in the document.
    All-caps headings (``WHITELAW``) are title-cased so the stored
    label matches the other locations' title case.
    """
    el = table
    for _ in range(6):
        el = el.parent
        if el is None:
            break
        heading = el.find(["h1", "h2", "h3", "h4"], recursive=False)
        if heading is not None:
            name = heading.get_text(" ", strip=True)
            if name:
                return name.title() if name.isupper() else name
    prev = table.find_previous(["h1", "h2", "h3", "h4"])
    if prev is not None:
        name = prev.get_text(" ", strip=True)
        if name:
            return name.title() if name.isupper() else name
    return None


def _parse_country_visions_html(html: str) -> pd.DataFrame:
    """Parse a rendered Country Visions grain page — one table per location.

    The widget's table shape is identical to FCS (Commodity /
    Delivery Label / Cash Price / Basis / Symbol / Futures Price /
    Change), but the generic parser would collapse all 10 locations
    into one, so each table keeps its own location. Commodity labels
    are kept as published (incl. "Corn-Dry Corn Only").
    """
    soup = BeautifulSoup(html, "lxml")
    rows: list[dict] = []
    for table in soup.find_all("table"):
        trs = table.find_all("tr")
        if not trs:
            continue
        header = [c.get_text(" ", strip=True).lower() for c in trs[0].find_all(["th", "td"])]
        if "commodity" not in header or "delivery label" not in header:
            continue
        location = _table_location(table) or US_DTN_SITES["country_visions"][0]

        def col(name: str) -> int | None:
            return header.index(name) if name in header else None

        i_name = col("commodity")
        i_delivery = col("delivery label")
        i_cash = col("cash price")
        i_basis = col("basis")
        i_symbol = col("symbol")
        i_futures = col("futures price")
        i_change = col("change")
        if i_name is None or i_cash is None:
            continue
        for tr in trs[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if not any(cells):
                continue

            def at(idx: int | None) -> str:
                return cells[idx] if idx is not None and idx < len(cells) else ""

            commodity = at(i_name)
            delivery = at(i_delivery)
            # Cash / basis are plain dollars on this widget; futures /
            # change are fractional-cent quotes. The converter passes
            # plain figures through (as strings), so float() them.
            def _as_float(raw) -> float | None:
                if raw is None or (isinstance(raw, str) and not raw.strip()):
                    return None
                try:
                    return float(raw)
                except (TypeError, ValueError):
                    return None

            cash = _as_float(_fractional_cents_to_dollars(at(i_cash)))
            basis = _as_float(_fractional_cents_to_dollars(at(i_basis)))
            futures = _as_float(_fractional_cents_to_dollars(at(i_futures)))
            change = _as_float(_fractional_cents_to_dollars(at(i_change)))
            if cash is None and futures is None:
                continue
            rows.append(
                {
                    "Location": location,
                    "Name": commodity,
                    "Delivery": delivery,
                    "Delivery End": delivery,
                    "Futures Month": at(i_symbol),
                    "Futures Price": futures if futures is not None else "",
                    "Change": change if change is not None else "",
                    "Basis": basis if basis is not None else "",
                    "Bushel Cash Price": cash if cash is not None else "",
                    "MT Cash Price": (
                        round(
                            float(cash)
                            * _BU_PER_MT.get(commodity.lower(), 39.3683),
                            2,
                        )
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


def fetch_country_visions(playwright=None) -> pd.DataFrame:
    """Fetch Country Visions Cooperative via a Playwright render.

    Same modern DTN content-services widget as FCS (container
    ``#cash-bids-table-widget``), but one table per location — parsed
    by _parse_country_visions_html so each location keeps its rows.
    Called with no browser it returns an empty DataFrame honestly.
    """
    name, url = US_DTN_SITES["country_visions"]
    if playwright is None:
        print(
            f"[US-DTN WARN] {name}: no browser render available — "
            "DTN widget is JS-rendered, returning no rows"
        )
        return pd.DataFrame()
    try:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(user_agent=_HEADERS_UA)
        page = context.new_page()
        try:
            page.goto(url, wait_until="networkidle", timeout=60_000)
        except PWTimeout:
            pass
        try:
            page.wait_for_selector("#cash-bids-table-widget table", timeout=60_000)
        except PWTimeout:
            print(f"[US-DTN WARN] {name}: widget table did not appear after waiting")
        # The widget fills all 10 location tables after first paint
        # (verified 2026-12-07: filled within ~15s).
        page.wait_for_timeout(15_000)
        html = page.content()
        context.close()
        browser.close()
        df = _parse_country_visions_html(html)
        if df.empty:
            print(f"[US-DTN WARN] {name}: no bid table found in rendered page")
            return pd.DataFrame()
        print(f"[US-DTN OK] {name}: {len(df)} rows")
        return df
    except Exception as e:
        print(f"[US-DTN ERR] {name}: {e}")
        return pd.DataFrame()


def fetch_frontier_coop() -> pd.DataFrame:
    """Fetch Frontier Coop via the generic DTN collector.

    NOT a DTN widget: the page carries a StoneX widget
    (StonexCashbidScript.js) plus an empty inline JSON model
    (Cycles 6/8/9) — the DTN generic path returns empty for it, as
    it does for every entry here. A StoneX collector is a separate
    later-cycle item, not this adapter.
    """
    name, url = US_DTN_SITES["frontier_coop"]
    return fetch_us_dtn(url, name, None)


def fetch_green_plains(playwright=None) -> pd.DataFrame:
    """Fetch Green Plains via the generic DTN collector.

    JS-only: modern DTN widget (content-services), no static bid
    rows (Cycle 6). No browser render on the adapter path, so the
    generic returns an empty DataFrame honestly.
    """
    name, url = US_DTN_SITES["green_plains"]
    return fetch_us_dtn(url, name, playwright)


def fetch_kanza_coop(playwright=None) -> pd.DataFrame:
    """Fetch Kanza Coop via the generic DTN collector.

    JS-only: ATLAS DTN shell (/dtncashbidwidget/bindlocation),
    no static bid rows (Cycle 6). No browser render on the adapter
    path, so the generic returns an empty DataFrame honestly.
    """
    name, url = US_DTN_SITES["kanza_coop"]
    return fetch_us_dtn(url, name, playwright)


def fetch_sunrise(playwright=None) -> pd.DataFrame:
    """Fetch Sunrise via the generic DTN collector.

    JS-only: classic DTN — <div id="target"> + CashBidTable,
    companyID 23043, CIHedging CashBidWidget.js, ATLAS DTN shell
    (Cycle 10). Exact fit for the generic once rendered; no browser
    render on the adapter path, so the generic returns an empty
    DataFrame honestly.
    """
    name, url = US_DTN_SITES["sunrise"]
    return fetch_us_dtn(url, name, playwright)


def fetch_brubaker_grain(playwright=None) -> pd.DataFrame:
    """Fetch Brubaker Grain via the generic DTN collector.

    JS-only: DTN-subdomain host, widget reference confirmed in HTML
    with live bid rows visible only in the search index (Cycle 1);
    rows still to be confirmed in Playwright. No browser render on
    the adapter path, so the generic returns an empty DataFrame
    honestly.
    """
    name, url = US_DTN_SITES["brubaker_grain"]
    return fetch_us_dtn(url, name, playwright)


def fetch_hoffman_ag(playwright=None) -> pd.DataFrame:
    """Fetch Hoffman Ag via the generic DTN collector.

    JS-only: DTN-subdomain host, widget reference confirmed in HTML
    with live bid rows visible only in the search index (Cycle 1);
    rows still to be confirmed in Playwright. No browser render on
    the adapter path, so the generic returns an empty DataFrame
    honestly.
    """
    name, url = US_DTN_SITES["hoffman_ag"]
    return fetch_us_dtn(url, name, playwright)


def fetch_wilton_farmers_union_elevator(playwright=None) -> pd.DataFrame:
    """Fetch Wilton Farmers Union Elevator via the generic DTN collector.

    JS-only: DTN index.cfm page, widget reference confirmed in HTML
    with live bid rows visible only in the search index (Cycle 1);
    rows still to be confirmed in Playwright. No browser render on
    the adapter path, so the generic returns an empty DataFrame
    honestly.
    """
    name, url = US_DTN_SITES["wilton_farmers_union_elevator"]
    return fetch_us_dtn(url, name, playwright)


# ─── Next-shortlist batch 2026-12-17: location-keeping table parser ──
# Gateway FS (modern DTN widget, LOCATION column) and Heart of
# Missouri MFA (classic DTN, one town-headed table per location)
# share one shape problem: the generic _parse_cash_table collapses
# every row to the company name, losing the town. This parser keeps
# the town from a Location column when present, else from the
# table's heading. A table only counts as a bid table when its
# header carries a cash column AND a basis column — that guard
# keeps the futures tables on the MFA homepage out.

_CASH_HEADERS = ("cash price", "cash", "cash bid", "bid", "price")
_DELIVERY_HEADERS = ("delivery label", "delivery", "delivery period", "delivery month")
_NAME_HEADERS = ("commodity", "name", "grain")
_LOCATION_HEADERS = ("location", "elevator", "site")


def _parse_location_tables_html(html: str, company_name: str) -> pd.DataFrame:
    """Parse rendered bid tables, keeping each row's town.

    Commodity comes from a Commodity/Name column, a single-cell
    section row, or the heading above the table (FS widget tables
    are grouped under commodity headings). Rows without a cash
    price are skipped — never midpointed or invented.
    """
    soup = BeautifulSoup(html, "lxml")
    rows: list[dict] = []

    def _as_float(raw) -> float | None:
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            return None
        try:
            return float(str(raw).replace("$", "").replace(",", "").strip())
        except (TypeError, ValueError):
            converted = _fractional_cents_to_dollars(raw)
            try:
                return float(converted)
            except (TypeError, ValueError):
                return None

    for table in soup.find_all("table"):
        trs = table.find_all("tr")
        if not trs:
            continue
        header = [c.get_text(" ", strip=True).lower() for c in trs[0].find_all(["th", "td"])]

        def col(names) -> int | None:
            for name in names:
                if name in header:
                    return header.index(name)
            return None

        i_cash = col(_CASH_HEADERS)
        i_basis = col(("basis",))
        if i_cash is None or i_basis is None:
            continue
        i_delivery = col(_DELIVERY_HEADERS)
        i_name = col(_NAME_HEADERS)
        i_location = col(_LOCATION_HEADERS)
        i_symbol = col(("symbol", "futures month", "contract", "month"))
        i_futures = col(("futures price", "futures"))
        i_change = col(("change",))
        heading = _table_location(table)
        commodity: str | None = None
        # FS widget: commodity is the heading above a location table.
        if i_name is None and heading and any(
            word in heading.lower()
            for word in ("corn", "soybean", "wheat", "oats", "milo", "sorghum")
        ):
            commodity = heading
            heading = None
        for tr in trs[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if not any(cells):
                continue
            non_empty = [c for c in cells if c]
            if len(non_empty) == 1 and not any(ch.isdigit() for ch in non_empty[0]):
                commodity = non_empty[0]
                continue

            def at(idx: int | None) -> str:
                return cells[idx] if idx is not None and idx < len(cells) else ""

            name = at(i_name) or commodity or ""
            if not name and cells and header and not header[0]:
                # Classic DTN town tables head the commodity column
                # with a blank header cell ("#2 Y Corn" rows).
                name = cells[0]
            # Classic DTN rows fold delivery into the name cell
            # ("#2 Y Corn new crop 2026"); keep as published when no
            # delivery column value exists.
            cash = _as_float(at(i_cash))
            if cash is None or not name:
                continue
            location = at(i_location) or heading or company_name
            basis = _as_float(at(i_basis))
            futures = _as_float(at(i_futures))
            change = _as_float(at(i_change))
            delivery = at(i_delivery)
            rows.append(
                {
                    "Location": location,
                    "Name": name,
                    "Delivery": delivery,
                    "Delivery End": delivery,
                    "Futures Month": at(i_symbol),
                    "Futures Price": futures if futures is not None else "",
                    "Change": change if change is not None else "",
                    "Basis": basis if basis is not None else "",
                    "Bushel Cash Price": cash,
                    "MT Cash Price": round(
                        cash * _BU_PER_MT.get(name.lower(), 39.3683), 2
                    ),
                }
            )
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)[
        [
            "Location", "Name", "Delivery", "Delivery End",
            "Futures Month", "Futures Price", "Change", "Basis",
            "Bushel Cash Price", "MT Cash Price",
        ]
    ]


def _fetch_location_tables(key: str, playwright=None) -> pd.DataFrame:
    """Render a JS bid page and parse its tables keeping towns."""
    name, url = US_DTN_SITES[key]
    if playwright is None:
        print(
            f"[US-DTN WARN] {name}: no browser render available — "
            "bid tables are JS-rendered, returning no rows"
        )
        return pd.DataFrame()
    try:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(user_agent=_HEADERS_UA)
        page = context.new_page()
        try:
            page.goto(url, wait_until="networkidle", timeout=60_000)
        except PWTimeout:
            pass
        try:
            page.wait_for_selector("table", timeout=60_000)
        except PWTimeout:
            print(f"[US-DTN WARN] {name}: no table appeared after waiting")
        page.wait_for_timeout(15_000)
        html = page.content()
        context.close()
        browser.close()
        df = _parse_location_tables_html(html, name)
        if df.empty:
            print(f"[US-DTN WARN] {name}: no bid table found in rendered page")
            return pd.DataFrame()
        print(f"[US-DTN OK] {name}: {len(df)} rows")
        return df
    except Exception as e:
        print(f"[US-DTN ERR] {name}: {e}")
        return pd.DataFrame()


def fetch_gateway_fs(playwright=None) -> pd.DataFrame:
    """Fetch Gateway FS via a Playwright render of its FS cash-bids page."""
    return _fetch_location_tables("gateway_fs", playwright)


def fetch_heart_of_missouri_mfa(playwright=None) -> pd.DataFrame:
    """Fetch Heart of Missouri MFA via a Playwright render (DTN classic)."""
    return _fetch_location_tables("heart_of_missouri_mfa", playwright)
