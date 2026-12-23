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
    "del":            "Delivery",  # CFS details widget header
    "chg":            "Change",
    "cbot":           "Futures Price",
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
    "futures change": "Change",  # classic DTN detail header (Wilton)
    "basis":          "Basis",
    "cash":           "Bushel Cash Price",
    "cash price":     "Bushel Cash Price",
    "cash bid":       "Bushel Cash Price",
    "price":          "Bushel Cash Price",
    "bid":            "Bushel Cash Price",  # CIHedging widget (elite/sunrise/al-corn)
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
    """Rename columns to internal standard names using _COL_MAP.

    Two source headers can map to the same internal name ("Delivery"
    + "Delivery Label", "Cash" + "Cash Price" — classic DTN boards
    like Ray Carroll / Brubaker, 2026-12-18 ingestion: duplicate
    labels crashed pd.concat with "Reindexing only valid with
    uniquely valued Index objects"). Duplicates are coalesced
    positionally — first non-empty value wins — so the result always
    has unique labels.
    """
    columns = []
    for col in df.columns:
        key = _header_key(col)
        if key is not None:
            columns.append(_COL_MAP[key])
        elif col is None or (isinstance(col, float) and col != col):
            # Unnamed header cell (classic DTN detail tables carry
            # one or two): label it "" so downstream code can find
            # it — a float NaN label is unhashable-by-value in
            # label-keyed pandas calls and crashed Brubaker /
            # Hoffman / Wilton / Ray Carroll in production
            # (2026-12-20 ingestion: "'nan' not found in columns"
            # from astype({nan: object})).
            columns.append("")
        else:
            columns.append(col)
    # Coalesce duplicates purely positionally. Never key a pandas
    # call by column label here: labels may be NaN, duplicated, or
    # tuples, and label-keyed dtype mapping is what crashed above.
    keep: list[int] = []
    seen: dict[str, int] = {}
    merged_columns: dict[int, pd.Series] = {}
    for idx, col in enumerate(columns):
        label = str(col)
        if label not in seen:
            seen[label] = idx
            keep.append(idx)
            merged_columns[idx] = df.iloc[:, idx].astype(object).reset_index(drop=True)
            continue
        first = merged_columns[seen[label]]
        other = df.iloc[:, idx].astype(object).reset_index(drop=True)
        empty = first.isna() | (first.astype(str).str.strip().isin(["", "nan", "None"]))
        merged_columns[seen[label]] = first.where(~empty, other)
    result = pd.DataFrame({columns[idx]: merged_columns[idx] for idx in keep})
    result.index = df.index
    # The dict above collapses if two kept labels stringify alike
    # but differ in type (e.g. 1 and "1"); rebuild positionally in
    # that rare case so no column is silently dropped.
    if len(result.columns) != len(keep):
        result = pd.concat(
            [merged_columns[idx].rename(columns[idx]) for idx in keep], axis=1
        )
        result.index = df.index
    return result


def _read_bid_table(tbl) -> pd.DataFrame | None:
    """One rendered <table> as a normalized bid frame, or None.

    Only tables carrying BOTH a cash-price and a basis column are
    bid tables. The generic parser used to accept every table on
    the page (futures quotes, layout wrappers), so Wilton/Hoffman
    returned 227/255 rows that all failed normalization for missing
    cash/basis (2026-12-18 ingestion). When read_html's first-row
    header does not yield cash+basis (classic DTN pages put a
    title/location row above the real header), scan the first rows
    for the header row instead.
    """
    try:
        df = pd.read_html(StringIO(str(tbl)), flavor="lxml")[0]
    except Exception:
        return None
    if df.empty or len(df.columns) < 3:
        return None
    df = _normalize_columns(df.dropna(how="all").reset_index(drop=True))
    if "Bushel Cash Price" in df.columns and "Basis" in df.columns:
        return df
    try:
        raw = pd.read_html(StringIO(str(tbl)), flavor="lxml", header=None)[0]
    except Exception:
        return None
    raw = raw.dropna(how="all").reset_index(drop=True)
    for idx in range(min(6, len(raw))):
        candidate = raw.iloc[idx + 1:].copy()
        if candidate.empty:
            continue
        candidate.columns = list(raw.iloc[idx])
        candidate = _normalize_columns(candidate.reset_index(drop=True))
        if "Bushel Cash Price" in candidate.columns and "Basis" in candidate.columns:
            return candidate
    return None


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


def _soup(html: str) -> BeautifulSoup:
    """Parse rendered HTML with script/style removed.

    Classic DTN boards write cash/basis via document.write inside
    <script>displayNumber(...)</script> cells (Wilton, Hoffman,
    Brubaker, verified 2026-12-23). The rendered cell therefore
    carries BOTH the decoded number and the script source; reading
    cell text without stripping scripts yields
    "5.29 displayNumber(-48.0844,2);" and every row fails
    normalization for missing cash/basis. Strip scripts first —
    the document.write text node survives.
    """
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style"]):
        tag.decompose()
    return soup


