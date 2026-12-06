"""Cargill Ag (Canada) cash-bid board collector — Playwright render.

The board at https://www.cargillag.com/locations/alberta-cah shows
live bids for the Alberta location (verified in a real browser
2026-12-05: Yellow Corn Dec 2026 flat 3.9025, basis -0.7000,
futures 4.6025; Yellow Soybeans Dec flat 11.7800; footer "Market
data provided by Barchart Solutions"). The /check-prices summary
card shows "---" for Alberta until the location page is opened —
location pages are the unit, so this adapter renders the Alberta
location page. Other Cargill Ag locations (Saskatchewan, Manitoba,
Ontario, ...) use the same /locations/<slug> pattern, but their
slugs were not enumerated from the rendered /check-prices page, so
only Alberta is wired here.

Why Playwright: the page is Akamai-guarded — a plain GET returns
HTTP 403 "Access Denied" (verified 2026-12-06, curl + requests,
browser and minimal User-Agents alike), and the bid table is
JS-rendered. A real browser loads it (Dec 5 rendered check). The
widget's exact DOM was not observable from this VM (no rendered
HTML was retrievable), so the parser is deliberately generic: it
reads every table on the page (and in any child frame, in case the
Barchart widget is an iframe), keeps tables with a cash-price-like
column plus a basis / futures / delivery column, and normalizes the
columns.

NOT VERIFIED LIVE — disabled 2026-12-06: the GitHub Actions
runner is blocked at the Akamai edge too. Verification run
47607575110 (direct goto) returned 0 rows with status=403,
title 'Access Denied', edgesuite body; run 47608067474 retried
the exact Dec 5 path (homepage -> /check-prices -> location page
in one session) and 403'd on all three URLs. The adapter and
registry entry stay (toggle is the gate); re-enable only if a
different egress works. Do NOT chase bot-evasion — same honest
dormant-code precedent as AgWeb/PerimeterX and Hensall/Cloudflare.

Currency: no currency label was observed on the board. The location
is in Canada, so rows carry no stated currency and the country rule
applies — CAD via ``currency_rules.ADAPTER_COUNTRIES["cargill"] =
"CA"``. The flat price tracks CBOT futures 1:1 (4.6025 - 0.70 =
3.9025), which is consistent with a CAD cash price whose basis is
already FX-adjusted; the label check stays open — the adapter
prints any currency string it sees in the rendered page so the
verification run's log can settle it.
"""

from __future__ import annotations

import math
import re
from io import StringIO
from typing import Any

import pandas as pd

CARGILL_URL = "https://www.cargillag.com/locations/alberta-cah"
CARGILL_COMPANY = "Cargill Ag"
CARGILL_LOCATION = "Alberta"

# Standard bu -> tonne factors, same values as us_dtn_source.py
# (cash $/bu -> $/mt at the standard test weight).
_BU_PER_MT = {
    "corn": 39.3683,
    "soybeans": 36.7437,
    "wheat": 36.7437,
    "oats": 68.8932,
    "barley": 45.9296,
    "rye": 39.3683,
    "sunflower": 27.2160,
    "milo": 39.3683,
}

_COLUMN_ALIASES = {
    "commodity": ("commodity", "crop", "grain", "name", "product"),
    "delivery": ("delivery", "delivery month", "delivery period", "month"),
    "cash": (
        "flat price",
        "flat",
        "cash",
        "cash price",
        "bid",
        "cash bid",
        "price",
        "cash bid price",
    ),
    "basis": ("basis",),
    "futures": ("futures", "futures price"),
    "change": ("change", "chg"),
}

_MONEY_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")


