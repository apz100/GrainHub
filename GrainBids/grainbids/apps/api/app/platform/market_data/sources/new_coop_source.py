"""NEW Cooperative (Iowa) cash-bid board collector.

https://newcoop.com/cash-bids publishes one table per location
(Afton, Algona, Anita, ... — verified via text fetch 2026-12-17)
with columns Commodity / Delivery / Cash Price / Basis / Future
Price / Future Change. Basis is published in cents (-23 = -$0.23)
and futures in fractional cents (439-4 = $4.395); cash is dollars.
The page sits behind Cloudflare (plain requests get a 403
challenge), so the fetch renders with Playwright like the other
JS/challenge boards; the parser itself is pure HTML.
"""

from __future__ import annotations

import re

import pandas as pd
from bs4 import BeautifulSoup
from playwright.sync_api import TimeoutError as PWTimeout

NEW_COOP_URL = "https://newcoop.com/cash-bids"
NEW_COOP_COMPANY = "NEW Cooperative"

_HEADERS_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
)

_BU_PER_MT = {"corn": 39.3683, "soybeans": 36.7437, "wheat": 36.7437,
              "oats": 64.842, "milo": 39.3683, "sorghum": 39.3683}

_TICK_RE = re.compile(r"^([+-]?)(\d+)\s*['-]\s*([0-7])s?$")
_NUM_RE = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)")


def _num(text) -> float | None:
    if text is None:
        return None
    cleaned = str(text).replace("$", "").replace(",", "").strip()
    if cleaned in ("", "-", "—", "--"):
        return None
    match = _NUM_RE.search(cleaned)
    return float(match.group(0)) if match else None


def _futures_dollars(text) -> float | None:
    """'439-4' -> 4.395; plain numbers > 30 are cents, else dollars."""
    if text is None:
        return None
    cleaned = str(text).replace("$", "").strip()
    tick = _TICK_RE.match(cleaned)
    if tick:
        sign = -1 if tick.group(1) == "-" else 1
        return round(sign * (int(tick.group(2)) + int(tick.group(3)) / 8) / 100, 4)
    value = _num(cleaned)
    if value is None:
        return None
    return round(value / 100, 4) if abs(value) > 30 else value


def _basis_dollars(text) -> float | None:
    """Basis published in cents (-23); already-dollar values pass."""
    value = _num(text)
    if value is None:
        return None
    return round(value / 100, 4) if abs(value) > 3 else value


def _change_dollars(text) -> float | None:
    """Futures change in cents/ticks ('-4-2', '-2.50') -> dollars."""
    if text is None:
        return None
    cleaned = str(text).replace("$", "").strip()
    tick = _TICK_RE.match(cleaned)
    if tick:
        sign = -1 if tick.group(1) == "-" else 1
        return round(sign * (int(tick.group(2)) + int(tick.group(3)) / 8) / 100, 4)
    value = _num(cleaned)
    if value is None:
        return None
    return round(value / 100, 4) if abs(value) >= 1 else value


def parse_new_coop_html(html: str) -> pd.DataFrame:
    """Parse the rendered NEW Cooperative cash-bids page."""
    soup = BeautifulSoup(html, "lxml")
    rows: list[dict] = []
    for table in soup.find_all("table"):
        trs = table.find_all("tr")
        if not trs:
            continue
        header = [c.get_text(" ", strip=True).lower() for c in trs[0].find_all(["th", "td"])]
        if not any("cash" in h for h in header):
            continue

        def col(*needles: str) -> int | None:
            for i, h in enumerate(header):
                if any(n in h for n in needles):
                    return i
            return None

        i_name = col("commodity", "grain")
        i_delivery = col("delivery")
        i_cash = col("cash")
        i_basis = col("basis")
        i_futures = col("future price", "futures price", "future")
        i_change = col("change")
        if i_cash is None:
            continue
        heading = table.find_previous(["h1", "h2", "h3", "h4"])
        location = heading.get_text(" ", strip=True) if heading else ""
        for tr in trs[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if not any(cells):
                continue

            def at(idx: int | None) -> str:
                return cells[idx] if idx is not None and idx < len(cells) else ""

            cash = _num(at(i_cash))
            if cash is None:
                continue
            name = at(i_name) or "Corn"
            delivery = at(i_delivery)
            delivery_end = delivery
            if " - " in delivery:
                delivery, delivery_end = [p.strip() for p in delivery.split(" - ", 1)]
            rows.append({
                "Location": f"{NEW_COOP_COMPANY} - {location}" if location else NEW_COOP_COMPANY,
                "Name": name.title() if name.isupper() else name,
                "Delivery": delivery,
                "Delivery End": delivery_end,
                "Futures Month": "",
                "Futures Price": _futures_dollars(at(i_futures)) or "",
                "Change": _change_dollars(at(i_change)) if _change_dollars(at(i_change)) is not None else "",
                "Basis": _basis_dollars(at(i_basis)) if _basis_dollars(at(i_basis)) is not None else "",
                "Bushel Cash Price": cash,
                "MT Cash Price": round(cash * _BU_PER_MT.get(name.lower(), 39.3683), 2),
            })
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


def fetch_new_coop(playwright=None) -> pd.DataFrame:
    """Fetch NEW Cooperative via a Playwright render (Cloudflare page).

    Without a browser there is nothing to parse — return empty
    honestly, never a fake row.
    """
    if playwright is None:
        print(f"[NEW-COOP WARN] {NEW_COOP_COMPANY}: no browser render available — returning no rows")
        return pd.DataFrame()
    try:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(user_agent=_HEADERS_UA)
        page = context.new_page()
        try:
            page.goto(NEW_COOP_URL, wait_until="domcontentloaded", timeout=60_000)
        except PWTimeout:
            pass
        try:
            page.wait_for_selector("table", timeout=60_000)
        except PWTimeout:
            print(f"[NEW-COOP WARN] {NEW_COOP_COMPANY}: no table appeared (challenge?)")
        page.wait_for_timeout(10_000)
        html = page.content()
        context.close()
        browser.close()
        df = parse_new_coop_html(html)
        if df.empty:
            print(f"[NEW-COOP WARN] {NEW_COOP_COMPANY}: no bid table found in rendered page")
            return pd.DataFrame()
        print(f"[NEW-COOP OK] {NEW_COOP_COMPANY}: {len(df)} rows")
        return df
    except Exception as e:
        print(f"[NEW-COOP ERR] {NEW_COOP_COMPANY}: {e}")
        return pd.DataFrame()