_CAPTION_COMMODITIES = {
    "CORN": "Corn", "BEANS": "Soybeans", "SOYBEANS": "Soybeans",
    "WHEAT": "Wheat", "OATS": "Oats", "MILO": "Milo",
    "SORGHUM": "Sorghum", "BARLEY": "Barley", "CANOLA": "Canola",
    "FLAX": "Flax", "DURUM": "Durum", "SUNFLOWERS": "Sunflowers",
    "SPRING WHEAT": "Spring Wheat", "WINTER WHEAT": "Winter Wheat",
    "SOFT RED WINTER": "Soft Red Winter",
    "HARD RED WINTER": "Hard Red Winter",
    "WHEAT/SOFT RED WINTER": "Soft Red Winter",
    "WHEAT/HARD RED WINTER": "Hard Red Winter",
}


def _caption_commodity(tbl) -> str:
    """Commodity from the table's own <caption>, or ''.

    Classic DTN boards (Hoffman, Brubaker) put the commodity in
    <caption>CORN</caption> INSIDE the table. Searching previous
    strings instead finds the PREVIOUS table's caption, shifting
    every commodity by one section (soy rows labelled Corn, wheat
    labelled Soybeans — verified 2026-12-23). Caption wins.
    """
    caption = tbl.find("caption", recursive=False) or tbl.caption
    if caption is None:
        return ""
    label = " ".join(caption.get_text(" ", strip=True).upper().split())
    return _CAPTION_COMMODITIES.get(label, "")