def _money(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    cleaned = str(value).replace("$", "").replace(",", "").strip()
    if cleaned in ("", "-", "—", "--"):
        return None
    match = _MONEY_RE.search(cleaned)
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


def _canonical_commodity(raw: Any) -> str | None:
    if raw is None:
        return None
    label = str(raw).strip().lower()
    if not label:
        return None
    for key, name in (
        ("soybean", "Soybeans"),
        ("corn", "Corn"),
        ("wheat", "Wheat"),
        ("oat", "Oats"),
        ("barley", "Barley"),
        ("canola", "Canola"),
        ("sunflower", "Sunflowers"),
        ("milo", "Milo"),
    ):
        if key in label:
            return name
    return str(raw).strip().title()


def _find_columns(columns: list[str]) -> dict[str, int] | None:
    """Map normalized header names to column indexes, or None."""
    normalized = [str(col).strip().lower() for col in columns]
    found: dict[str, int] = {}
    for canonical, aliases in _COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                found[canonical] = normalized.index(alias)
                break
    if "cash" not in found:
        return None
    if not ({"basis", "futures", "delivery"} & set(found)):
        return None
    return found


def parse_cargill_html(html: str, default_location: str = CARGILL_LOCATION) -> pd.DataFrame:
    """Parse bid tables out of a rendered Cargill location page."""
    try:
        tables = pd.read_html(StringIO(html), flavor="lxml")
    except ValueError:
        tables = []
    frames: list[dict[str, Any]] = []
    for table in tables:
        if table.empty or len(table.columns) < 3:
            continue
        columns = _find_columns([str(col) for col in table.columns])
        if columns is None:
            continue
        for _, row in table.iterrows():
            cash = _money(row.iloc[columns["cash"]])
            if cash is None:
                continue
            commodity = _canonical_commodity(
                row.iloc[columns["commodity"]] if "commodity" in columns else None
            )
            delivery = None
            if "delivery" in columns:
                raw_delivery = row.iloc[columns["delivery"]]
                if raw_delivery is not None and not (
                    isinstance(raw_delivery, float) and math.isnan(raw_delivery)
                ):
                    delivery = str(raw_delivery).strip() or None
            basis = _money(row.iloc[columns["basis"]]) if "basis" in columns else None
            futures = (
                _money(row.iloc[columns["futures"]]) if "futures" in columns else None
            )
            change = (
                _money(row.iloc[columns["change"]]) if "change" in columns else None
            )
            bu_per_mt = _BU_PER_MT.get((commodity or "").lower())
            frames.append(
                {
                    "Location": default_location,
                    "Name": commodity,
                    "Delivery": delivery,
                    "Delivery End": delivery,
                    "Futures Month": None,
                    "Futures Price": futures,
                    "Change": change,
                    "Basis": basis,
                    "Bushel Cash Price": cash,
                    "MT Cash Price": round(cash * bu_per_mt, 2) if bu_per_mt else None,
                }
            )
    if not frames:
        return pd.DataFrame()
    return pd.DataFrame(frames)


def fetch_cargill(playwright: Any) -> pd.DataFrame:
    """Render the Cargill Ag Alberta location page and parse its bids.

    ``playwright`` is the sync_playwright() object handed in by the
    registry's playwright mode. Returns an empty DataFrame (with a
    diagnostic) when the browser is unavailable or the page yields
    no bid table — the poller records that honestly rather than
    inventing rows.
    """
    if playwright is None:
        print("[CARGILL] WARNING: no Playwright object — returning empty")
        return pd.DataFrame()
    browser = playwright.chromium.launch(headless=True)
    try:
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/126.0.0.0 Safari/537.36"
            )
        )
        response = None
        try:
            response = page.goto(
                CARGILL_URL, wait_until="domcontentloaded", timeout=60_000
            )
        except Exception as exc:  # noqa: BLE001 — goto timeout is tolerated
            print(f"[CARGILL] goto error (continuing): {exc!r}")
        status = response.status if response is not None else None
        print(f"[CARGILL] url={CARGILL_URL} status={status} title={page.title()!r}")
        marker = None
        for candidate, selector in (
            ("Yellow Corn", "text=Yellow Corn"),
            ("Flat Price", "text=Flat Price"),
            ("Cash Bid", "text=Cash Bid"),
            ("table", "table"),
        ):
            try:
                page.wait_for_selector(selector, timeout=30_000)
                marker = candidate
                break
            except Exception:  # noqa: BLE001 — selector may legitimately miss
                continue
        print(f"[CARGILL] first bid marker seen: {marker!r}")
        try:
            page.wait_for_timeout(5_000)
        except Exception:  # noqa: BLE001 — best effort settle
            pass
        html_chunks = [page.content()]
        for frame in page.frames[1:]:
            try:
                html_chunks.append(frame.content())
            except Exception:  # noqa: BLE001 — cross-origin frames may refuse
                continue
        body = page.locator("body").inner_text() if page.locator("body").count() else ""
        for token in ("CAD", "USD", "C$/bu", "$/bu"):
            if token in body:
                print(f"[CARGILL] currency token on page: {token!r}")
                break
        result = pd.DataFrame()
        for html in html_chunks:
            parsed = parse_cargill_html(html)
            if not parsed.empty:
                result = pd.concat([result, parsed], ignore_index=True)
        print(f"[CARGILL] parsed rows: {len(result)}")
        return result
    finally:
        browser.close()
