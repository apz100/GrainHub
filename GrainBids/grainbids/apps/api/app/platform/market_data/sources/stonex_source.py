"""StoneX cash-bid board collector (Ag Valley / Central United / Frontier).

All three co-ops publish public StoneX boards (verified 2026-12-17):

- Ag Valley Co-op (NE/KS, ~14 grain locations): agvalley.com/cash-bids/
  embeds the StoneX component iframe
  (stonehedge.stonex.com/component/bids, cols=date,month,price,basis,
  cash,change, hideRows=true) with "Data provided by StoneX. All prices
  delayed 10 minutes."
- Central United Cooperative (MN; CRC + UFC merged): homepage Cash Bids
  section is the same StoneX component iframe with a location dropdown
  ("Scroll to view all or choose a location"). Plain GETs are
  Cloudflare-403 from some networks, so this needs the browser render.
- Frontier Cooperative (NE, 60+ locations): frontiercooperative.com/
  grain/cash-bids carries the StoneX cash-bid widget
  (StonexCashbidScript.js) with location/commodity dropdowns; rows load
  via the site's own AJAX endpoints after render.

The boards are JS-rendered, so collection is a Playwright render
(registry mode "playwright", 180s — same pattern as FCS / Country
Visions). The parser walks every table in the rendered page AND its
frames (the StoneX component lives in an iframe), maps header variants
to the standard columns, and takes location/commodity from table
columns when present, else from the nearest preceding heading or the
selected dropdown option. When a location dropdown offers many
locations and the initial render shows only one, each option is
selected in turn and the tables re-parsed (deduped), so per-location
rows are kept rather than collapsed.

Money values are dollars per bushel as published (cash 4.08, basis
-0.31); tick-notation futures/change ("460'2") are converted to
dollars. No currency label on the boards; all locations are US, so
USD by the country rule. Called with no browser, returns empty
honestly.
"""

from __future__ import annotations

import re

import pandas as pd
from bs4 import BeautifulSoup
from playwright.sync_api import TimeoutError as PWTimeout

_HEADERS_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
)

STONEX_SITES: dict[str, tuple[str, str]] = {
    "ag_valley": ("Ag Valley Co-op", "https://agvalley.com/cash-bids/"),
    "central_united": ("Central United Cooperative", "https://www.centralunitedcoop.com"),
    "frontier_coop": (
        "Frontier Cooperative",
        "https://www.frontiercooperative.com/grain/cash-bids",
    ),
}

_BU_PER_MT = {
    "corn": 39.3683,
    "soybeans": 36.7437,
    "soybean": 36.7437,
    "wheat": 36.7437,
    "milo": 39.3683,
    "sorghum": 39.3683,
}

# Header variants -> internal field. "price" alone is the futures price
# on the StoneX component (cols=date,month,price,basis,cash,change);
# cash is always labelled cash/bid.
_HEADER_MAP = {
    "commodity": "commodity",
    "grain": "commodity",
    "name": "commodity",
    "location": "location",
    "elevator": "location",
    "site": "location",
    "delivery": "delivery",
    "delivery month": "delivery",
    "delivery period": "delivery",
    "delivery label": "delivery",
    "date": "delivery",
    "month": "futures_month",
    "futures month": "futures_month",
    "contract": "futures_month",
    "basis month": "futures_month",
    "price": "futures_price",
    "futures": "futures_price",
    "futures price": "futures_price",
    "basis": "basis",
    "cash": "cash",
    "cash price": "cash",
    "cash bid": "cash",
    "bid": "cash",
    "change": "change",
}

_TICK_RE = re.compile(r"^([+-]?)(\d+)\s*['-]\s*([0-7])s?$", re.IGNORECASE)
_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")


def _money(value: object) -> float | None:
    """Dollars float from '$4.08' / '-0.31' / tick notation "460'2"."""
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value).strip()
    if text in ("", "-", "—", "--"):
        return None
    tick = _TICK_RE.match(text.replace("$", "").strip())
    if tick:
        sign = -1 if tick.group(1) == "-" else 1
        cents = int(tick.group(2)) + int(tick.group(3)) / 8
        return round(sign * cents / 100, 4)
    match = _NUM_RE.search(text.replace("$", "").replace(",", ""))
    return float(match.group(0)) if match else None