def _parse_wide_location_table(tbl, company_name: str) -> pd.DataFrame | None:
    """Brubaker-style wide table: one Cash/Basis/Month group per town.

    Header row 0 names the towns (colspan), row 1 repeats
    "Cash Price | Basis | Futures Month" per town, data rows start
    with the delivery label. The generic parser coalesced the
    repeated columns and kept only the first town (2026-12-18).
    """
    trs = tbl.find_all("tr", recursive=False) or tbl.find_all("tr")
    if len(trs) < 3:
        return None
    def cells(tr):
        return [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"], recursive=False)]
    header = [c.lower() for c in cells(trs[1])]
    starts = [i for i, h in enumerate(header) if h == "cash price"]
    if len(starts) < 2:
        return None
    towns = [c for c in cells(trs[0]) if c]
    if len(towns) < len(starts):
        return None
    commodity = _caption_commodity(tbl)
    if not commodity:
        for text in tbl.find_all_previous(string=True):
            label = text.strip().upper()
            if label in ("CORN", "BEANS", "SOYBEANS", "WHEAT", "OATS"):
                commodity = {"BEANS": "Soybeans"}.get(label, label.title())
                break
    rows = []
    for tr in trs[2:]:
        data = cells(tr)
        if not data or not data[0]:
            continue
        # Header row has no delivery cell (12 cells) while data rows
        # lead with the delivery label (13 cells: delivery + 4 per
        # town incl. chart icon), so header starts shift by one in
        # data rows (Brubaker, verified 2026-12-23: without the
        # shift cash read the delivery label and all rows failed).
        shift = 1 if len(data) > len(header) else 0
        for town, start in zip(towns, starts):
            def at(offset, start=start):
                idx = start + shift + offset
                return data[idx] if idx < len(data) else ""
            cash = at(0)
            if not cash:
                continue
            rows.append({
                "Location": f"{company_name} - {town}",
                "Name": commodity,
                "Delivery": data[0],
                "Delivery End": data[0],
                "Futures Month": at(2),
                "Futures Price": "",
                "Change": "",
                "Basis": at(1),
                "Bushel Cash Price": cash,
                "MT Cash Price": (
                    str(round(float(cash.replace("$", "")) * _BU_PER_MT.get(commodity.lower(), 39.3683), 2))
                    if cash.replace("$", "").replace(".", "").replace("-", "").isdigit() else ""
                ),
            })
    return pd.DataFrame(rows) if rows else None


def _parse_cash_table(html: str, company_name: str) -> pd.DataFrame:
    """Extract all bid tables from rendered HTML and return a normalised DataFrame."""
    soup = _soup(html)
    tables = soup.find_all("table")
    if not tables:
        return pd.DataFrame()

    all_rows: list[pd.DataFrame] = []
    for tbl in tables:
        if tbl.find("table") is not None:
            continue  # outer wrapper; innermost tables carry the rows
        wide = _parse_wide_location_table(tbl, company_name)
        if wide is not None and not wide.empty:
            all_rows.append(wide)
            continue
        df = _read_bid_table(tbl)
        if df is None:
            continue
        # CIHedging widget: no commodity/location columns; the card
        # (cih-loc-card) text begins "<Location> <Commodity> Delivery
        # Futures Change Basis Bid ..." (verified 2026-12-16 elite/
        # sunrise/al-corn). Recover both from the card.
        # Classic DTN detail tables (Wilton, Hoffman, Brubaker):
        # commodity is a heading above the table, and delivery is
        # the unnamed first column (header row scanned by
        # _read_bid_table). Without this the rows had no Name and
        # failed normalization (2026-12-18 ingestion).
        if "Delivery" not in df.columns and len(df.columns):
            first = df.columns[0]
            if not isinstance(first, str) or not first.strip():
                df = df.rename(columns={first: "Delivery"})
        if "Name" not in df.columns or df["Name"].astype(str).str.strip().isin(["", "nan", "None"]).all():
            commodity = _caption_commodity(tbl)
            for text in ([] if commodity else tbl.find_all_previous(string=True)):
                label = " ".join(text.strip().upper().split())
                for known in ("SPRING WHEAT", "WINTER WHEAT", "SOFT RED WINTER",
                              "HARD RED WINTER", "SOYBEANS", "DURUM", "CORN",
                              "WHEAT", "OATS", "FLAX", "CANOLA", "SUNFLOWERS",
                              "BARLEY", "MILO", "SORGHUM"):
                    if label == known or label.startswith(known + " "):
                        commodity = known.title()
                        break
                if commodity:
                    break
                if len(label) > 60:
                    continue
            if commodity:
                df["Name"] = commodity
        card = tbl.find_parent(class_=lambda c: c and "cih-loc-card" in c)
        if card is not None and "Name" not in df.columns:
            text = card.get_text(" ", strip=True)
            head = text.split(" Delivery Futures")[0].strip()
            # commodity is the trailing known grain phrase
            for grain in ("Chicago Wheat", "HCP Corn", "Soybeans", "Corn", "Wheat", "Oats"):
                if head.lower().endswith(grain.lower()):
                    loc = head[: -len(grain)].strip()
                    df["Name"] = grain
                    if loc:
                        df["Sub-Location"] = loc.title() if loc.isupper() else loc
                    break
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
    # CIHedging widget prints Futures as "Mar 27 4.3925" (month + price
    # in one cell) and has no commodity column — split month/price.
    if "Futures Price" in combined.columns:
        def _split_fut(v):
            m = re.match(r"^([A-Za-z]{3,9}\s+\d{2,4})\s+([\d.]+)$", str(v).strip())
            return (m.group(1), m.group(2)) if m else ("", v)
        split = combined["Futures Price"].map(_split_fut)
        months = [a for a, _ in split]
        if any(months):
            empty_month = combined["Futures Month"].astype(str).str.strip().isin(["", "nan", "None"])
            combined.loc[empty_month, "Futures Month"] = [m for m, e in zip(months, empty_month) if e]
            combined["Futures Price"] = [b for _, b in split]
    for col in ("Futures Price", "Change"):
        if col in combined.columns:
            combined[col] = combined[col].map(_fractional_cents_to_dollars)

    if "Location" not in combined.columns:
        combined["Location"] = company_name
    if "Sub-Location" in combined.columns:
        sub = combined["Sub-Location"].astype(str).str.strip()
        # Keep company as Location; sub-location town appended for
        # display uniqueness where it differs from company.
        combined.loc[sub.ne("") & sub.ne("nan"), "Location"] = (
            company_name + " - " + sub[sub.ne("") & sub.ne("nan")]
        )
    # Keep the town when the widget carries a Location column
    # (groupBy LOCATION boards, e.g. Frontier Ag): "Company - Town".
    # Boards without one keep the bare company name, as before.
    if "Sub-Location" in combined.columns:
        def _location(row: pd.Series) -> str:
            sub = str(row.get("Sub-Location", "")).strip()
            if sub and sub.lower() not in ("nan", "none", company_name.lower()):
                return f"{company_name} - {sub}"
            existing = str(row.get("Location", "")).strip()
            return existing if existing and existing.lower() not in ("nan", "none") else company_name

        combined["Location"] = combined.apply(_location, axis=1)
    elif "Location" not in combined.columns:
        combined["Location"] = company_name
    else:
        # Wide-table rows already carry "Company - Town".
        blank = combined["Location"].astype(str).str.strip().isin(["", "nan", "None"])
        combined.loc[blank, "Location"] = company_name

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

        for attempt in range(2):
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=60_000)
                break
            except PWTimeout:
                break
            except Exception:
                # Classic DTN hosts intermittently reset connections
                # (2026-12-18 probe); one retry before giving up.
                if attempt == 1:
                    raise
                page.wait_for_timeout(5_000)

        # Wait for the DTN widget to render — it injects into a #target div
        # or any div containing a table with bid data
        try:
            page.wait_for_selector("table", timeout=30_000)
        except PWTimeout:
            print(f"[US-DTN WARN] {company_name}: table did not appear after waiting")
        # Classic DTN boards fill cash/basis ~10s after layout tables
        # appear (2026-12-18 probe); wait for the header text, then
        # give pending renders a moment to settle.
        try:
            page.wait_for_function(
                "() => document.body && /cash price/i.test(document.body.innerText)",
                timeout=25_000,
            )
        except PWTimeout:
            pass
        # CIHedging widgets (Al-Corn) lazy-load below the fold.
        try:
            page.mouse.wheel(0, 1600)
        except Exception:
            pass
        page.wait_for_timeout(5_000)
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
    "green_plains": ("Green Plains", "https://gpreinc.com/corn-bids/"),
    "kanza_coop": ("Kanza Coop", "https://www.kanzacoop.com/services/grain/cash-bids"),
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
    # Shortlist boards batch (2026-12-17).
    "centerra": ("Centerra Co-op", "https://www.centerracoop.com/cash-bids"),
    "zeeland": ("Zeeland Farm Services", "https://www.zfsinc.com/grain-bids/"),
    # Overnight batch 2026-12-17. Frontier Ag (KS): modern DTN
    # content-packages widget (cash-bids-table-widget-1.3.5.js,
    # groupBy LOCATION, default Goodland) at /grain/cash-bids —
    # same family as FCS/Country Visions. NOT Frontier Coop above.
    "frontier_ag": ("Frontier Ag", "https://frontieraginc.com/grain/cash-bids"),
    # Ray Carroll (MO): classic DTN index.cfm iframes on the
    # homepage (show=87, combined_table_by_location, one iframe per
    # commodity: corn/Soybeans/Wheat SRW/milo) — fetch_ray_carroll
    # renders the homepage and parses each frame.
    "ray_carroll": ("Ray Carroll", "https://www.ray-carroll.com"),
    # Cardinal Ethanol: CIH CashBidTable widget pages, one per
    # plant — fetch_cardinal_ethanol renders both.
    "cardinal_ethanol": ("Cardinal Ethanol", "https://www.cardinalethanol.com/ucbids/"),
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

