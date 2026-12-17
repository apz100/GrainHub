"""Futures strip + ICE canola desk (read-only).

GET /api/futures/strip   — CBOT corn/soybeans/wheat, KC HRW, MGEX HRS, oats
GET /api/futures/canola  — ICE canola desk

The CBOT strip is filled from USDA AMS Market News: every daily
state grain bid report carries a "Futures Settlements" block with
the previous trading day's closing settlements for CBOT Corn,
Soybeans, Wheat and White Oats, KCBT Wheat (HRW) and MGE Wheat
(HRS) — 7 contract months each. The block is parsed by
``app.platform.market_data.sources.ams_source`` (the same PDFs the
daily poll already downloads) and cached in
``research_cache_entries`` (dataset ``ams_futures_settlements``,
key ``latest``, 24 h TTL) by the warmup job, so a page load is a
cache hit in practice. A cache miss fetches one AMS PDF live; a
miss with the upstream down serves the stale row labelled stale,
and no row at all degrades to the null strip below — never a 500,
never an invented price.

Delay honesty: these are END-OF-DAY settlements, not live or
15-min-delayed quotes. ``change`` is not published in the AMS
block, so it stays null; ``settle`` equals the published
settlement price and ``price`` is the same value. The as-of date
is the settlements date from the block, shown on the page.

SCRAPED LAYER (``feature/futures-scrape``) — the strip is first
filled from the public quotes pages (CME's own quotes pages, the
AgriCharts FMN quotes page, front-month cross-checks from
Barchart/MarketWatch, and Investing.com last), scraped with Playwright by
``app.platform.market_data.sources.futures_scrape_source`` and
cached in ``research_cache_entries`` (dataset
``scraped_futures_strip``, key ``latest``, 24 h TTL) by the
warmup job. The route reads that cache only and never launches
a browser (the API host has no Chromium, and a request must
never wait for a scrape). The scraped strip covers 12-16 calendar months of
contract months (not just the front 5-7) and adds soybean meal
and soybean oil, which the AMS block does not print. Scraped
numbers are NOT licensed data: every contract carries its
``source``, the feed block names every contributing site, the
delay is labelled "Delayed quotes from public quotes pages
(10-15 min delayed)", and contracts where two sources disagree
by more than 0.5% are listed in ``disagreements``. When the
scrape fills nothing, the route falls back to the AMS EOD strip
above; when AMS is down too, the null strip. Never a 500, never
an invented price.

ICE canola is NOT in the AMS block and has no free
machine-readable settlement source: the public ICE end-of-day
settlement CSV returns 404 (checked December 2026), and the only
complete path is a licensed feed (Barchart OnDemand, parked).
The canola desk therefore stays null with ``available: false``.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.platform.market_data.sources.ams_source import fetch_ams_futures_settlements
from app.services.research_cache import CachedPayload, get_cached, get_or_fetch

router = APIRouter(prefix="/api/futures", tags=["futures"])

AMS_SETTLEMENTS_DATASET = "ams_futures_settlements"
AMS_SETTLEMENTS_CACHE_KEY = "latest"
AMS_SETTLEMENTS_SOURCE = "USDA AMS Market News"

SCRAPED_DATASET = "scraped_futures_strip"
SCRAPED_CACHE_KEY = "latest"

FEED_NOT_WIRED_NOTE = (
    "No licensed/delayed futures feed is wired yet. Contract months "
    "are listed so the strip layout is ready, but every price, change "
    "and settle is null — no price is shown until a licensed feed "
    "(Barchart OnDemand, DTN, CME DataMine or a broker feed) is "
    "connected. Delayed vendor pages (CME/Barchart/TradingView) are "
    "10-15 min delayed once a feed is wired."
)

AMS_EOD_NOTE = (
    "End-of-day closing settlements published by USDA AMS in its daily "
    "state grain bid reports (Futures Settlements block) — the previous "
    "trading day's closes, not live or intraday prices. Change is not "
    "published in the block, so change is null; settle equals the "
    "published settlement price. Canola is not in the AMS block."
)

AMS_UNAVAILABLE_NOTE = (
    "The USDA AMS settlements feed is temporarily unavailable (no "
    "cached settlements and the AMS report could not be fetched), so "
    "every price is null — the strip shows the cached settlements "
    "again once the feed recovers. No price is invented."
)

SCRAPED_NOTE = (
    "Delayed quotes scraped from public quotes pages (CME Group "
    "quotes pages, Barchart Marketplace elevator futures boards, "
    "the AgriCharts FMN futures page, and front-month cross-checks "
    "from Barchart, Yahoo Finance, MarketWatch and Investing.com) — "
    "10-15 min delayed, not live, and NOT licensed exchange data. "
    "Every contract names the site its price came from. Soybean "
    "meal and soybean oil are in the strip because the scrape "
    "covers them; the AMS block does not print them."
)

SCRAPED_UNAVAILABLE_NOTE = (
    "The scraped quotes feed filled no contracts (every quotes "
    "page was blocked or unparseable), so the strip fell back to "
    "the USDA AMS end-of-day settlements below. No price is invented."
)

CANOLA_NOT_WIRED_NOTE = (
    "ICE canola has no free machine-readable settlement source: the "
    "public ICE end-of-day settlement CSV returns 404 (checked "
    "December 2026), the AMS Futures Settlements block does not cover "
    "canola, and the licensed path (Barchart OnDemand) is not "
    "connected. Every price stays null — no price is shown until a "
    "real canola feed is wired."
)

_MONTH_CODES = {
    1: "F",
    2: "G",
    3: "H",
    4: "J",
    5: "K",
    6: "M",
    7: "N",
    8: "Q",
    9: "U",
    10: "V",
    11: "X",
    12: "Z",
}
_MONTH_NAMES = {
    1: "Jan",
    2: "Feb",
    3: "Mar",
    4: "Apr",
    5: "May",
    6: "Jun",
    7: "Jul",
    8: "Aug",
    9: "Sep",
    10: "Oct",
    11: "Nov",
    12: "Dec",
}

# (commodity, exchange, symbol root, contract months, unit, currency)
# Meal is quoted in $/short ton and oil in cents/pound — the units
# are the quoted units, not cents/bushel, and the page shows them.
STRIP_COMMODITIES: tuple[tuple[str, str, str, tuple[int, ...], str, str], ...] = (
    ("Corn", "CBOT", "ZC", (3, 5, 7, 9, 12), "cents/bushel", "USD"),
    ("Soybeans", "CBOT", "ZS", (1, 3, 5, 7, 8, 9, 11), "cents/bushel", "USD"),
    ("Wheat (SRW)", "CBOT", "ZW", (3, 5, 7, 9, 12), "cents/bushel", "USD"),
    ("Wheat (HRW)", "KCBT", "KE", (3, 5, 7, 9, 12), "cents/bushel", "USD"),
    ("Wheat (HRS)", "MGEX", "MWE", (3, 5, 7, 9, 12), "cents/bushel", "USD"),
    ("Soybean Meal", "CBOT", "ZM", (1, 3, 5, 7, 8, 9, 10, 12), "$/short ton", "USD"),
    ("Soybean Oil", "CBOT", "ZL", (1, 3, 5, 7, 8, 9, 10, 12), "cents/pound", "USD"),
    ("Oats", "CBOT", "ZO", (3, 5, 7, 9, 12), "cents/bushel", "USD"),
)

# The strip shows every listed contract month with delivery inside
# the next 16 calendar months (Adam, 2026-12-04: 12-16 months
# suffices) — about 64 contracts across the eight commodities,
# not just the front 5 the AMS block prints.
STRIP_HORIZON_MONTHS = 16

CANOLA = ("Canola", "ICE Futures Canada", "RS", (1, 3, 5, 7, 11), "CAD/tonne", "CAD")

# (exchange, commodity) -> strip commodity label. Both the AMS
# commodity names ("White Oats", "Wheat") and the scraped rows'
# strip labels ("Oats", "Wheat (SRW)", "Soybean Meal") map here;
# anything else is ignored (never guessed).
_SETTLEMENT_COMMODITY_MAP: dict[tuple[str, str], str] = {
    ("CBOT", "Corn"): "Corn",
    ("CBOT", "Soybeans"): "Soybeans",
    ("CBOT", "Wheat"): "Wheat (SRW)",
    ("CBOT", "Wheat (SRW)"): "Wheat (SRW)",
    ("CBOT", "White Oats"): "Oats",
    ("CBOT", "Oats"): "Oats",
    ("CBOT", "Soybean Meal"): "Soybean Meal",
    ("CBOT", "Soybean Oil"): "Soybean Oil",
    ("KCBT", "Wheat"): "Wheat (HRW)",
    ("KCBT", "Wheat (HRW)"): "Wheat (HRW)",
    ("MGE", "Wheat"): "Wheat (HRS)",
    ("MGEX", "Wheat (HRS)"): "Wheat (HRS)",
}


def next_contracts(
    symbol_root: str,
    months: tuple[int, ...],
    ref: date,
    count: int = 5,
) -> list[dict[str, Any]]:
    """Next ``count`` contract months on/after ``ref`` (structure only)."""
    contracts: list[dict[str, Any]] = []
    year, month = ref.year, ref.month
    while len(contracts) < count:
        if month in months:
            code = _MONTH_CODES[month]
            contracts.append(
                {
                    "symbol": f"{symbol_root}{code}{str(year)[-2:]}",
                    "contract_month": f"{_MONTH_NAMES[month]} {year}",
                    "month_code": code,
                    "year": year,
                    "price": None,
                    "change": None,
                    "settle": None,
                    "as_of": None,
                    "source": None,
                }
            )
        month += 1
        if month > 12:
            month = 1
            year += 1
    return contracts


def contracts_in_horizon(
    symbol_root: str,
    months: tuple[int, ...],
    ref: date,
    horizon_months: int = STRIP_HORIZON_MONTHS,
) -> list[dict[str, Any]]:
    """Every listed contract month with delivery inside the next
    ``horizon_months`` calendar months starting at ``ref``'s month
    (structure only). From December 2026 with a 16-month horizon:
    corn 7, soybeans 9, each wheat 7, meal/oil 10 each."""
    contracts: list[dict[str, Any]] = []
    year, month = ref.year, ref.month
    for _ in range(horizon_months):
        if month in months:
            code = _MONTH_CODES[month]
            contracts.append(
                {
                    "symbol": f"{symbol_root}{code}{str(year)[-2:]}",
                    "contract_month": f"{_MONTH_NAMES[month]} {year}",
                    "month_code": code,
                    "year": year,
                    "price": None,
                    "change": None,
                    "settle": None,
                    "as_of": None,
                    "source": None,
                }
            )
        month += 1
        if month > 12:
            month = 1
            year += 1
    return contracts


def _prices_by_symbol(
    payload: dict[str, Any], *, default_source: str | None = None
) -> dict[str, dict[str, Any]]:
    """Symbol -> {price, change, source} for a payload's rows.

    Works for both payload shapes: AMS settlements rows (no
    per-contract change/source — change stays None, source is the
    payload's source) and scraped rows (change and source per
    contract). Meal/oil map through _SETTLEMENT_COMMODITY_MAP.
    """
    root_by_label = {row[0]: row[2] for row in STRIP_COMMODITIES}
    by_symbol: dict[str, dict[str, Any]] = {}
    for row in payload.get("rows", []) or []:
        label = _SETTLEMENT_COMMODITY_MAP.get(
            (row.get("exchange"), row.get("commodity"))
        )
        if label is None:
            continue
        root = root_by_label[label]
        for contract in row.get("contracts", []) or []:
            month = contract.get("month")
            year = contract.get("year")
            price = contract.get("price")
            if month not in _MONTH_CODES or year is None or price is None:
                continue
            by_symbol[f"{root}{_MONTH_CODES[month]}{str(year)[-2:]}"] = {
                "price": float(price),
                "change": (
                    float(contract["change"])
                    if contract.get("change") is not None
                    else None
                ),
                "source": contract.get("source") or default_source,
            }
    return by_symbol


def _settlements_by_symbol(payload: dict[str, Any]) -> dict[str, float]:
    """Symbol -> settlement price (cents/bu) for the strip's months.

    The AMS-only float map, verbatim from master: the daily market
    report builds its futures section from AMS settlements through
    this (``_prices_by_symbol`` returns dicts with change/source,
    which the report does not want). Kept so the report's import
    survives the scraper branch's ``futures.py`` rework.
    """
    root_by_label = {row[0]: row[2] for row in STRIP_COMMODITIES}
    by_symbol: dict[str, float] = {}
    for row in payload.get("rows", []) or []:
        label = _SETTLEMENT_COMMODITY_MAP.get(
            (row.get("exchange"), row.get("commodity"))
        )
        if label is None:
            continue
        root = root_by_label[label]
        for contract in row.get("contracts", []) or []:
            month = contract.get("month")
            year = contract.get("year")
            price = contract.get("price")
            if month not in _MONTH_CODES or year is None or price is None:
                continue
            by_symbol[f"{root}{_MONTH_CODES[month]}{str(year)[-2:]}"] = float(price)
    return by_symbol


def _commodity_block(
    commodity: str,
    exchange: str,
    symbol_root: str,
    months: tuple[int, ...],
    unit: str,
    currency: str,
    ref: date,
    prices: dict[str, dict[str, Any]] | None = None,
    as_of: str | None = None,
    horizon_months: int | None = STRIP_HORIZON_MONTHS,
) -> dict[str, Any]:
    if horizon_months is None:
        # The canola desk keeps the old front-5 shape.
        contracts = next_contracts(symbol_root, months, ref)
    else:
        contracts = contracts_in_horizon(symbol_root, months, ref, horizon_months)
    for contract in contracts:
        entry = (prices or {}).get(contract["symbol"])
        if entry is not None:
            # Two shapes: the strip passes _prices_by_symbol dicts
            # ({price, change, source}); the daily report passes
            # _settlements_by_symbol floats (price only).
            if isinstance(entry, (int, float)):
                entry = {"price": entry}
            contract["price"] = entry["price"]
            contract["settle"] = entry["price"]
            contract["change"] = entry.get("change")
            contract["source"] = entry.get("source")
            contract["as_of"] = as_of
    return {
        "commodity": commodity,
        "exchange": exchange,
        "symbol_root": symbol_root,
        "unit": unit,
        "currency": currency,
        "contracts": contracts,
    }


def _feed_block(
    note: str = FEED_NOT_WIRED_NOTE,
    feed_status: str = "not_wired",
    delay: str = "10-15 min delayed (once a licensed feed is wired)",
) -> dict[str, Any]:
    return {
        "available": False,
        "feed_status": feed_status,
        "source": None,
        "delay": delay,
        "as_of": None,
        "note": note,
    }


def _ams_feed_block(cached: CachedPayload) -> dict[str, Any]:
    return {
        "available": True,
        "feed_status": "ams_eod",
        "source": cached.payload.get("source"),
        "delay": "End-of-day closing settlements (previous trading day)",
        "as_of": cached.payload.get("as_of"),
        "cache_state": cached.cache_state,
        "note": AMS_EOD_NOTE,
    }


def _scraped_feed_block(cached: CachedPayload) -> dict[str, Any]:
    note = SCRAPED_NOTE
    disagreements = cached.payload.get("disagreements") or []
    if disagreements:
        note += (
            f" {len(disagreements)} contract(s) where two sources "
            "disagreed by more than 0.5% are listed in disagreements; "
            "the price shown is the highest-priority source's (CME first)."
        )
    delay = "Delayed quotes from public quotes pages (10-15 min delayed)"
    # Marketplace rows are 1-hour delayed logged out — say so
    # whenever one wins a contract, instead of letting the
    # 10-15 min label cover it.
    rows = cached.payload.get("rows") or []
    if any(
        contract.get("source") == "Marketplace"
        for row in rows
        for contract in row.get("contracts") or []
    ):
        delay = (
            "Delayed quotes from public quotes pages (10-15 min delayed; "
            "Barchart Marketplace rows delayed 1 hour, logged out)"
        )
    return {
        "available": True,
        "feed_status": "scraped",
        "source": cached.payload.get("source"),
        "sources": cached.payload.get("sources") or [],
        "delay": delay,
        "as_of": cached.payload.get("as_of"),
        "cache_state": cached.cache_state,
        "disagreements": disagreements,
        "note": note,
    }


@router.get("/strip")
def futures_strip(db: Session = Depends(get_db), settlements_only: bool = False):
    # settlements_only=true is the public-page path (Adam, 2026-12-16):
    # prior-day AMS end-of-day settlements only, never the scraped
    # delayed quotes — CME-safe display. Internal callers keep the
    # full strip by omitting the flag.
    ref = date.today()
    feed: dict[str, Any] = _feed_block(
        note=AMS_UNAVAILABLE_NOTE,
        feed_status="ams_unavailable",
        delay="End-of-day closing settlements (previous trading day)",
    )
    prices: dict[str, dict[str, Any]] = {}
    as_of: str | None = None
    # 1. Scraped delayed quotes (16-month horizon, meal/oil
    # included). The route reads the cache ONLY — it never runs
    # the browser live (the API host has no Chromium, and a
    # request must never wait up to 300 s for a scrape). The
    # warmup job populates the row twice daily; a stale row is
    # served labelled stale. When there is no usable scraped row
    # at all, the AMS fallback below runs.
    scraped = None if settlements_only else get_cached(db, dataset=SCRAPED_DATASET, cache_key=SCRAPED_CACHE_KEY)
    if scraped is not None:
        scraped_prices = _prices_by_symbol(
            scraped.payload, default_source=scraped.payload.get("source")
        )
        if scraped_prices:
            feed = _scraped_feed_block(scraped)
            prices = scraped_prices
            as_of = scraped.payload.get("as_of")
    # 2. AMS end-of-day settlements (front months, 6 contracts) —
    # the fallback when the scrape filled nothing.
    if not prices:
        try:
            cached = get_or_fetch(
                db,
                dataset=AMS_SETTLEMENTS_DATASET,
                cache_key=AMS_SETTLEMENTS_CACHE_KEY,
                source=AMS_SETTLEMENTS_SOURCE,
                fetcher=fetch_ams_futures_settlements,
            )
            ams_prices = _prices_by_symbol(
                cached.payload, default_source=cached.payload.get("source")
            )
            if ams_prices:
                feed = _ams_feed_block(cached)
                prices = ams_prices
                as_of = cached.payload.get("as_of")
        except Exception:
            # No cached row and the upstream is down: degrade to the
            # null strip (available: false) rather than failing the page.
            feed = _feed_block(
                note=AMS_UNAVAILABLE_NOTE,
                feed_status="ams_unavailable",
                delay="End-of-day closing settlements (previous trading day)",
            )
            prices = {}
    return {
        **feed,
        "commodities": [
            _commodity_block(
                commodity, exchange, root, months, unit, currency, ref,
                prices, as_of,
            )
            for commodity, exchange, root, months, unit, currency in STRIP_COMMODITIES
        ],
    }


@router.get("/canola")
def canola_desk():
    ref = date.today()
    commodity, exchange, root, months, unit, currency = CANOLA
    return {
        **_feed_block(),
        "desk": "ICE Canola Desk",
        **_commodity_block(commodity, exchange, root, months, unit, currency, ref, horizon_months=None),
        "note": CANOLA_NOT_WIRED_NOTE,
    }
