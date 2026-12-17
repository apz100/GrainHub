"""Futures strip + ICE canola desk tests.

The strip is filled from USDA AMS Futures Settlements, cached in
``research_cache_entries`` (dataset ``ams_futures_settlements``,
key ``latest``). Tests use real SQLite + a ``get_db`` override and
build the cached payload with the real AMS parser on the Iowa
fixture (live prices at capture time, 2026-11-24) — no network,
no API keys. The fetcher is monkeypatched at the route module
except where a test seeds the cache directly. The scraped feed
is monkeypatched OFF in every test here (the AMS path only);
``test_futures_scrape.py`` covers the scraped feed.

Canola stays null: the public ICE settlement file is a 404 and
the AMS block does not cover canola, so the desk is honestly
unavailable in the free build.
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.api.routes.futures as futures_route  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.models.research_cache import ResearchCacheEntry  # noqa: E402
from app.platform.market_data.sources import ams_source  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _iowa_payload() -> dict:
    """Cache payload built by the real parser on the Iowa fixture."""
    text = (FIXTURES / "ams_2850_sample.txt").read_text(encoding="utf-8")
    parsed = ams_source.parse_futures_settlements(text)
    return {
        "as_of": parsed["as_of"],
        "source": "USDA AMS Iowa Daily Cash Grain Bids (ams_2850)",
        "source_report": "ams_iowa",
        "rows": parsed["rows"],
    }


def _session() -> Session:
    # StaticPool + shared thread access: TestClient serves requests
    # from another thread, and an in-memory SQLite database lives
    # per-connection — without this the route sees an empty database.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.tables["research_cache_entries"].create(bind=engine)
    return Session(bind=engine)


def _client(session: Session) -> TestClient:
    app = FastAPI()
    app.include_router(futures_route.router)
    app.dependency_overrides[get_db] = lambda: session
    return TestClient(app)


def _seed(session: Session, payload: dict, *, age_hours: float = 0) -> None:
    entry = ResearchCacheEntry(
        dataset="ams_futures_settlements",
        cache_key="latest",
        payload=payload,
        source="USDA AMS Market News",
        fetched_at=datetime.now(timezone.utc) - timedelta(hours=age_hours),
    )
    session.add(entry)
    session.commit()


def test_next_contracts_for_corn_from_november() -> None:
    contracts = futures_route.next_contracts("ZC", (3, 5, 7, 9, 12), date(2026, 11, 18), count=5)
    assert [c["symbol"] for c in contracts] == [
        "ZCZ26",
        "ZCH27",
        "ZCK27",
        "ZCN27",
        "ZCU27",
    ]
    assert contracts[0]["contract_month"] == "Dec 2026"
    assert all(c["price"] is None and c["change"] is None for c in contracts)


def test_next_contracts_for_canola_uses_ice_months() -> None:
    contracts = futures_route.next_contracts("RS", (1, 3, 5, 7, 11), date(2026, 11, 18), count=4)
    assert [c["symbol"] for c in contracts] == ["RSX26", "RSF27", "RSH27", "RSK27"]
    assert all(c["month_code"] in {"F", "H", "K", "N", "X"} for c in contracts)


def test_strip_serves_cached_settlements_with_real_prices(monkeypatch) -> None:
    session = _session()
    try:
        _seed(session, _iowa_payload())
        # The fetcher must not run on a cache hit.
        monkeypatch.setattr(
            futures_route,
            "fetch_ams_futures_settlements",
            lambda: (_ for _ in ()).throw(AssertionError("cache hit must not fetch")),
        )
        # Freeze "today" at the fixture's era (2026-12-04) so the
        # next-16-months window is stable no matter when tests run.
        frozen = date(2026, 12, 4)

        class _FrozenDate(date):
            @classmethod
            def today(cls):
                return frozen

        monkeypatch.setattr(futures_route, "date", _FrozenDate)
        payload = _client(session).get("/api/futures/strip").json()
        assert payload["available"] is True
        assert payload["feed_status"] == "ams_eod"
        assert payload["cache_state"] == "hit"
        assert payload["as_of"] == "2026-11-24"
        assert payload["source"] == "USDA AMS Iowa Daily Cash Grain Bids (ams_2850)"
        assert "End-of-day" in payload["delay"]
        assert "End-of-day" in payload["note"]

        by_label = {block["commodity"]: block for block in payload["commodities"]}
        assert list(by_label) == [
            "Corn", "Soybeans", "Wheat (SRW)", "Wheat (HRW)", "Wheat (HRS)",
            "Soybean Meal", "Soybean Oil", "Oats",
        ]
        corn = by_label["Corn"]["contracts"]
        assert [(c["symbol"], c["price"]) for c in corn] == [
            ("ZCZ26", 434.00), ("ZCH27", 450.25), ("ZCK27", 459.75),
            ("ZCN27", 467.75), ("ZCU27", 465.25), ("ZCZ27", 479.75), ("ZCH28", 493.50),
        ]
        for contract in corn:
            assert contract["settle"] == contract["price"]
            assert contract["change"] is None  # AMS block publishes no change
            assert contract["as_of"] == "2026-11-24"
            assert contract["source"] == "USDA AMS Iowa Daily Cash Grain Bids (ams_2850)"
        soy = by_label["Soybeans"]["contracts"]
        assert [(c["symbol"], c["price"]) for c in soy] == [
            ("ZSF27", 1234.00), ("ZSH27", 1237.25), ("ZSK27", 1243.00),
            ("ZSN27", 1247.50), ("ZSQ27", 1228.75), ("ZSU27", 1191.50), ("ZSX27", 1184.50),
            ("ZSF28", None), ("ZSH28", None),  # past the AMS block's 7 months
        ]
        assert by_label["Wheat (SRW)"]["contracts"][0]["price"] == 569.75
        assert by_label["Wheat (HRW)"]["contracts"][0]["price"] == 612.50
        assert by_label["Wheat (HRS)"]["contracts"][0]["price"] == 636.75
        assert by_label["Oats"]["contracts"][0]["price"] == 362.00
        # Meal/oil are not in the AMS block: null across the horizon.
        assert len(by_label["Soybean Meal"]["contracts"]) == 11
        assert all(c["price"] is None for c in by_label["Soybean Meal"]["contracts"])
        assert all(c["price"] is None for c in by_label["Soybean Oil"]["contracts"])
    finally:
        session.close()


def test_strip_fetches_when_cache_empty_and_then_hits(monkeypatch) -> None:
    session = _session()
    calls = {"n": 0}
    try:
        def fetcher():
            calls["n"] += 1
            return _iowa_payload()

        monkeypatch.setattr(futures_route, "fetch_ams_futures_settlements", fetcher)
        client = _client(session)
        first = client.get("/api/futures/strip").json()
        assert first["available"] is True
        assert first["cache_state"] == "fetched"
        assert calls["n"] == 1
        second = client.get("/api/futures/strip").json()
        assert second["cache_state"] == "hit"
        assert calls["n"] == 1  # fresh row is never re-fetched
        assert second["commodities"] == first["commodities"]
        assert second["as_of"] == "2026-11-24"
    finally:
        session.close()


def test_strip_degrades_to_nulls_when_fetch_fails(monkeypatch) -> None:
    session = _session()
    try:
        def boom():
            raise RuntimeError("ams.usda.gov down")

        monkeypatch.setattr(futures_route, "fetch_ams_futures_settlements", boom)
        payload = _client(session).get("/api/futures/strip").json()
        # No cached row and the upstream down: honest nulls, no 500.
        assert payload["available"] is False
        assert payload["feed_status"] == "ams_unavailable"
        assert payload["as_of"] is None
        assert payload["source"] is None
        assert "temporarily unavailable" in payload["note"]
        assert "End-of-day" in payload["delay"]
        names = [block["commodity"] for block in payload["commodities"]]
        assert names == [row[0] for row in futures_route.STRIP_COMMODITIES]
        expected_counts = {
            "Corn": 7, "Soybeans": 9, "Wheat (SRW)": 7, "Wheat (HRW)": 7,
            "Wheat (HRS)": 7, "Soybean Meal": 11, "Soybean Oil": 11, "Oats": 7,
        }
        for block in payload["commodities"]:
            assert len(block["contracts"]) == expected_counts[block["commodity"]]
            for contract in block["contracts"]:
                assert contract["price"] is None
                assert contract["settle"] is None
                assert contract["change"] is None
    finally:
        session.close()


def test_strip_serves_stale_cache_when_fetch_fails(monkeypatch) -> None:
    session = _session()
    try:
        _seed(session, _iowa_payload(), age_hours=48)  # past the 24 h TTL
        monkeypatch.setattr(
            futures_route,
            "fetch_ams_futures_settlements",
            lambda: (_ for _ in ()).throw(RuntimeError("ams.usda.gov down")),
        )
        payload = _client(session).get("/api/futures/strip").json()
        # A stale row beats no data — labelled stale, dated 11/24.
        assert payload["available"] is True
        assert payload["cache_state"] == "stale"
        assert payload["as_of"] == "2026-11-24"
        assert payload["commodities"][0]["contracts"][0]["price"] == 434.00
    finally:
        session.close()


def test_strip_contract_months_are_not_in_the_past(monkeypatch) -> None:
    session = _session()
    try:
        _seed(session, _iowa_payload())
        monkeypatch.setattr(
            futures_route,
            "fetch_ams_futures_settlements",
            lambda: (_ for _ in ()).throw(AssertionError("cache hit must not fetch")),
        )
        payload = _client(session).get("/api/futures/strip").json()
        today = date.today()
        for block in payload["commodities"]:
            for contract in block["contracts"]:
                year = contract["year"]
                month_name = contract["contract_month"].split()[0]
                month = {
                    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
                    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
                }[month_name]
                assert (year, month) >= (today.year, today.month)
    finally:
        session.close()


def test_canola_desk_is_ice_with_null_prices() -> None:
    session = _session()
    try:
        payload = _client(session).get("/api/futures/canola").json()
        assert payload["desk"] == "ICE Canola Desk"
        assert payload["commodity"] == "Canola"
        assert payload["exchange"] == "ICE Futures Canada"
        assert payload["symbol_root"] == "RS"
        assert payload["unit"] == "CAD/tonne"
        assert payload["currency"] == "CAD"
        assert payload["available"] is False
        assert payload["feed_status"] == "not_wired"
        assert "404" in payload["note"]
        assert "ICE" in payload["note"]
        assert len(payload["contracts"]) == 5
        assert all(c["price"] is None for c in payload["contracts"])
        assert all(c["month_code"] in {"F", "H", "K", "N", "X"} for c in payload["contracts"])
    finally:
        session.close()


def test_canola_definition_matches_expected_months() -> None:
    _commodity, exchange, root, months, _unit, _currency = futures_route.CANOLA
    assert exchange == "ICE Futures Canada"
    assert root == "RS"
    assert months == (1, 3, 5, 7, 11)


def test_settlements_by_symbol_and_float_block_for_daily_report() -> None:
    # Rebase regression (Dec 6): master's daily report imports
    # _settlements_by_symbol (AMS-only float map) and passes it to
    # _commodity_block, while the scraper branch's futures.py had
    # replaced that helper with _prices_by_symbol (dicts) — the
    # rebase applied cleanly but collection failed on the import,
    # and a bare restore would have crashed _commodity_block on
    # entry["price"] for a float. Both shapes must work.
    payload = _iowa_payload()
    by_symbol = futures_route._settlements_by_symbol(payload)
    assert by_symbol
    assert all(isinstance(price, float) for price in by_symbol.values())
    by_dict = futures_route._prices_by_symbol(payload)
    assert by_symbol["ZCZ26"] == by_dict["ZCZ26"]["price"]
    block = futures_route._commodity_block(
        "Corn", "CBOT", "ZC", (3, 5, 7, 9, 12), "cents/bushel", "USD",
        date(2026, 12, 4), by_symbol, "2026-12-04",
    )
    front = block["contracts"][0]
    assert front["symbol"] == "ZCZ26"
    assert front["price"] == by_symbol["ZCZ26"]
    assert front["settle"] == by_symbol["ZCZ26"]
    assert front["change"] is None
    assert front["source"] is None
    # The strip's dict shape still works through the same block.
    block2 = futures_route._commodity_block(
        "Corn", "CBOT", "ZC", (3, 5, 7, 9, 12), "cents/bushel", "USD",
        date(2026, 12, 4), by_dict, "2026-12-04",
    )
    assert block2["contracts"][0]["price"] == by_symbol["ZCZ26"]


def test_strip_settlements_only_skips_scraped_quotes(monkeypatch) -> None:
    """Public page path: prior-day AMS settlements, never delayed scrapes."""
    session = _session()
    try:
        _seed(session, _iowa_payload())
        scraped = ResearchCacheEntry(
            dataset="scraped_futures_strip",
            cache_key="latest",
            payload={
                "as_of": "2026-12-04",
                "source": "FMN",
                "sources": ["FMN"],
                "rows": [{
                    "commodity": "Corn",
                    "contracts": [{"symbol": "ZCZ26", "price": 999.0, "source": "FMN"}],
                }],
                "disagreements": [],
            },
            source="scrape",
            fetched_at=datetime.now(timezone.utc),
        )
        session.add(scraped)
        session.commit()
        monkeypatch.setattr(
            futures_route,
            "fetch_ams_futures_settlements",
            lambda: (_ for _ in ()).throw(AssertionError("cache hit must not fetch")),
        )
        frozen = date(2026, 12, 4)

        class _FrozenDate(date):
            @classmethod
            def today(cls):
                return frozen

        monkeypatch.setattr(futures_route, "date", _FrozenDate)
        payload = _client(session).get(
            "/api/futures/strip", params={"settlements_only": "true"}
        ).json()
        assert payload["feed_status"] == "ams_eod"
        assert "End-of-day" in payload["delay"]
        corn = {b["commodity"]: b for b in payload["commodities"]}["Corn"]["contracts"]
        assert corn[0]["price"] == 434.00  # AMS settle, not the 999 scrape
    finally:
        session.close()