CARDINAL_PAGES: tuple[tuple[str, str], ...] = (
    ("Union City", "https://www.cardinalethanol.com/ucbids/"),
    ("Colwich", "https://www.cardinalethanol.com/ccbids/"),
)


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


def _parse_cfs_html(html: str, location: str) -> pd.DataFrame:
    """Parse one rendered CFS location view.

    CFS (Central Farm Service, Minnesota) embeds the DTN cash-bid
    details widget (DtnCashbidDetailsScript.js) behind a location
    select; the static page's only table is a futures-quotes table
    (Symbol/Last/Open/...), which must never be read as bids. Only
    tables carrying both a cash-price and a basis column qualify.
    Rows keep the select's published location label — the generic
    parser collapses Location to the company name, losing the town.
    """
    soup = _soup(html)
    frames: list[pd.DataFrame] = []
    for tbl in soup.find_all("table"):
        if tbl.find("table") is not None:
            continue  # outer wrapper; innermost tables carry the rows
        try:
            df = pd.read_html(StringIO(str(tbl)), flavor="lxml")[0]
        except Exception:
            continue
        if df.empty or len(df.columns) < 3:
            continue
        df = _normalize_columns(df.dropna(how="all").reset_index(drop=True))
        if "Bushel Cash Price" not in df.columns or "Basis" not in df.columns:
            continue
        if "Name" not in df.columns and "Delivery" not in df.columns:
            continue
        # Commodity may be a heading above the table instead of a
        # column (CFS: a one-cell "CORN" / "BEANS" table precedes
        # each Del/Cash/Month/Basis/Chg/Cbot table).
        if "Name" not in df.columns:
            commodity = ""
            for text in tbl.find_all_previous(string=True):
                label = text.strip().upper()
                if label in ("CORN", "BEANS", "SOYBEANS", "WHEAT", "OATS"):
                    commodity = {"BEANS": "Soybeans"}.get(label, label.title())
                    break
            if not commodity:
                heading = tbl.find_previous(
                    lambda t: t.name in ("h1", "h2", "h3", "h4", "strong", "b")
                    and t.get_text(strip=True)
                )
                commodity = heading.get_text(" ", strip=True) if heading else ""
            df["Name"] = commodity
        for col in ("Delivery", "Delivery End", "Futures Month",
                    "Futures Price", "Change"):
            if col not in df.columns:
                df[col] = ""
        empty_end = df["Delivery End"].astype(str).str.strip().isin(
            ["", "nan", "None"]
        )
        df.loc[empty_end, "Delivery End"] = df.loc[empty_end, "Delivery"]
        for col in ("Futures Price", "Change"):
            df[col] = df[col].map(_fractional_cents_to_dollars)
        cash = pd.to_numeric(
            df["Bushel Cash Price"].astype(str).str.replace("$", "", regex=False),
            errors="coerce",
        )
        df = df[cash.notna()].copy()
        if df.empty:
            continue
        df["Location"] = location
        if "MT Cash Price" not in df.columns:
            df["MT Cash Price"] = [
                str(round(float(c) * _BU_PER_MT.get(str(n).lower(), 39.3683), 2))
                for c, n in zip(cash[cash.notna()], df["Name"])
            ]
        frames.append(df[[
            "Location", "Name", "Delivery", "Delivery End",
            "Futures Month", "Futures Price", "Change", "Basis",
            "Bushel Cash Price", "MT Cash Price",
        ]])
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def fetch_cfs(playwright=None) -> pd.DataFrame:
    """Fetch CFS (Central Farm Service, MN) bids per location.

    Real Playwright render (registry mode "playwright", 180s): the
    details widget fills via the page's own same-site script/cookie
    flow in the browser — no widget endpoint is called server-side.
    Iterates the location select (17 published locations verified
    2026-12-17: Randolph ... Northfield) and parses each view.
    Without a browser it returns empty honestly.
    """
    name, url = US_DTN_SITES["cfs"]
    if playwright is None:
        print("[CFS WARN] no browser render available, returning no rows")
        return pd.DataFrame()
    try:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(user_agent=_HEADERS_UA)
        page = context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        except PWTimeout:
            pass
        select = "select[id^='dtnCashbidDetailLocation']"
        try:
            page.wait_for_selector(select, timeout=30_000)
        except PWTimeout:
            print("[CFS WARN] location select never appeared")
            context.close(); browser.close()
            return pd.DataFrame()
        labels = page.eval_on_selector_all(
            f"{select} option",
            "els => els.map(e => (e.textContent || '').trim()).filter(Boolean)",
        )
        frames: list[pd.DataFrame] = []
        previous_text = ""
        for label in labels:
            try:
                page.select_option(select, label=label)
            except Exception as exc:
                print(f"[CFS WARN] {label}: select failed: {exc}")
                continue
            # Wait until a cash+basis table with numeric cash appears
            # and differs from the previous location's view.
            deadline = time.time() + 20
            df = pd.DataFrame()
            while time.time() < deadline:
                page.wait_for_timeout(1_000)
                html = page.content()
                df = _parse_cfs_html(html, label)
                text = (
                    df.astype(str).to_csv(index=False) if not df.empty else ""
                )
                if not df.empty and text != previous_text:
                    previous_text = text
                    break
            if df.empty:
                print(f"[CFS WARN] {label}: no bid rows parsed")
                continue
            print(f"[CFS OK] {label}: {len(df)} rows")
            frames.append(df)
        context.close(); browser.close()
        if not frames:
            print("[CFS WARN] no locations parsed")
            return pd.DataFrame()
        combined = pd.concat(frames, ignore_index=True).drop_duplicates()
        print(f"[CFS OK] {len(combined)} rows, {combined['Location'].nunique()} locations")
        return combined
    except Exception as exc:
        print(f"[CFS ERR] {exc}")
        return pd.DataFrame()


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


