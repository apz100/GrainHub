"""
Bunge cash bid scraper.

Loads each location page and extracts the main cash-bids table.
Uses networkidle + extra wait to allow JS-rendered tables to populate.

Dec 29, 2026 investigation (why ``bunge`` is disabled in config.toml):
the four Canadian location URLs below are dead — altona-mb /
harrowby-mb / morden-mb now 301 to the generic /locations/ index
(no bids) and hamilton-on is 404. Bunge Canada's own bids are
account-only (myBunge; the Moose Jaw terminal is covered separately
by bunge_moose_jaw_source.py via SaskAgToday republication).
``fetch_bunge_all`` is therefore left as-is and the source stays
disabled.

Decatur, AL is different: its location page is live and carries a
real public bids table, but in the current bungeag.com template —
one ``div.tab-pane`` per commodity, headers Delivery Period /
Symbol / Futures / Basis / Cash, NO Name column and "Cash" instead
of "Cash Price" — so the generic table path
(``extract_table_to_df`` + ``drop_spacer_rows``, which requires a
Name and a Cash Price) drops every Decatur row. Decatur is served
by the dedicated ``fetch_bunge_decatur`` adapter below
(registry key ``bunge_decatur``, US/USD by the country rule).
"""

from __future__ import annotations

import re
from typing import Dict, List

import pandas as pd
from bs4 import BeautifulSoup
from playwright.sync_api import TimeoutError as PWTimeout

from processing import add_mt_cash_price, extract_table_to_df, pick_cash_table_html

# Map location URL -> friendly label
BUNGE_LOCATIONS: Dict[str, str] = {
    "https://www.bungeag.com/locations/altona-mb/":   "Bunge - Altona MB",
    "https://www.bungeag.com/locations/hamilton-on/": "Bunge - Hamilton ON",
    "https://www.bungeag.com/locations/harrowby-mb/": "Bunge - Harrowby MB",
    "https://www.bungeag.com/locations/morden-mb/":   "Bunge - Morden MB",
}

BUNGE_DECATUR_URL = "https://www.bungeag.com/locations/decatur-al/"
BUNGE_DECATUR_LABEL = "Bunge - Decatur AL"

# Futures month codes used in Bunge's Symbol column (e.g. "@SF27" =
# Soybeans, Jan 2027). Standard exchange month letters.
_FUTURES_MONTH_CODES = {
    "F": "Jan", "G": "Feb", "H": "Mar", "J": "Apr", "K": "May",
    "M": "Jun", "N": "Jul", "Q": "Aug", "U": "Sep", "V": "Oct",
    "X": "Nov", "Z": "Dec",
}
_SYMBOL_RE = re.compile(r"^@?[A-Z]{1,3}([FGHJKMNQUVXZ])(\d{2})$")


def _futures_month_from_symbol(symbol: str) -> str:
    """Decode a Bunge Symbol like '@SF27' to 'Jan 2027'.

    Returns '' when the symbol does not match the published code
    shape — the month is decoded from the page, never invented.
    """
    m = _SYMBOL_RE.match((symbol or "").strip().upper())
    if not m:
        return ""
    return f"{_FUTURES_MONTH_CODES[m.group(1)]} 20{m.group(2)}"


def _parse_decatur_html(html: str) -> pd.DataFrame:
    """Parse the Decatur, AL tabbed bids tables.

    One ``div.tab-pane`` per commodity; the pane's commodity comes
    from its ``h3.commodity-title`` (falling back to the pane id).
    The Soybean Meal pane is skipped: its cash price is $/ton,
    not $/bu, so it does not fit the per-bushel bid shape.
    """
    soup = BeautifulSoup(html, "lxml")
    rows: List[Dict[str, str]] = []
    for pane in soup.select("div.tab-pane"):
        title_el = pane.select_one("h3.commodity-title")
        commodity = (
            title_el.get_text(" ", strip=True) if title_el else ""
        ) or (pane.get("id") or "").replace("-", " ").title()
        if not commodity:
            continue
        if "meal" in commodity.lower():
            print(f"[BUNGE SKIP] Decatur AL: {commodity} pane skipped ($/ton, not $/bu)")
            continue
        table = pane.find("table")
        if table is None:
            continue
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all("td")]
            if len(cells) < 5:
                continue  # header rows use <th>; short rows are spacers
            delivery, symbol, futures, basis, cash = cells[:5]
            if not delivery or not cash:
                continue
            rows.append(
                {
                    "Location": BUNGE_DECATUR_LABEL,
                    "Name": commodity,
                    "Delivery": delivery,
                    "Futures Month": _futures_month_from_symbol(symbol),
                    "Futures Price": futures,
                    "Basis": basis,
                    "Cash Price": cash,
                }
            )
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    df = add_mt_cash_price(df)
    return df