def _heading_before(table) -> str | None:
    """Nearest preceding heading text (location or commodity section)."""
    el = table
    for _ in range(6):
        el = el.parent
        if el is None:
            break
        heading = el.find(["h1", "h2", "h3", "h4", "h5"], recursive=False)
        if heading is not None:
            text = heading.get_text(" ", strip=True)
            if text:
                return text.title() if text.isupper() else text
    prev = table.find_previous(["h1", "h2", "h3", "h4", "h5"])
    if prev is not None:
        text = prev.get_text(" ", strip=True)
        if text:
            return text.title() if text.isupper() else text
    return None


_COMMODITY_WORDS = (
    "corn", "soybean", "wheat", "milo", "sorghum", "oats", "barley",
    "sunflower", "canola", "rye", "flax",
)


def _looks_like_commodity(text: str | None) -> bool:
    return bool(text) and any(w in text.lower() for w in _COMMODITY_WORDS)


def parse_stonex_html(
    html: str,
    company_name: str,
    default_location: str | None = None,
) -> pd.DataFrame:
    """Parse rendered StoneX board HTML into the standard bid columns.

    ``default_location`` is the selected dropdown location when the
    board shows one location at a time; table columns and section
    headings win over it.
    """
    soup = BeautifulSoup(html, "lxml")
    rows: list[dict] = []
    for table in soup.find_all("table"):
        trs = table.find_all("tr")
        if len(trs) < 2:
            continue
        header_cells = [c.get_text(" ", strip=True) for c in trs[0].find_all(["th", "td"])]
        fields = [_HEADER_MAP.get(h.strip().lower().rstrip("*").strip()) for h in header_cells]
        if "cash" not in fields or "basis" not in fields:
            continue
        heading = _heading_before(table)
        heading_commodity = heading if _looks_like_commodity(heading) else None
        heading_location = None if heading_commodity else heading

        def at(cells: list[str], field: str) -> str:
            if field not in fields:
                return ""
            idx = fields.index(field)
            return cells[idx] if idx < len(cells) else ""

        for tr in trs[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if not any(cells):
                continue
            cash = _money(at(cells, "cash"))
            if cash is None:
                continue
            commodity = at(cells, "commodity") or heading_commodity or ""
            if not commodity:
                continue
            location = (
                at(cells, "location")
                or heading_location
                or default_location
                or company_name
            )
            delivery = at(cells, "delivery")
            futures = _money(at(cells, "futures_price"))
            basis = _money(at(cells, "basis"))
            change = _money(at(cells, "change"))
            rows.append(
                {
                    "Location": location,
                    "Name": commodity,
                    "Delivery": delivery,
                    "Delivery End": delivery,
                    "Futures Month": at(cells, "futures_month"),
                    "Futures Price": futures if futures is not None else "",
                    "Change": change if change is not None else "",
                    "Basis": basis if basis is not None else "",
                    "Bushel Cash Price": cash,
                    "MT Cash Price": round(
                        cash * _BU_PER_MT.get(commodity.lower(), 39.3683), 2
                    ),
                }
            )
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    return df.drop_duplicates().reset_index(drop=True)


def parse_stonex_divs(html: str, company_name: str) -> pd.DataFrame:
    """Parse the StoneX component's div grid (2026-12-18 probe).

    The component renders no <table>: .bid-group (town) >
    .bid-table (commodity) > .bid-table-header + .bid-table-row,
    cells classed date/month/price/basis/cash/change or
    name/basis/cash. Frontier/Central United omit futures month;
    delivery label carries the month ("DEC 26") and the loader
    derives the contract from it where present.
    """
    soup = BeautifulSoup(html, "lxml")
    rows: list[dict] = []
    for group in soup.select(".bid-group"):
        name_el = group.select_one(".bid-group-name")
        location = name_el.get_text(" ", strip=True) if name_el else company_name
        for table in group.select(".bid-table"):
            tname = table.select_one(".bid-table-name")
            commodity = tname.get_text(" ", strip=True) if tname else ""
            if not commodity:
                continue
            for row in table.select(".bid-table-row"):
                def cell(cls: str) -> str:
                    el = row.select_one(f".{cls}")
                    return el.get_text(" ", strip=True) if el else ""
                cash = _money(cell("cash"))
                if cash is None:
                    continue
                delivery = cell("date") or cell("name")
                futures = _money(cell("price"))
                basis = _money(cell("basis"))
                change = _money(cell("change"))
                rows.append({
                    "Location": location,
                    "Name": commodity,
                    "Delivery": delivery,
                    "Delivery End": delivery,
                    "Futures Month": cell("month") or delivery,
                    "Futures Price": futures if futures is not None else "",
                    "Change": change if change is not None else "",
                    "Basis": basis if basis is not None else "",
                    "Bushel Cash Price": cash,
                    "MT Cash Price": round(cash * _BU_PER_MT.get(commodity.lower(), 39.3683), 2),
                })
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).drop_duplicates().reset_index(drop=True)