def _parse_country_visions_html(html: str, fallback_company: str | None = None) -> pd.DataFrame:
    """Parse a rendered Country Visions grain page — one table per location.

    The widget's table shape is identical to FCS (Commodity /
    Delivery Label / Cash Price / Basis / Symbol / Futures Price /
    Change), but the generic parser would collapse all 10 locations
    into one, so each table keeps its own location. Commodity labels
    are kept as published (incl. "Corn-Dry Corn Only").
    """
    soup = _soup(html)
    rows: list[dict] = []
    for table in soup.find_all("table"):
        trs = table.find_all("tr")
        if not trs:
            continue
        header = [c.get_text(" ", strip=True).lower() for c in trs[0].find_all(["th", "td"])]
        if "commodity" not in header or "delivery label" not in header:
            continue
        location = _table_location(table) or fallback_company or US_DTN_SITES["country_visions"][0]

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
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)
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



def fetch_green_plains(playwright=None) -> pd.DataFrame:
    """Green Plains modern DTN widget needs a location selection.

    Verified 2026-12-16: default "All Locations" leaves
    #dtn_cashBids_container empty; selecting a plant (Central City
    etc.) renders its table. Loop every location option and parse
    each rendered table, tagging rows with the plant name.
    """
    name, url = US_DTN_SITES["green_plains"]
    if playwright is None:
        return fetch_us_dtn(url, name, None)
    frames = []
    try:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(user_agent=_HEADERS_UA)
        page = context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        except PWTimeout:
            pass
        page.wait_for_timeout(5_000)
        try:
            page.get_by_role("button", name="Accept").first.click(timeout=3_000)
        except Exception:
            pass
        options = page.eval_on_selector_all(
            "#bidsLocationSelect option", "els => els.map(e => e.textContent.trim())"
        )
        for idx, loc in enumerate(options):
            if idx == 0 or not loc:
                continue
            try:
                page.select_option("#bidsLocationSelect", index=idx)
                page.wait_for_selector("#dtn_cashBids_container table", timeout=30_000)
                page.wait_for_timeout(2_000)
            except Exception:
                continue
            df = _parse_cash_table(page.content(), name)
            if not df.empty:
                df["Location"] = f"{name} - {loc}"
                frames.append(df)
        context.close(); browser.close()
    except Exception as e:
        print(f"[US-DTN ERR] {name}: {e}")
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True).drop_duplicates()
    print(f"[US-DTN OK] {name}: {len(out)} rows")
    return out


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


def _dismiss_cookie_banner(page) -> bool:
    """Dismiss a cookie-consent banner if one is showing.

    Zeeland's CIHedging widget scripts are consent-gated
    (data-osano="ESSENTIAL"): in production headless renders the
    widget table never appeared (2026-12-20 ingestion, 3 attempts),
    while a real browser showed the banner over a rendered board
    (2026-12-21 check). Rejecting non-essential cookies releases
    the essential widget scripts without accepting tracking.
    """
    for label in ("Reject All", "Reject all", "Accept All", "Accept all", "Accept"):
        try:
            button = page.get_by_role("button", name=label).first
            if button.is_visible(timeout=1_500):
                button.click(timeout=3_000)
                page.wait_for_timeout(2_000)
                return True
        except Exception:
            continue
    return False