def fetch_bunge_decatur(playwright) -> pd.DataFrame:
    """
    Render the Bunge Decatur, AL location page with Playwright and
    parse its tabbed bids tables (see _parse_decatur_html).
    Verified live 2026-12-29: Soybeans DEC, symbol @SF27, futures
    12.6375, basis +0.7500, cash 13.3875 USD/bu.
    """
    browser = playwright.chromium.launch(headless=True)
    context = browser.new_context(
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/123.0.0.0 Safari/537.36"
        )
    )
    page = context.new_page()
    try:
        page.goto(BUNGE_DECATUR_URL, wait_until="networkidle", timeout=60_000)
        page.wait_for_timeout(5_000)
        try:
            page.wait_for_selector("div.tab-pane table", timeout=10_000)
        except PWTimeout:
            pass
        df = _parse_decatur_html(page.content())
        if df is not None and not df.empty:
            print(f"[BUNGE OK] {BUNGE_DECATUR_LABEL}: {len(df)} rows")
            return df
        print(f"[BUNGE WARN] {BUNGE_DECATUR_LABEL}: no bids rows parsed")
        return pd.DataFrame()
    except Exception as e:
        print(f"[BUNGE ERR] {BUNGE_DECATUR_LABEL}: {e}")
        return pd.DataFrame()
    finally:
        context.close()
        browser.close()

# Minimum number of columns a table must have to be considered a bid table
_MIN_COLS = 3

# Keywords that must appear somewhere in a table's headers/cells to qualify
_BID_KEYWORDS = {"basis", "cash", "price", "delivery", "futures", "bushel", "tonne"}


def _score_table(soup_tbl) -> int:
    """Score a BeautifulSoup <table> by how many bid-related keywords it contains."""
    text = soup_tbl.get_text(" ", strip=True).lower()
    return sum(1 for kw in _BID_KEYWORDS if kw in text)


def _best_table_html(html: str) -> str | None:
    """Return the outerHTML of the most bid-like table, or None."""
    soup = BeautifulSoup(html, "lxml")
    tables = soup.find_all("table")
    if not tables:
        return None

    # First try the scored picker from processing.py
    scored = pick_cash_table_html(html)
    if scored:
        return scored

    # Fallback: pick the table with the most bid-related keywords and enough columns
    best = None
    best_score = 0
    for tbl in tables:
        rows = tbl.find_all("tr")
        if not rows:
            continue
        max_cols = max(len(r.find_all(["td", "th"])) for r in rows)
        if max_cols < _MIN_COLS:
            continue
        sc = _score_table(tbl)
        if sc > best_score:
            best_score = sc
            best = tbl

    return str(best) if best and best_score > 0 else None


def _parse_html(html: str, location_name: str) -> pd.DataFrame:
    tbl_html = _best_table_html(html)
    if not tbl_html:
        return pd.DataFrame()
    df = extract_table_to_df(tbl_html)
    if df.empty:
        return pd.DataFrame()
    df.insert(0, "Location", location_name)
    df = add_mt_cash_price(df)
    return df


def fetch_bunge_all(playwright) -> pd.DataFrame:
    """
    Render each Bunge location page with Playwright and parse the bids table.
    Uses networkidle + extra wait to handle JS-rendered cash bid widgets.
    """
    all_rows: List[pd.DataFrame] = []
    browser = playwright.chromium.launch(headless=True)
    context = browser.new_context(
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/123.0.0.0 Safari/537.36"
        )
    )
    page = context.new_page()

    for url, label in BUNGE_LOCATIONS.items():
        try:
            # networkidle ensures the JS bid widget has fired its requests
            page.goto(url, wait_until="networkidle", timeout=60_000)

            # Give any post-load JS (iframes, lazy widgets) time to render
            page.wait_for_timeout(5_000)

            # Try main page first
            try:
                page.wait_for_selector("table", timeout=10_000)
                html = page.content()
                df = _parse_html(html, label)
                if df is not None and not df.empty:
                    all_rows.append(df)
                    print(f"[BUNGE OK] {label}: {len(df)} rows")
                    continue
            except PWTimeout:
                pass

            # Try iframes (some Bunge pages embed the bid widget in an iframe)
            found = False
            for fr in page.frames:
                if fr == page.main_frame:
                    continue
                try:
                    fr.wait_for_selector("table", timeout=8_000)
                    html = fr.content()
                    df = _parse_html(html, label)
                    if df is not None and not df.empty:
                        all_rows.append(df)
                        print(f"[BUNGE OK] {label}: {len(df)} rows (iframe)")
                        found = True
                        break
                except PWTimeout:
                    continue

            if not found:
                # Last attempt: dump full page source and try parsing anyway
                html = page.content()
                df = _parse_html(html, label)
                if df is not None and not df.empty:
                    all_rows.append(df)
                    print(f"[BUNGE OK] {label}: {len(df)} rows (full-page fallback)")
                else:
                    print(f"[BUNGE WARN] {label}: no rendered bids table found")

        except Exception as e:
            print(f"[BUNGE ERR] {label}: {e}")

    context.close()
    browser.close()

    if not all_rows:
        return pd.DataFrame()
    return pd.concat(all_rows, ignore_index=True)
