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
from app.services.research_cache import CachedPayload, get_or_fetch

router = APIRouter(prefix="/api/futures", tags=["futures"])

AMS_SETTLEMENTS_DATASET = "ams_futures_settlements"
AMS_SETTLEMENTS_CACHE_KEY = "latest"
AMS_SETTLEMENTS_SOURCE = "USDA AMS Market News"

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
STRIP_COMMODITIES: tuple[tuple[str, str, str, tuple[int, ...], str, str], ...] = (
    ("Corn", "CBOT", "ZC", (3, 5, 7, 9, 12), "cents/bushel", "USD"),
    ("Soybeans", "CBOT", "ZS", (1, 3, 5, 7, 8, 9, 11), "cents/bushel", "USD"),
    ("Wheat (SRW)", "CBOT", "ZW", (3, 5, 7, 9, 12), "cents/bushel", "USD"),
    ("Wheat (HRW)", "KCBT", "KE", (3, 5, 7, 9, 12), "cents/bushel", "USD"),
    ("Wheat (HRS)", "MGEX", "MWE", (3, 5, 7, 9, 12), "cents/bushel", "USD"),
    ("Oats", "CBOT", "ZO", (3, 5, 7, 9, 12), "cents/bushel", "USD"),
)

CANOLA = ("Canola", "ICE Futures Canada", "RS", (1, 3, 5, 7, 11), "CAD/tonne", "CAD")

# (AMS exchange, AMS commodity) -> strip commodity label. Only the
# six published pairs are mapped; anything else in a settlements
# block is ignored here (never guessed).
_SETTLEMENT_COMMODITY_MAP: dict[tuple[str, str], str] = {
    ("CBOT", "Corn"): "Corn",
    ("CBOT", "Soybeans"): "Soybeans",
    ("CBOT", "Wheat"): "Wheat (SRW)",
    ("CBOT", "White Oats"): "Oats",
    ("KCBT", "Wheat"): "Wheat (HRW)",
    ("MGE", "Wheat"): "Wheat (HRS)",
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
                }
            )
        month += 1
        if month > 12:
            month = 1
            year += 1
    return contracts


def _settlements_by_symbol(payload: dict[str, Any]) -> dict[str, float]:
    """Symbol -> settlement price (cents/bu) for the strip's months."""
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
    settlements: dict[str, float] | None = None,
    as_of: str | None = None,
) -> dict[str, Any]:
    contracts = next_contracts(symbol_root, months, ref)
    for contract in contracts:
        price = (settlements or {}).get(contract["symbol"])
        if price is not None:
            contract["price"] = price
            contract["settle"] = price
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


@router.get("/strip")
def futures_strip(db: Session = Depends(get_db)):
    ref = date.today()
    feed: dict[str, Any] = _feed_block(
        note=AMS_UNAVAILABLE_NOTE,
        feed_status="ams_unavailable",
        delay="End-of-day closing settlements (previous trading day)",
    )
    settlements: dict[str, float] = {}
    as_of: str | None = None
    try:
        cached = get_or_fetch(
            db,
            dataset=AMS_SETTLEMENTS_DATASET,
            cache_key=AMS_SETTLEMENTS_CACHE_KEY,
            source=AMS_SETTLEMENTS_SOURCE,
            fetcher=fetch_ams_futures_settlements,
        )
        by_symbol = _settlements_by_symbol(cached.payload)
        if by_symbol:
            feed = _ams_feed_block(cached)
            settlements = by_symbol
            as_of = cached.payload.get("as_of")
    except Exception:
        # No cached row and the upstream is down: degrade to the
        # null strip (available: false) rather than failing the page.
        feed = _feed_block(
            note=AMS_UNAVAILABLE_NOTE,
            feed_status="ams_unavailable",
            delay="End-of-day closing settlements (previous trading day)",
        )
        settlements = {}
    return {
        **feed,
        "commodities": [
            _commodity_block(
                commodity, exchange, root, months, unit, currency, ref,
                settlements, as_of,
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
        **_commodity_block(commodity, exchange, root, months, unit, currency, ref),
        "note": CANOLA_NOT_WIRED_NOTE,
    }