def _fetch_rendered_dtn(key: str, selector: str, parser, playwright) -> pd.DataFrame:
    name, url = US_DTN_SITES[key]
    if playwright is None:
        print(f"[US-DTN WARN] {name}: no browser render available — DTN widget is JS-rendered, returning no rows")
        return pd.DataFrame()
    try:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(user_agent=_HEADERS_UA)
        page = context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        except PWTimeout:
            pass
        page.wait_for_timeout(3_000)
        _dismiss_cookie_banner(page)
        try:
            page.wait_for_selector(selector, timeout=45_000)
        except PWTimeout:
            # Banner may have appeared late, or the widget needed
            # the consent decision before it could load at all.
            if _dismiss_cookie_banner(page):
                try:
                    page.wait_for_selector(selector, timeout=45_000)
                except PWTimeout:
                    print(f"[US-DTN WARN] {name}: widget table did not appear after waiting")
            else:
                print(f"[US-DTN WARN] {name}: widget table did not appear after waiting")
        # CIHedging widgets (Zeeland) lazy-load below the fold; the
        # generic "table" selector matches layout tables long before
        # the widget renders, so scroll and give it time.
        try:
            page.mouse.wheel(0, 1600)
        except Exception:
            pass
        page.wait_for_timeout(15_000)
        html = page.content()
        context.close(); browser.close()
        df = parser(html)
        if df.empty:
            print(f"[US-DTN WARN] {name}: no bid table found in rendered page")
            return pd.DataFrame()
        print(f"[US-DTN OK] {name}: {len(df)} rows")
        return df
    except Exception as e:
        print(f"[US-DTN ERR] {name}: {e}")
        return pd.DataFrame()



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
    soup = _soup(html)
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
            if not name and cells:
                # Classic DTN town tables put the commodity in the
                # first cell ("#2 Y Corn" rows); the header cell is
                # blank or the town name (Heart of Missouri:
                # "Boonville | Delivery | Cash | Basis").
                name = cells[0]
            # Classic DTN rows fold delivery into the name cell
            # ("#2 Y Corn new crop 2026"); keep as published when no
            # delivery column value exists.
            cash = _as_float(at(i_cash))
            if cash is None or not name:
                continue
            location = at(i_location) or heading or (
                header[0].title() if header and header[0] and i_name is None else company_name
            )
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


_GATEWAY_ROW_RE = re.compile(
    r"(?P<delivery>(?:January|February|March|April|May|June|July|August|"
    r"September|October|November|December|Harvest)\s+\d{4})\s+"
    r"(?P<cash>\d+\.\d+)\s+(?P<basis>-?\d+\.\d+)\s+"
    r"(?P<futures>\d+\.\d+)\s+(?P<change>-?\d+\.\d+)\s+"
    r"(?P<symbol>@?[A-Z]{2,3}\d{2})"
)


def _parse_gateway_chakra_html(html: str, company_name: str) -> pd.DataFrame:
    """Gateway FS Bushel front-end (2026-12-18 probe): Chakra cards,
    no <table>. Card header is the town; inside, commodity sections
    headed "Delivery Bid Basis Futures Change Futures Month" with
    rows "December 2026 4.20 -0.21 4.4125 -0.0025 ZCH27"."""
    soup = _soup(html)
    rows: list[dict] = []
    for card in soup.select(".chakra-card"):
        header = card.select_one(".chakra-card__header")
        location = header.get_text(" ", strip=True) if header else company_name
        text = card.get_text(" ", strip=True)
        # commodity sections: split on the column header
        parts = re.split(r"Delivery\s+Bid\s+Basis\s+Futures\s+Change\s+Futures\s+Month", text)
        for i in range(1, len(parts)):
            before = parts[i - 1]
            commodity = ""
            for label in ("Corn", "Soybeans", "Wheat", "Oats", "Milo", "Sorghum"):
                if before.rstrip().endswith(label) or f" {label} " in before[-40:]:
                    commodity = label
            if not commodity:
                continue
            for m in _GATEWAY_ROW_RE.finditer(parts[i]):
                cash = float(m.group("cash"))
                rows.append({
                    "Location": location,
                    "Name": commodity,
                    "Delivery": m.group("delivery"),
                    "Delivery End": m.group("delivery"),
                    "Futures Month": m.group("symbol"),
                    "Futures Price": float(m.group("futures")),
                    "Change": float(m.group("change")),
                    "Basis": float(m.group("basis")),
                    "Bushel Cash Price": cash,
                    "MT Cash Price": round(cash * _BU_PER_MT.get(commodity.lower(), 39.3683), 2),
                })
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).drop_duplicates().reset_index(drop=True)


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
        for _ in range(4):
            try:
                page.mouse.wheel(0, 1200)
            except Exception:
                break
            page.wait_for_timeout(1_200)
        page.wait_for_timeout(10_000)
        html = page.content()
        context.close()
        browser.close()
        df = _parse_location_tables_html(html, name)
        if df.empty:
            df = _parse_gateway_chakra_html(html, name)
        if df.empty:
            print(f"[US-DTN WARN] {name}: no bid table found in rendered page")
            return pd.DataFrame()
        print(f"[US-DTN OK] {name}: {len(df)} rows")
        return df
    except Exception as e:
        print(f"[US-DTN ERR] {name}: {e}")
        return pd.DataFrame()