def _collect_html(page) -> list[str]:
    """Rendered HTML of the page and every frame (StoneX iframe)."""
    htmls = []
    for frame in page.frames:
        try:
            htmls.append(frame.content())
        except Exception:
            continue
    return htmls


def _parse_all(htmls: list[str], company: str, location: str | None) -> pd.DataFrame:
    frames = [parse_stonex_html(h, company, location) for h in htmls]
    frames += [parse_stonex_divs(h, company) for h in htmls]
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True).drop_duplicates().reset_index(drop=True)


def fetch_stonex(key: str, playwright=None) -> pd.DataFrame:
    """Render one StoneX board and parse its bid tables.

    If the board shows one location at a time behind a dropdown, each
    location option is selected and re-parsed. No browser -> empty.
    """
    company, url = STONEX_SITES[key]
    if playwright is None:
        print(f"[STONEX WARN] {company}: no browser render available — returning no rows")
        return pd.DataFrame()
    try:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(user_agent=_HEADERS_UA)
        page = context.new_page()
        try:
            page.goto(url, wait_until="networkidle", timeout=60_000)
        except PWTimeout:
            pass
        page.wait_for_timeout(8_000)
        # Central United lazy-loads the StoneX iframe below the fold
        # behind a cookie banner (2026-12-18 probe): accept + scroll.
        for label in ("Accept all", "ACCEPT ALL COOKIES", "Accept All"):
            try:
                page.get_by_text(label, exact=False).first.click(timeout=2_000)
                break
            except Exception:
                continue
        for _ in range(6):
            try:
                page.mouse.wheel(0, 1200)
            except Exception:
                break
            page.wait_for_timeout(1_200)
        page.wait_for_timeout(8_000)

        collected = [_parse_all(_collect_html(page), company, None)]

        # Location dropdowns (main page or StoneX frame): iterate
        # options when the board is one-location-at-a-time.
        for frame in page.frames:
            try:
                selects = frame.query_selector_all("select")
            except Exception:
                continue
            for select in selects:
                try:
                    options = select.query_selector_all("option")
                    labels = [(o.inner_text() or "").strip() for o in options]
                    values = [o.get_attribute("value") or "" for o in options]
                except Exception:
                    continue
                usable = [
                    (v, label)
                    for v, label in zip(values, labels)
                    if label and "all" not in label.lower()
                    and "select" not in label.lower()
                    and "choose" not in label.lower()
                ]
                if len(usable) < 2 or len(usable) > 90:
                    continue
                # Only iterate when initial render lacks most locations.
                seen = set()
                for df in collected:
                    if not df.empty:
                        seen.update(df["Location"].astype(str))
                if len(seen) >= len(usable) * 0.8:
                    continue
                for value, label in usable:
                    try:
                        select.select_option(value=value)
                    except Exception:
                        try:
                            select.select_option(label=label)
                        except Exception:
                            continue
                    page.wait_for_timeout(2_500)
                    collected.append(_parse_all(_collect_html(page), company, label))

        context.close()
        browser.close()
        frames = [df for df in collected if not df.empty]
        if not frames:
            print(f"[STONEX WARN] {company}: no bid table found in rendered page")
            return pd.DataFrame()
        df = pd.concat(frames, ignore_index=True).drop_duplicates().reset_index(drop=True)
        print(f"[STONEX OK] {company}: {len(df)} rows, {df['Location'].nunique()} locations")
        return df
    except Exception as exc:  # noqa: BLE001 - honest empty on any render failure
        print(f"[STONEX ERR] {company}: {exc}")
        return pd.DataFrame()


def fetch_ag_valley(playwright=None) -> pd.DataFrame:
    """Ag Valley Co-op (NE/KS) StoneX component board."""
    return fetch_stonex("ag_valley", playwright)


def fetch_central_united(playwright=None) -> pd.DataFrame:
    """Central United Cooperative (MN) StoneX component board."""
    return fetch_stonex("central_united", playwright)


def fetch_frontier_coop_stonex(playwright=None) -> pd.DataFrame:
    """Frontier Cooperative (NE) StoneX widget board."""
    return fetch_stonex("frontier_coop", playwright)
