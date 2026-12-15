"""Scheduled USDA research-cache warmup job (app/jobs/warm_research_cache).

The job must write exactly the cache rows the research routes read:
same datasets, same cache keys, same decoded payloads. The strongest
check here is the route-equivalence test — after a warmup with mocked
upstream fetchers, the real routes answer from cache ("hit") with the
upstream fetchers replaced by tripwires, so any miss would fail loudly
instead of reaching the network. No network and no API keys are used.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.api.routes.futures as futures_route  # noqa: E402
import app.api.routes.research as research_route  # noqa: E402
import app.jobs.warm_research_cache as warmup  # noqa: E402
from app.core.request_context import RequestContext, get_request_context  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.models.research_cache import ResearchCacheEntry  # noqa: E402
from app.platform.market_data.sources import ams_source  # noqa: E402
from app.services.research import ResearchKeyRequired, ResearchUpstreamError  # noqa: E402

ORG_ID = uuid.uuid4()
YEAR = 2026

WORLD_ROWS = [
    {
        "attributeId": 28, "calendarYear": 2026, "commodityCode": "0440000",
        "countryCode": "00", "marketYear": "2026", "month": "11",
        "unitId": 8, "value": 1291550.0,
    },
    {
        "attributeId": 176, "calendarYear": 2026, "commodityCode": "0440000",
        "countryCode": "00", "marketYear": "2026", "month": "11",
        "unitId": 8, "value": 281938.0,
    },
]

COUNTRY_ROWS = [
    {
        "attributeId": 28, "calendarYear": 2026, "commodityCode": "0440000",
        "countryCode": "BR", "marketYear": "2026", "month": "11",
        "unitId": 8, "value": 141000.0,
    },
]

EXPORT_SALES_ROWS = [
    {
        "commodity": "Corn", "type": None, "country": "Brazil",
        "metric": "net_sales", "value": "100", "unit": "Metric Tons",
        "week_ending": "2026-11-26", "marketing_year": "2026/2027",
        "source": "USDA FAS Export Sales",
    },
]

EXPORT_INSPECTIONS_ROWS = [
    {
        "commodity": "Corn", "metric": "week_current", "value": "704960",
        "unit": "metric tons", "week_ending": "2026-11-26",
        "section": "summary", "source": "USDA AMS Export Grain Inspections",
    },
]

CROP_PROGRESS_ROWS = [
    {
        "commodity": "Corn", "metric": "harvested", "state": "Iowa",
        "value": "96", "value_previous_week": "92", "unit": "percent",
        "week_ending": "2026-11-29", "source": "USDA NASS Crop Progress",
    },
]

EXPECTED_KEYS = {
    ("fas_psd_attributes", "all"),
    ("fas_psd_units", "all"),
    ("fas_psd_countries", "all"),
    ("fas_psd_world", "0440000/2026"),
    ("fas_psd_world", "2222000/2026"),
    ("fas_psd_world", "0410000/2026"),
    ("fas_psd_world", "0430000/2026"),
    ("fas_psd_world", "0452000/2026"),
    ("fas_psd_world", "0459200/2026"),
    ("fas_psd_world", "0422110/2026"),
    ("fas_psd_country", "0440000/2026/all"),
    ("fas_psd_country", "2222000/2026/all"),
    ("fas_psd_country", "0410000/2026/all"),
    ("fas_psd_country", "0430000/2026/all"),
    ("fas_psd_country", "0452000/2026/all"),
    ("fas_psd_country", "0459200/2026/all"),
    ("fas_psd_country", "0422110/2026/all"),
    ("fas_psd_commodities", "0440000"),
    ("fas_psd_commodities", "2222000"),
    ("fas_psd_commodities", "0410000"),
    ("fas_psd_commodities", "0430000"),
    ("fas_psd_commodities", "0452000"),
    ("fas_psd_commodities", "0459200"),
    ("fas_psd_commodities", "0422110"),
    ("nass_series", "CORN/2026"),
    ("nass_series", "SOYBEANS/2026"),
    ("nass_series", "WHEAT/2026"),
    ("nass_series", "BARLEY/2026"),
    ("nass_series", "OATS/2026"),
    ("nass_series", "SORGHUM/2026"),
    ("nass_series", "RICE/2026"),
    # NASS acreage (2026-12-08): planted / harvested rows filtered
    # out of the series above — one target per commodity, derived
    # from the cached series row, never a second upstream call.
    ("nass_acreage", "CORN/2026"),
    ("nass_acreage", "SOYBEANS/2026"),
    ("nass_acreage", "WHEAT/2026"),
    ("nass_acreage", "BARLEY/2026"),
    ("nass_acreage", "OATS/2026"),
    ("nass_acreage", "SORGHUM/2026"),
    ("nass_acreage", "RICE/2026"),
    ("fas_export_sales", "latest"),
    ("export_inspections", "latest"),
    ("crop_progress", "latest"),
    ("wasde_latest", "latest"),
    ("cot_disaggregated", "latest"),
    ("ams_futures_settlements", "latest"),
    # Slice 3 (2026-12-06). Ethanol is key-gated and the test env
    # has no EIA key, so it is not a warm target here.
    ("research_news", "latest"),
    ("research_drought", "latest"),
    ("research_barge", "latest"),
    ("research_river_levels", "latest"),
}


def _session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.tables["research_cache_entries"].create(bind=engine)
    Base.metadata.tables["subscriptions"].create(bind=engine)
    session = Session(bind=engine)
    # Paywall: the depth routes are Research Pro, so seed an active
    # Grower subscription for the test org.
    from app.models.subscription import Subscription

    session.add(
        Subscription(org_id=ORG_ID, pro=True, research=True, bundle="grower", status="active")
    )
    session.commit()
    return session


def _nass_raw(commodity: str, count: int = 3) -> list[dict]:
    """Mock NASS series: yield rows plus acreage rows and a decoy.

    ``count`` yield rows, then one planted-ACRES row (IOWA), one
    harvested-ACRES row (US TOTAL) and one biotech-% decoy that
    shares the AREA PLANTED category — so the acreage target has
    something real to filter (2 rows) and something to exclude.
    """
    rows = [
        {
            "commodity_desc": commodity, "statisticcat_desc": "YIELD",
            "short_desc": f"{commodity} - YIELD, MEASURED IN BU / ACRE",
            "year": YEAR, "state_name": "IOWA", "county_name": "",
            "Value": "179.6", "unit_desc": "BU / ACRE",
        }
        for _ in range(count)
    ]
    rows.extend(
        [
            {
                "commodity_desc": commodity, "statisticcat_desc": "AREA PLANTED",
                "short_desc": f"{commodity} - ACRES PLANTED",
                "year": YEAR, "state_name": "IOWA", "county_name": "",
                "Value": "1,000", "unit_desc": "ACRES",
            },
            {
                "commodity_desc": commodity, "statisticcat_desc": "AREA HARVESTED",
                "short_desc": f"{commodity} - ACRES HARVESTED",
                "year": YEAR, "state_name": "US TOTAL", "county_name": "",
                "Value": "900", "unit_desc": "ACRES",
            },
            {
                "commodity_desc": commodity, "statisticcat_desc": "AREA PLANTED",
                "short_desc": f"{commodity}, BIOTECH - AREA PLANTED, MEASURED IN PCT BY TYPE",
                "year": YEAR, "state_name": "IOWA", "county_name": "",
                "Value": "92", "unit_desc": "PCT BY TYPE",
            },
        ]
    )
    return rows


def _settlements_payload() -> dict:
    """AMS settlements cache payload, built by the real parser on
    the Iowa fixture (live prices at capture time, 2026-11-24)."""
    text = (
        Path(__file__).resolve().parent / "fixtures" / "ams_2850_sample.txt"
    ).read_text(encoding="utf-8")
    parsed = ams_source.parse_futures_settlements(text)
    return {
        "as_of": parsed["as_of"],
        "source": "USDA AMS Iowa Daily Cash Grain Bids (ams_2850)",
        "source_report": "ams_iowa",
        "rows": parsed["rows"],
    }


def _patch_fetchers(monkeypatch, *, calls: dict | None = None):
    """Mock upstream fetchers at the job module; optionally count calls."""
    def counted(name):
        def wrap(fn):
            def inner(*args, **kwargs):
                if calls is not None:
                    calls[name] = calls.get(name, 0) + 1
                return fn(*args, **kwargs)
            return inner
        return wrap

    monkeypatch.setattr(
        warmup, "fetch_fas_psd_world",
        counted("world")(lambda **kw: WORLD_ROWS),
    )
    monkeypatch.setattr(
        warmup, "fetch_fas_psd_country",
        counted("country")(lambda **kw: COUNTRY_ROWS),
    )
    monkeypatch.setattr(
        warmup, "fetch_fas_psd_attribute_names",
        counted("attributes")(lambda **kw: {28: "Production", 176: "Ending Stocks"}),
    )
    monkeypatch.setattr(
        warmup, "fetch_fas_psd_unit_names",
        counted("units")(lambda **kw: {8: "1000 MT"}),
    )
    monkeypatch.setattr(
        warmup, "fetch_fas_psd_country_names",
        counted("countries")(lambda **kw: {"BR": "Brazil"}),
    )
    monkeypatch.setattr(
        warmup, "fetch_fas_psd",
        counted("commodities")(lambda **kw: [{"commodityCode": kw.get("commodity_code")}]),
    )
    monkeypatch.setattr(
        warmup, "fetch_nass_quick_stats",
        counted("nass")(lambda **kw: _nass_raw(str(kw.get("commodity", "CORN")))),
    )
    monkeypatch.setattr(
        warmup, "fetch_export_sales",
        counted("export_sales")(lambda: EXPORT_SALES_ROWS),
    )
    monkeypatch.setattr(
        warmup, "fetch_export_inspections",
        counted("inspections")(lambda: EXPORT_INSPECTIONS_ROWS),
    )
    monkeypatch.setattr(
        warmup, "fetch_crop_progress",
        counted("crop_progress")(lambda: CROP_PROGRESS_ROWS),
    )
    monkeypatch.setattr(
        warmup, "fetch_wasde_latest",
        counted("wasde")(lambda: {"rows": [{"commodity": "Corn", "value": "1858"}],
                                  "report_month": "December 2026", "source_url": "x"}),
    )
    monkeypatch.setattr(
        warmup, "fetch_commitments_of_traders_disaggregated",
        counted("cot_disaggregated")(
            lambda: [{"commodity": "Corn", "metric": "open_interest", "value": "2231256",
                      "unit": "contracts", "report_date": "2026-12-01",
                      "market": "CORN - CHICAGO BOARD OF TRADE",
                      "source": "CFTC Commitments of Traders (Disaggregated)"}]
        ),
    )
    monkeypatch.setattr(
        warmup, "fetch_ams_futures_settlements",
        counted("settlements")(lambda: _settlements_payload()),
    )
    # Slice 3 fetchers (2026-12-06): small valid payloads; the
    # warmup only stores them, so shape beyond "a dict" is not
    # asserted here — the parsers have their own tests.
    monkeypatch.setattr(
        warmup, "fetch_nass_news",
        counted("news")(
            lambda **kw: {"items": [], "count": 0, "grain_related_count": 0,
                          "source": "USDA NASS Newsroom", "feed_url": "https://example.invalid/rss"}
        ),
    )
    monkeypatch.setattr(
        warmup, "fetch_drought",
        counted("drought")(lambda: {"map_date": "2026-12-01", "states": [],
                                    "national": None, "failed_states": []}),
    )
    monkeypatch.setattr(
        warmup, "fetch_barge",
        counted("barge")(lambda: {"week_ending": "2026-12-01", "rates": [],
                                  "movements": [], "unavailable": []}),
    )
    monkeypatch.setattr(
        warmup, "fetch_river_levels",
        counted("rivers")(lambda: {"gauges": [], "unavailable": []}),
    )
    # The scraped strip launches a real browser and scrapes live
    # quotes pages — it must never run in these tests (this file's
    # contract is "no network"). In production the warmup runs it
    # last and a failure is recorded, never fatal; here it fails
    # fast, exactly as it does on a host without Chromium, so the
    # strip row is never warmed and the counts above hold.
    monkeypatch.setattr(
        warmup, "fetch_scraped_futures_strip",
        lambda: (_ for _ in ()).throw(
            ResearchUpstreamError("no Chromium in tests")
        ),
    )


def _run(monkeypatch, session: Session, **kwargs) -> int:
    monkeypatch.setattr(warmup, "get_sessionmaker", lambda: lambda: session)
    return warmup.run_once(year=YEAR, **kwargs)


def _keys(session: Session) -> set[tuple[str, str]]:
    return {
        (row.dataset, row.cache_key)
        for row in session.query(ResearchCacheEntry).all()
    }


def test_warmup_writes_all_expected_rows(monkeypatch) -> None:
    session = _session()
    try:
        _patch_fetchers(monkeypatch)
        assert _run(monkeypatch, session) == 0
        assert _keys(session) == EXPECTED_KEYS
        assert session.query(ResearchCacheEntry).count() == 48

        world = session.query(ResearchCacheEntry).filter_by(
            dataset="fas_psd_world", cache_key="0440000/2026"
        ).one()
        metrics = {row["metric"]: row["value"] for row in world.payload["rows"]}
        assert metrics == {"Production": 1291550.0, "Ending Stocks": 281938.0}
        assert world.payload["rows"][0]["unit"] == "1000 MT"

        country = session.query(ResearchCacheEntry).filter_by(
            dataset="fas_psd_country", cache_key="0440000/2026/all"
        ).one()
        assert country.payload["rows"][0]["country"] == "Brazil"
        assert country.payload["rows"][0]["country_code"] == "BR"
        assert country.payload["rows"][0]["value"] == 141000.0

        sales = session.query(ResearchCacheEntry).filter_by(
            dataset="fas_export_sales", cache_key="latest"
        ).one()
        assert sales.payload["rows"][0]["country"] == "Brazil"

        inspections = session.query(ResearchCacheEntry).filter_by(
            dataset="export_inspections", cache_key="latest"
        ).one()
        assert inspections.payload["rows"][0]["value"] == "704960"

        progress = session.query(ResearchCacheEntry).filter_by(
            dataset="crop_progress", cache_key="latest"
        ).one()
        assert progress.payload["rows"][0]["state"] == "Iowa"

        cot = session.query(ResearchCacheEntry).filter_by(
            dataset="cot_disaggregated", cache_key="latest"
        ).one()
        assert cot.payload["rows"][0]["commodity"] == "Corn"
        assert cot.payload["rows"][0]["value"] == "2231256"

        nass = session.query(ResearchCacheEntry).filter_by(
            dataset="nass_series", cache_key="CORN/2026"
        ).one()
        assert nass.payload["total_records"] == 6
        assert nass.payload["records"][0]["commodity"] == "CORN"

        # Acreage is derived from that series row: the planted +
        # harvested ACRES rows, never the yield rows or the PCT decoy.
        acreage = session.query(ResearchCacheEntry).filter_by(
            dataset="nass_acreage", cache_key="CORN/2026"
        ).one()
        assert acreage.payload["total_records"] == 2
        assert {row["measure"] for row in acreage.payload["records"]} == {
            "planted",
            "harvested",
        }
        assert all(row["unit"] == "ACRES" for row in acreage.payload["records"])
        assert acreage.payload["records"][0]["state"] == "IOWA"

        settlements = session.query(ResearchCacheEntry).filter_by(
            dataset="ams_futures_settlements", cache_key="latest"
        ).one()
        assert settlements.payload["as_of"] == "2026-11-24"
        assert settlements.payload["source_report"] == "ams_iowa"
        assert len(settlements.payload["rows"]) == 6
    finally:
        session.close()


def test_warmup_is_idempotent(monkeypatch) -> None:
    session = _session()
    calls: dict[str, int] = {}
    try:
        _patch_fetchers(monkeypatch, calls=calls)
        assert _run(monkeypatch, session) == 0
        first_calls = dict(calls)
        assert first_calls == {
            "world": 7, "country": 7, "attributes": 1, "units": 1,
            "countries": 1, "commodities": 7, "nass": 7,
            "export_sales": 1, "inspections": 1, "crop_progress": 1, "wasde": 1,
            "cot_disaggregated": 1,
            "settlements": 1, "news": 1, "drought": 1, "barge": 1,
            "rivers": 1,
        }
        assert _run(monkeypatch, session) == 0
        assert calls == first_calls  # fresh rows are never re-fetched
        assert session.query(ResearchCacheEntry).count() == 48
    finally:
        session.close()


def test_warmed_rows_are_what_the_routes_read(monkeypatch) -> None:
    """After warmup, the real routes answer "hit" without upstream."""
    session = _session()
    try:
        _patch_fetchers(monkeypatch)
        assert _run(monkeypatch, session) == 0

        def tripwire(*args, **kwargs):
            raise AssertionError("route must not call upstream after warmup")

        monkeypatch.setattr(research_route, "fetch_fas_psd_world", tripwire)
        monkeypatch.setattr(research_route, "fetch_fas_psd_country", tripwire)
        monkeypatch.setattr(research_route, "fetch_fas_psd_attribute_names", tripwire)
        monkeypatch.setattr(research_route, "fetch_fas_psd_unit_names", tripwire)
        monkeypatch.setattr(research_route, "fetch_fas_psd_country_names", tripwire)
        monkeypatch.setattr(research_route, "fetch_nass_quick_stats", tripwire)
        monkeypatch.setattr(research_route, "fetch_export_sales", tripwire)
        monkeypatch.setattr(research_route, "fetch_export_inspections", tripwire)
        monkeypatch.setattr(research_route, "fetch_crop_progress", tripwire)
        monkeypatch.setattr(
            research_route, "fetch_commitments_of_traders_disaggregated", tripwire
        )
        monkeypatch.setattr(
            futures_route, "fetch_ams_futures_settlements", tripwire
        )

        app = FastAPI()
        app.include_router(research_route.router)
        app.include_router(futures_route.router)
        app.dependency_overrides[get_db] = lambda: session
        app.dependency_overrides[get_request_context] = lambda: RequestContext(
            org_id=ORG_ID, user_email="test@example.com", user_role="admin"
        )
        client = TestClient(app)

        world = client.get("/api/research/fas-psd/world?commodity_code=0440000&year=2026")
        assert world.status_code == 200
        assert world.json()["cache"]["state"] == "hit"
        metrics = {row["metric"]: row["value"] for row in world.json()["rows"]}
        assert metrics == {"Production": 1291550.0, "Ending Stocks": 281938.0}

        country = client.get("/api/research/fas-psd/country?commodity_code=0440000&year=2026&country=BR")
        assert country.status_code == 200
        assert country.json()["cache"]["state"] == "hit"
        assert [row["country"] for row in country.json()["rows"]] == ["Brazil"]
        assert country.json()["rows"][0]["value"] == 141000.0

        sales = client.get("/api/research/export-sales")
        assert sales.status_code == 200
        assert sales.json()["cache"]["state"] == "hit"
        assert sales.json()["rows"][0]["country"] == "Brazil"

        inspections = client.get("/api/research/export-inspections")
        assert inspections.status_code == 200
        assert inspections.json()["cache"]["state"] == "hit"
        assert inspections.json()["rows"][0]["value"] == "704960"

        progress = client.get("/api/research/crop-progress/latest")
        assert progress.status_code == 200
        assert progress.json()["cache"]["state"] == "hit"
        assert progress.json()["rows"][0]["state"] == "Iowa"

        cot = client.get("/api/research/commitments-of-traders")
        assert cot.status_code == 200
        assert cot.json()["cache"]["state"] == "hit"
        assert cot.json()["rows"][0]["commodity"] == "Corn"
        assert cot.json()["rows"][0]["value"] == "2231256"

        series = client.get("/api/research/nass/series?commodity=CORN&year=2026&limit=5")
        assert series.status_code == 200
        assert series.json()["cache"]["state"] == "hit"
        assert series.json()["total_records"] == 6

        # The acreage route answers from its warmed row too — the
        # upstream tripwire proves no second NASS call is made.
        acres = client.get("/api/research/acreage?commodity=CORN&year=2026")
        assert acres.status_code == 200
        assert acres.json()["cache"]["state"] == "hit"
        assert acres.json()["total_records"] == 2
        assert {row["measure"] for row in acres.json()["records"]} == {
            "planted",
            "harvested",
        }
        iowa = client.get("/api/research/acreage?commodity=CORN&year=2026&state=IOWA")
        assert iowa.status_code == 200
        assert iowa.json()["filtered_records"] == 1
        assert iowa.json()["records"][0]["measure"] == "planted"
        national = client.get(
            "/api/research/acreage?commodity=CORN&year=2026&measure=harvested"
        )
        assert national.status_code == 200
        assert national.json()["filtered_records"] == 1
        assert national.json()["records"][0]["state"] == "US TOTAL"
        bad = client.get("/api/research/acreage?commodity=CORN&year=2026&measure=wrong")
        assert bad.status_code == 400

        # The warmed settlements row is what the futures strip reads:
        # freeze "today" at the fixture's era so the front months are
        # the ones the 11/24 block lists.
        from datetime import date as _date

        frozen = _date(2026, 12, 4)

        class _FrozenDate(_date):
            @classmethod
            def today(cls):
                return frozen

        monkeypatch.setattr(futures_route, "date", _FrozenDate)
        strip = client.get("/api/futures/strip")
        assert strip.status_code == 200
        assert strip.json()["cache_state"] == "hit"
        assert strip.json()["available"] is True
        assert strip.json()["as_of"] == "2026-11-24"
        corn = strip.json()["commodities"][0]["contracts"]
        assert (corn[0]["symbol"], corn[0]["price"]) == ("ZCZ26", 434.00)
    finally:
        session.close()


def test_partial_failure_still_warms_the_rest(monkeypatch) -> None:
    session = _session()
    try:
        _patch_fetchers(monkeypatch)
        monkeypatch.setattr(
            warmup, "fetch_fas_psd_world",
            lambda **kw: (_ for _ in ()).throw(ResearchUpstreamError("FAS down")),
        )
        assert _run(monkeypatch, session) == 0  # some datasets warmed: run succeeds
        keys = _keys(session)
        assert ("fas_psd_world", "0440000/2026") not in keys
        assert len(keys) == 41  # everything except the 7 world tables
    finally:
        session.close()


def test_total_failure_exits_1(monkeypatch) -> None:
    session = _session()
    try:
        def no_key(**kw):
            raise ResearchKeyRequired("no key configured")

        for name in (
            "fetch_fas_psd_world", "fetch_fas_psd_country",
            "fetch_fas_psd_attribute_names", "fetch_fas_psd_unit_names",
            "fetch_fas_psd_country_names", "fetch_fas_psd",
            "fetch_nass_quick_stats", "fetch_export_sales",
            "fetch_export_inspections", "fetch_crop_progress", "fetch_wasde_latest",
            "fetch_commitments_of_traders_disaggregated",
            "fetch_ams_futures_settlements", "fetch_scraped_futures_strip",
            "fetch_nass_news", "fetch_drought", "fetch_barge", "fetch_river_levels",
        ):
            monkeypatch.setattr(warmup, name, no_key)
        assert _run(monkeypatch, session) == 1
        assert session.query(ResearchCacheEntry).count() == 0
    finally:
        session.close()


def test_dry_run_fetches_but_writes_nothing(monkeypatch) -> None:
    session = _session()
    calls: dict[str, int] = {}
    try:
        _patch_fetchers(monkeypatch, calls=calls)
        assert warmup.run_once(year=YEAR, dry_run=True) == 0
        # No cache in dry-run mode, so each world / country fetch
        # resolves the name tables directly (1 target call + 7 world
        # + 7 country calls each for attributes / units; 1 + 7 for
        # the country names).
        assert calls == {
            "world": 7, "country": 7, "attributes": 15, "units": 15,
            "countries": 8, "commodities": 7, "nass": 7,
            "export_sales": 1, "inspections": 1, "crop_progress": 1, "wasde": 1,
            "cot_disaggregated": 1,
            "settlements": 1, "news": 1, "drought": 1, "barge": 1,
            "rivers": 1,
        }
        assert session.query(ResearchCacheEntry).count() == 0
    finally:
        session.close()