def fetch_centerra(playwright=None) -> pd.DataFrame:
    """Fetch Centerra Co-op via Playwright render of modern DTN widget.

    Static page verified 2026-12-17: content-services cash-bids
    widget grouped by location in #bids-container, fields Delivery
    Label / Cash Price / Basis / Symbol / Futures Price / Change —
    same rendered shape as Country Visions, so per-location parser
    is reused. First production render proves row count.
    """
    return _fetch_rendered_dtn(
        "centerra", "#bids-container table",
        lambda html: _parse_country_visions_html(html, "Centerra Co-op"),
        playwright,
    )


def _parse_zeeland_html(html: str) -> pd.DataFrame:
    """Parse rendered Zeeland CIHedging CashBidTable widgets.

    Two widgets (Zeeland + Ithaca) render tables headed
    Delivery | Futures | Change | Basis | Bid, with location and
    commodity in preceding headings. Futures cell carries contract
    label plus quote (e.g. "Jan 27 12.6725" or tick notation).
    """
    soup = _soup(html)
    rows: list[dict] = []
    for table in soup.find_all("table"):
        trs = table.find_all("tr")
        if not trs:
            continue
        header = [c.get_text(" ", strip=True).lower() for c in trs[0].find_all(["th", "td"])]
        if not ("delivery" in header and "basis" in header and ("bid" in header or "cash price" in header)):
            continue
        headings = [
            h.get_text(" ", strip=True)
            for h in table.find_all_previous(["h1", "h2", "h3", "h4"], limit=4)
        ]
        heading_text = " ".join(headings)
        # Nearest widget container id / heading decides town.
        container = table.find_parent(id=re.compile(r"target-"))
        container_id = container.get("id", "") if container else ""
        if "145690" in container_id or "ithaca" in heading_text.lower():
            location = "Ithaca"
        else:
            location = "Zeeland"
        # Nearest heading first: joining the last four headings and
        # checking soybean before corn mislabels a corn table that
        # follows a soybean heading (section-inheritance lesson).
        commodity = "Unknown"
        for heading in headings:
            for word, label in (("soybean", "Soybeans"), ("corn", "Corn"), ("wheat", "Wheat")):
                if word in heading.lower():
                    commodity = label
                    break
            if commodity != "Unknown":
                break
        def col(*names):
            for n in names:
                if n in header:
                    return header.index(n)
            return None
        i_delivery, i_futures, i_change, i_basis, i_cash = col("delivery"), col("futures", "futures price"), col("change"), col("basis"), col("bid", "cash price")
        for tr in trs[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            def at(idx):
                return cells[idx] if idx is not None and idx < len(cells) else ""
            delivery = at(i_delivery)
            if not delivery:
                continue
            futures_raw = at(i_futures)
            futures_month = ""
            futures_price = _fractional_cents_to_dollars(futures_raw)
            m = re.match(r"^([A-Za-z]{3,9}\.?\s+\d{2,4})\s+(.+)$", futures_raw)
            if m:
                futures_month = m.group(1)
                futures_price = _fractional_cents_to_dollars(m.group(2))
            cash_raw = at(i_cash).replace("$", "").strip()
            basis_raw = at(i_basis).replace("$", "").strip()
            try:
                cash = float(cash_raw) if cash_raw else None
            except ValueError:
                cash = None
            try:
                basis = float(basis_raw) if basis_raw else None
            except ValueError:
                basis = None
            if cash is None and basis is None:
                continue
            rows.append({
                "Location": location,
                "Name": commodity,
                "Delivery": delivery,
                "Delivery End": delivery,
                "Futures Month": futures_month,
                "Futures Price": futures_price if futures_price is not None else "",
                "Change": _fractional_cents_to_dollars(at(i_change)) if at(i_change) else "",
                "Basis": basis if basis is not None else "",
                "Bushel Cash Price": cash if cash is not None else "",
                "MT Cash Price": round(cash * _BU_PER_MT.get(commodity.lower(), 39.3683), 2) if cash is not None else "",
            })
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)[["Location", "Name", "Delivery", "Delivery End", "Futures Month", "Futures Price", "Change", "Basis", "Bushel Cash Price", "MT Cash Price"]]


def fetch_zeeland(playwright=None) -> pd.DataFrame:
    """Fetch Zeeland Farm Services via Playwright render.

    Static page verified 2026-12-17: two CIHedging CashBidWidget
    embeds (Zeeland + Ithaca), no static rows. First production
    render proves row count.
    """
    return _fetch_rendered_dtn("zeeland", "table", _parse_zeeland_html, playwright)
