"""Barchart Marketplace cash-bid board collector — Frenchman Valley Coop.

The board at https://fvc.marketplace-dev.barchart.com/cash-bids is a
Next.js app (Barchart Marketplace): the bid tables are JS-rendered,
so Playwright is required. One card per location (17 on 2026-12-07),
each with a table headed:

  Delivery | Futures Month | Price | Basis | Futures Price | Change

Commodity is a section row inside the table (``CORN``, ``WHEAT``,
``MILLET``, ``MILO``, ``SOYBEANS``); delivery is a date range
(``12/01/26 - 12/31/26``). All money values are already dollars per
bushel as published (cash 4.52, basis -0.10, futures 4.6225, change
+0.0200) — no tick conversion. A flat-price row (Millet 17.00) has
no futures/basis and is kept as a bid-only row.

The location name is the card's leading text (``Benkelman Location
details ...``) — the card is the ancestor ``<div>`` whose class
contains ``rounded-2xl``. No currency label appears anywhere on the
page; all locations are in Nebraska / Wyoming (US), so rows carry
USD, the same country-rule treatment as the other US boards.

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

# Prod host: marketplace-dev now renders "Something went wrong"
# (2026-12-18 probe); fvc.marketplace.barchart.com serves the board.
FVC_URL = "https://fvc.marketplace.barchart.com/cash-bids"
FVC_COMPANY = "Frenchman Valley Coop"
# Coverage push 2026-12-15: Gold Eagle Coop links its cash bids to
# the same Barchart Marketplace board family (goldeaglecoop.com
# /grain/cash-bids -> gold.marketplace.barchart.com/cash-bids).
GOLD_EAGLE_URL = "https://gold.marketplace.barchart.com/cash-bids"
GOLD_EAGLE_COMPANY = "Gold Eagle Coop"
# Overnight batch 2026-12-17: New Vision Co-op links its cash bids
# to the same Barchart Marketplace board family
# (newvision.coop/current-grain-prices -> new.marketplace.barchart.com).
NEW_VISION_URL = "https://new.marketplace.barchart.com/cash-bids"
NEW_VISION_COMPANY = "New Vision Co-op"
# Next-shortlist batch 2026-12-17: Bartlett Grain Company publishes
# the same Barchart Marketplace board family (public, no login;
# location cards Atchison / Cherryvale / Council Bluffs North+South /
# Great Bend / Hamburg / Healy ... verified in the search index
# 2026-12-17, rows dated Nov-Dec 2026). Some locations are
# login-only on the board ("Log in to see these bids") — those
# render no table and are simply absent, never invented.
# Prod host redirects to grower.bartlettco.com/cash-bids and
# serves public rows (2026-12-18 probe); -dev renders an error.
BARTLETT_URL = "https://brt.marketplace.barchart.com/cash-bids"
BARTLETT_COMPANY = "Bartlett Grain"

_HEADERS_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
)

COMMODITY_MAP = {
    "corn": "Corn",
    "yellow corn": "Corn",
    "white corn": "White Corn",
    "soybeans": "Soybeans",
    "soybean": "Soybeans",
    "yellow soybeans": "Soybeans",
    "wheat": "Wheat",
    "hard red winter wheat": "Wheat — HRW",
    "soft red winter wheat": "Wheat — SRW",
    "milo": "Milo",
    "milo (yellow grain sorghum)": "Milo",
    "millet": "Millet",
}

_BU_PER_MT = {
    "corn": 39.3683,
    "soybeans": 36.7437,
    "soybean": 36.7437,
    "wheat": 36.7437,
    "milo": 39.3683,
    "sorghum": 39.3683,
    "millet": 39.3683,  # unlisted upstream — same grain default as milo
}

_NUM_RE = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)")


def _money(text) -> float | None:
    """Parse a dollar figure ('4.52' / '-.10' / '+0.0200') to float."""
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


def _canonical_commodity(raw) -> str:
    if not raw:
        return "Unknown"
    label = str(raw).strip().lower()
    if not label:
        return "Unknown"
    return COMMODITY_MAP.get(label, str(raw).strip().title())


def _card_location(table) -> str | None:
    """Location name from the card wrapping a Marketplace bid table.

    The card is the ancestor <div> whose class contains
    ``rounded-2xl``; its text starts with the location name followed
    by ``Location details`` ("Benkelman Location details Add to
    favorites ..."). No heading element carries the name.
    """
    card = table.find_parent("div", class_=lambda c: c and "rounded-2xl" in c)
    if card is None:
        return None
    text = card.get_text(" ", strip=True)
    marker = "Location details"
    if marker in text:
        name = text.split(marker, 1)[0].strip()
        if name:
            return name
    return None


def parse_marketplace_html(html: str, company: str = FVC_COMPANY) -> pd.DataFrame:
    """Parse a rendered Barchart Marketplace cash-bids page."""
    soup = BeautifulSoup(html, "lxml")
    rows: list[dict] = []
    for table in soup.find_all("table"):
        trs = table.find_all("tr")
        if not trs:
            continue
        header = [c.get_text(" ", strip=True).lower() for c in trs[0].find_all(["th", "td"])]
        if not ("price" in header and "basis" in header and "futures month" in header):
            continue
        # Column positions from the header row (the 7th column is empty).
        def col(name: str) -> int | None:
            return header.index(name) if name in header else None

        i_delivery = col("delivery") if col("delivery") is not None else 0  # new header: first cell is location name
        i_month = col("futures month")
        i_price = col("price")
        i_basis = col("basis")
        i_futures = col("futures price")
        i_change = col("change")
        if i_delivery is None or i_price is None:
            continue
        location = _card_location(table) or (header[0].title() if header and header[0] not in ("delivery",) else None)
        commodity: str | None = None
        # New Vision variant (2026-12-18): one table per commodity,
        # no section row — the card head is "<Location> <Commodity>"
        # ("ADM Mankato Soybeans Delivery Futures Month ...").
        card = table.find_parent("div", class_=lambda c: c and "rounded-2xl" in c)
        if card is not None:
            head = card.get_text(" ", strip=True).split(" Delivery Futures Month")[0].strip()
            for label in sorted(COMMODITY_MAP, key=len, reverse=True):
                if head.lower().endswith(label):
                    commodity = COMMODITY_MAP[label]
                    if not location:
                        location = head[: -len(label)].strip() or None
                    break
            if not location and head and commodity is None:
                location = head
        if commodity is None or not location:
            # Prod board (2026-12-18): no rounded-2xl card; location
            # and commodity are headings/text before the table
            # ("Benkelman CORN", "Atchison ... Yellow Corn").
            prev_texts = []
            for text in table.find_all_previous(string=True):
                label = " ".join(text.strip().split())
                if label:
                    prev_texts.append(label)
                if len(prev_texts) >= 40:
                    break
            if commodity is None:
                for label in prev_texts:
                    if label.lower() in COMMODITY_MAP:
                        commodity = COMMODITY_MAP[label.lower()]
                        break
            if not location:
                for label in prev_texts:
                    if (len(label) <= 40 and not any(ch.isdigit() for ch in label)
                            and label.lower() not in COMMODITY_MAP
                            and label not in ("Cash Bids", "Locations", "Commodities",
                                              "Delivery", "Futures Month", "Price",
                                              "Basis", "Futures Price", "Change")):
                        # location heading sits above commodity heading;
                        # keep scanning past commodity to find it
                        if commodity and prev_texts.index(label) > 0:
                            location = label
                            break
        for tr in trs[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if not any(cells):
                continue
            # Section row: a single non-empty cell naming the commodity.
            # (It sits in the delivery column's position, so the test
            # is the cell count + no digits — a delivery-only data row
            # would carry a date and is excluded by the digit check.)
            non_empty = [c for c in cells if c]
            if len(non_empty) == 1 and not any(ch.isdigit() for ch in non_empty[0]):
                commodity = _canonical_commodity(non_empty[0])
                continue
            if commodity is None:
                continue
            def at(idx: int | None) -> str:
                return cells[idx] if idx is not None and idx < len(cells) else ""

            delivery_raw = at(i_delivery)
            delivery, delivery_end = delivery_raw, ""
            if " - " in delivery_raw:
                delivery, delivery_end = [p.strip() for p in delivery_raw.split(" - ", 1)]
            cash = _money(at(i_price))
            basis = _money(at(i_basis))
            futures = _money(at(i_futures))
            change = _money(at(i_change))
            if cash is None and futures is None:
                continue
            rows.append(
                {
                    "Location": location or company,
                    "Name": commodity,
                    "Delivery": delivery,
                    "Delivery End": delivery_end,
                    "Futures Month": at(i_month),
                    "Futures Price": futures if futures is not None else "",
                    "Change": change if change is not None else "",
                    "Basis": basis if basis is not None else "",
                    "Bushel Cash Price": cash if cash is not None else "",
                    "MT Cash Price": (
                        round(cash * _BU_PER_MT.get(commodity.lower(), 39.3683), 2)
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


def fetch_fvc(playwright=None) -> pd.DataFrame:
    return _fetch_marketplace(FVC_URL, FVC_COMPANY, playwright)


def fetch_gold_eagle(playwright=None) -> pd.DataFrame:
    """Fetch Gold Eagle Coop via a Playwright render (same board)."""
    return _fetch_marketplace(GOLD_EAGLE_URL, GOLD_EAGLE_COMPANY, playwright)


def fetch_new_vision(playwright=None) -> pd.DataFrame:
    """Fetch New Vision Co-op via a Playwright render (same board).

    Board linked from newvision.coop/current-grain-prices (verified
    2026-12-17); JS-rendered like FVC/Gold Eagle, so rows are proven
    on the first ingestion render, not from this VM.
    """
    return _fetch_marketplace(NEW_VISION_URL, NEW_VISION_COMPANY, playwright)
def fetch_bartlett_grain(playwright=None) -> pd.DataFrame:
    """Fetch Bartlett Grain via a Playwright render (same board)."""
    return _fetch_marketplace(BARTLETT_URL, BARTLETT_COMPANY, playwright)


def _fetch_marketplace(url, company, playwright=None) -> pd.DataFrame:
    """Fetch a Barchart Marketplace board via a Playwright render.

    The Marketplace board is JS-rendered; without a browser there is
    nothing to parse. Return empty honestly — never a fake row.
    """
    if playwright is None:
        print(
            f"[MARKETPLACE WARN] {company}: no browser render "
            "available — Marketplace board is JS-rendered, returning no rows"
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
            page.wait_for_selector("table", timeout=60_000)
        except PWTimeout:
            print(f"[MARKETPLACE WARN] {company}: no table appeared after waiting")
        # Marketplace hydration fills the location cards well after
        # first paint (verified 2026-12-07: all 17 cards filled).
        page.wait_for_timeout(15_000)
        html = page.content()
        context.close()
        browser.close()
        df = parse_marketplace_html(html, company)
        if df.empty:
            print(f"[MARKETPLACE WARN] {company}: no bid table found in rendered page")
            return pd.DataFrame()
        print(f"[MARKETPLACE OK] {company}: {len(df)} rows")
        return df
    except Exception as e:
        print(f"[MARKETPLACE ERR] {company}: {e}")
        return pd.DataFrame()