def fetch_frontier_ag(playwright=None) -> pd.DataFrame:
    """Fetch Frontier Ag (Kansas) via the generic DTN collector.

    Modern DTN content-packages cash-bids widget at
    frontieraginc.com/grain/cash-bids (groupBy LOCATION, verified in
    page HTML 2026-12-17) — same family as FCS/Country Visions.
    Distinct from ``frontier_coop`` (Frontier Cooperative, StoneX).
    """
    name, url = US_DTN_SITES["frontier_ag"]
    return fetch_us_dtn(url, name, playwright)


def _render_page_html(playwright, url: str, wait_ms: int = 12_000) -> str:
    """Render one page and return its HTML ('' on failure)."""
    browser = playwright.chromium.launch(headless=True)
    try:
        context = browser.new_context(user_agent=_HEADERS_UA)
        page = context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        except PWTimeout:
            pass
        try:
            page.wait_for_selector("table", timeout=45_000)
        except PWTimeout:
            pass
        page.wait_for_timeout(wait_ms)
        return page.content()
    finally:
        browser.close()


def fetch_cardinal_ethanol(playwright=None) -> pd.DataFrame:
    """Fetch Cardinal Ethanol bids from both plant pages.

    Union City, IN (/ucbids/, CIH companyID 25755, corn+soybeans)
    and Colwich, KS (/ccbids/, companyID 165345, corn) each embed
    the CIH CashBidTable widget (verified in page HTML 2026-12-17).
    Rows keep the widget's own location column when it has one;
    otherwise the plant town names the location. No browser ->
    empty honestly.
    """
    name, _url = US_DTN_SITES["cardinal_ethanol"]
    if playwright is None:
        print(f"[US-DTN WARN] {name}: no browser render available — returning no rows")
        return pd.DataFrame()
    frames: list[pd.DataFrame] = []
    for town, url in CARDINAL_PAGES:
        try:
            html = _render_page_html(playwright, url)
        except Exception as e:
            print(f"[US-DTN ERR] {name} {town}: {e}")
            continue
        df = _parse_cash_table(html, name)
        if df.empty:
            print(f"[US-DTN WARN] {name} {town}: no bid table found")
            continue
        bare = df["Location"].astype(str).str.strip() == name
        df.loc[bare, "Location"] = f"{name} - {town}"
        frames.append(df)
    if not frames:
        return pd.DataFrame()
    combined = pd.concat(frames, ignore_index=True)
    print(f"[US-DTN OK] {name}: {len(combined)} rows")
    return combined


def fetch_ray_carroll(playwright=None) -> pd.DataFrame:
    """Fetch Ray Carroll bids from its homepage DTN iframes.

    The homepage embeds one classic-DTN iframe per commodity
    (index.cfm?show=87&layout=combined_table_by_location&commodity=
    corn/Soybeans/Wheat, SRW/milo; verified in page HTML
    2026-12-17). Each frame is parsed with the generic table
    parser; a frame whose rows carry no commodity name gets the
    commodity from its own iframe URL. No browser -> empty.
    """
    name, url = US_DTN_SITES["ray_carroll"]
    if playwright is None:
        print(f"[US-DTN WARN] {name}: no browser render available — returning no rows")
        return pd.DataFrame()
    from urllib.parse import parse_qs, urlparse

    frames: list[pd.DataFrame] = []
    browser = playwright.chromium.launch(headless=True)
    try:
        context = browser.new_context(user_agent=_HEADERS_UA)
        page = context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        except PWTimeout:
            pass
        page.wait_for_timeout(15_000)
        for frame in page.frames:
            if "combined_table_by_location" not in frame.url:
                continue
            try:
                html = frame.content()
            except Exception:
                continue
            df = _parse_cash_table(html, name)
            if df.empty:
                continue
            commodity = parse_qs(urlparse(frame.url).query).get("commodity", [""])[0]
            if commodity:
                blank = df["Name"].astype(str).str.strip().isin(["", "nan", "None"])
                df.loc[blank, "Name"] = commodity
            frames.append(df)
    except Exception as e:
        print(f"[US-DTN ERR] {name}: {e}")
        return pd.DataFrame()
    finally:
        browser.close()
    if not frames:
        print(f"[US-DTN WARN] {name}: no DTN iframe tables found")
        return pd.DataFrame()
    combined = pd.concat(frames, ignore_index=True)
    print(f"[US-DTN OK] {name}: {len(combined)} rows")
    return combined
def fetch_gateway_fs(playwright=None) -> pd.DataFrame:
    """Fetch Gateway FS via a Playwright render of its FS cash-bids page."""
    return _fetch_location_tables("gateway_fs", playwright)


def fetch_heart_of_missouri_mfa(playwright=None) -> pd.DataFrame:
    """Fetch Heart of Missouri MFA via a Playwright render (DTN classic)."""
    return _fetch_location_tables("heart_of_missouri_mfa", playwright)
