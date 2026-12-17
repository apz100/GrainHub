"""Slice-3 research collectors: news, drought, ethanol, barge, river levels, analysis.

Fixtures are excerpts of the real upstream payloads probed live on
2026-12-06 (``tests/fixtures/research_news/``): the NASS news RSS
(first 5 items of 393), the USDM Iowa statistics response, the USGS
NWIS batch response for the three Mississippi gauges, the EIA v2
production + stocks responses for the U.S. series, and the EVTMS
Gatun PDF text as pypdf extracts it. The GTR XLSX fixtures are
built in-memory with openpyxl using the exact layouts observed in
the live files (Table 9 header rows + location codes; Table 10
Socrata_Data header names). No network and no API keys are involved.
"""

from __future__ import annotations

import json
import sys
import uuid
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.api.routes.research_news as research_news_route  # noqa: E402
from app.core.request_context import RequestContext, get_request_context  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.models.daily_market_report import DailyMarketReport  # noqa: E402
from app.models.research_cache import ResearchCacheEntry  # noqa: E402
from app.services.research import ResearchKeyRequired, ResearchUpstreamError  # noqa: E402
from app.services.research_news import (  # noqa: E402
    build_templated_analysis,
    fetch_drought,
    fetch_ethanol,
    fetch_nass_news,
    parse_eia_series_rows,
    parse_gatun_text,
    parse_gtr_table9_bytes,
    parse_gtr_table10_bytes,
    parse_nass_rss_text,
    parse_nwis_json,
    parse_pegel_measurement,
    parse_usdm_rows,
    EIA_PRODUCTION_SERIES,
    EIA_STOCKS_SERIES,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "research_news"
ORG_ID = uuid.uuid4()


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _fixture_json(name: str):
    return json.loads(_fixture(name))


# ---------------------------------------------------------------------------
# Pure parsers on the real fixtures
# ---------------------------------------------------------------------------


def test_parse_nass_rss_real_feed() -> None:
    items = parse_nass_rss_text(_fixture("nass-news-fixture.xml"), limit=50)
    assert len(items) == 5
    first = items[0]
    assert first["title"].startswith("USDA Requests Producer Input on Organic")
    assert first["link"].startswith("https://www-origin.nass.usda.gov/newsroom/2026/")
    assert first["published"] and first["published"].startswith("2026-12-01")
    assert first["source"] == "USDA NASS Newsroom"
    assert any(item["grain_related"] for item in items)
    # The feed itself is parseable and every kept item has a title + link.
    assert all(item["title"] and item["link"] for item in items)


def test_parse_nass_rss_invalid_xml_raises() -> None:
    with pytest.raises(ResearchUpstreamError):
        parse_nass_rss_text("<rss><channel><item>not closed")


def test_parse_usdm_iowa_real_response() -> None:
    parsed = parse_usdm_rows(_fixture_json("usdm-iowa.json"))
    assert parsed is not None
    # Latest map in the fixture is 2026-12-01 (Iowa: essentially drought-free).
    assert parsed["map_date"] == "2026-12-01"
    assert parsed["none_pct"] == 99.83
    assert parsed["d0_pct"] == 0.17
    assert parsed["d1_or_worse_pct"] == 0.0
    assert parsed["drought_pct"] == 0.17


def test_parse_eia_production_real_response() -> None:
    data = _fixture_json("eia-production.json")["response"]["data"]
    rows = parse_eia_series_rows(
        data, EIA_PRODUCTION_SERIES, metric="production", unit="thousand barrels/day"
    )
    assert len(rows) == 1
    us = rows[0]
    assert us["area"] == "NUS"
    assert us["area_label"] == "U.S."
    # Week ending 2026-11-27: 1,142 thousand barrels/day (matches the
    # public WPSR figure); prior week 1,129.
    assert us["period"] == "2026-11-27"
    assert us["value"] == 1142.0
    assert us["previous_value"] == 1129.0
    assert us["change_pct"] == pytest.approx(1.2, abs=0.1)


def test_parse_eia_stocks_real_response() -> None:
    data = _fixture_json("eia-stocks.json")["response"]["data"]
    rows = parse_eia_series_rows(
        data, EIA_STOCKS_SERIES, metric="stocks", unit="thousand barrels"
    )
    assert len(rows) == 1
    us = rows[0]
    assert us["area"] == "NUS"
    assert us["period"] == "2026-11-27"
    assert us["value"] > 24000  # thousand barrels, late-Nov 2026
    assert us["previous_value"] is not None


def test_parse_gatun_real_pdf_text() -> None:
    parsed = parse_gatun_text(_fixture("gatun-raw.txt"))
    assert parsed is not None
    assert parsed["value_ft"] == 86.4
    assert parsed["observed_date"] == "Dec.06,2026"
    assert parsed["gauge"] == "Gatun Lake"


def test_parse_gatun_without_anchor_returns_none() -> None:
    assert parse_gatun_text("some other PDF text with 86.4 in it") is None


def test_parse_nwis_real_batch_response() -> None:
    readings = parse_nwis_json(_fixture_json("nwis-batch.json"))
    assert len(readings) == 3
    by_site = {r["site_id"]: r for r in readings}
    assert by_site["07010000"]["value_ft"] == 3.73  # St. Louis
    assert by_site["07022000"]["value_ft"] == 12.48  # Thebes
    assert by_site["07374000"]["value_ft"] == 7.59  # Baton Rouge
    assert all(r["river"] == "Mississippi River" for r in readings)


def test_parse_pegel_kaub_measurement() -> None:
    reading = parse_pegel_measurement(
        "Kaub",
        "Rhine",
        {"timestamp": "2026-12-06T18:00:00+01:00", "value": 86.0, "stateMnwMhw": "normal"},
    )
    assert reading is not None
    assert reading["value_cm"] == 86.0
    assert reading["river"] == "Rhine"
    assert reading["observed_at"] == "2026-12-06T18:00:00+01:00"


# ---------------------------------------------------------------------------
# GTR XLSX parsers (minimal workbooks in the live files' layouts)
# ---------------------------------------------------------------------------


def _table9_workbook() -> bytes:
    """Table 9_data layout: title rows, codes row, 'Date' row, weekly rows."""
    import openpyxl

    workbook = openpyxl.Workbook()
    ws = workbook.active
    ws.title = "Table 9_data"
    ws.append(["Barge Spot Rate Quotes - Weekly Average from Survey Quotes"])
    ws.append(["Barge Spot Rate Quotes - Weekly Average from Survey Quotes"])
    ws.append(["All Points", "TWC", "MM", "ILL", "ST LOUIS", "CINC", "LOH", "CAR-MEM", "MEM-SO"])
    ws.append(["Date"])
    # 54 weekly rows ending 2026-12-01, so the year-ago row is exactly
    # 52 rows back (2025-12-02). Last row has TWC 'n/a', as the live file does.
    from datetime import date, timedelta

    base = date(2026, 12, 1)
    for back in range(53, -1, -1):
        day = base - timedelta(days=7 * back)
        values = [600.0 + back, 640.0 + back, 625.0 + back, 515.0 + back,
                  595.0 + back, 595.0 + back, 418.0 + back, 400.0 + back]
        if back == 0:
            values[0] = "n/a"
        ws.append([datetime(day.year, day.month, day.day)] + values)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_parse_gtr_table9_latest_week_with_changes() -> None:
    rows = parse_gtr_table9_bytes(_table9_workbook())
    assert len(rows) == 7  # TWC is 'n/a' on the latest row, so it is skipped
    illinois = next(r for r in rows if r["location_code"] == "ILL")
    assert illinois["location"] == "Illinois River"
    assert illinois["week_ending"] == "2026-12-01"
    assert illinois["rate_pct_of_tariff"] == 625.0
    assert illinois["previous_week_rate"] == 626.0
    assert illinois["change_wow_pct"] == pytest.approx(-0.2, abs=0.05)
    assert illinois["year_ago_rate"] == 677.0
    assert illinois["change_yoy_pct"] == pytest.approx(-7.7, abs=0.1)
    memphis_south = next(r for r in rows if r["location_code"] == "MEM-SO")
    assert memphis_south["location"] == "MEM-SO"  # no verified expansion; code is the label
    assert memphis_south["rate_pct_of_tariff"] == 400.0
    assert memphis_south["year_ago_rate"] == 452.0


def test_parse_gtr_table9_ignores_later_sections() -> None:
    """The live Table 9_data sheet repeats the location codes five
    times side by side (spot rates, 4-wk average, 3-yr average,
    % change vs 3-yr, % change vs last year). A naive whole-row read
    returned 27 "locations" on the first live run (2026-12-06);
    only the first section's codes are the spot rates."""
    import openpyxl

    workbook = openpyxl.Workbook()
    ws = workbook.active
    ws.title = "Table 9_data"
    ws.append(["title"])
    ws.append(["spot rates", None, "4-wk average"])
    ws.append(["All Points", "TWC", "ILL", None, "TWC", "ILL"])
    ws.append(["Date"])
    ws.append([datetime(2026, 11, 24), 700.0, 630.0, None, 690.0, 620.0])
    ws.append([datetime(2026, 12, 1), 710.0, 640.0, None, 695.0, 625.0])
    buffer = BytesIO()
    workbook.save(buffer)
    rows = parse_gtr_table9_bytes(buffer.getvalue())
    assert [r["location_code"] for r in rows] == ["TWC", "ILL"]
    assert rows[1]["rate_pct_of_tariff"] == 640.0  # spot rate, not the 4-wk average


def _table10_workbook() -> bytes:
    """Socrata_Data layout: 'Week Ending' header + commodity columns."""
    import openpyxl

    workbook = openpyxl.Workbook()
    ws = workbook.active
    ws.title = "Socrata_Data"
    ws.append([
        "Week Ending",
        "Corn_Total", "Corn_4_weeks_AVG",
        "Corn_%_Change_thisweek_to_sameweek_lastyear", "Corn_YTD",
        "Wheat_Total", "Wheat_4_weeks_AVG",
        "Wheat_%_Change_thisweek_to_sameweek_lastyear", "Wheat_YTD",
        "Soybean_Total", "Soybean_4_weeks_AVG",
        "Soybean_%_Change_thisweek_to_sameweek_lastyear", "Soybean_YTD",
        "Total_lockTotal", "Total_4_weeks_AVG",
        "Total_%_Change_thisweek_to_sameweek_lastyear", "Total_YTD",
    ])
    # Real values from the live file's last row (week ending 2026-11-28).
    ws.append([
        datetime(2026, 11, 21), 400000, 380000, -10.0, 15000.0,
        1200, 1400, -80.0, 700.0,
        390000, 420000, 40.0, 10500.0,
        791200, 801400, 5.0, 26200.0,
    ])
    ws.append([
        datetime(2026, 11, 28), 412290, 386335, -16.21, 15453.245,
        1402, 1563, -89.99, 729.295,
        403980, 433234.5, 50.78, 11021.876,
        817672, 823220, 7.34, 27312.466,
    ])
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_parse_gtr_table10_latest_week() -> None:
    rows = parse_gtr_table10_bytes(_table10_workbook())
    assert len(rows) == 4
    by_commodity = {r["commodity"]: r for r in rows}
    corn = by_commodity["Corn"]
    assert corn["week_ending"] == "2026-11-28"
    assert corn["tons"] == 412290
    assert corn["four_week_avg_tons"] == 386335
    assert corn["yoy_change_pct"] == pytest.approx(-16.21)
    assert corn["ytd_thousand_tons"] == pytest.approx(15453.245)
    total = by_commodity["All grains"]
    assert total["tons"] == 817672
    assert total["yoy_change_pct"] == pytest.approx(7.34)


# ---------------------------------------------------------------------------
# Fetchers: key gating + monkeypatched HTTP
# ---------------------------------------------------------------------------


def test_fetch_ethanol_without_key_raises_key_required() -> None:
    with pytest.raises(ResearchKeyRequired):
        fetch_ethanol(api_key="")


class _FakeResponse:
    def __init__(self, *, text=None, json_data=None, content=None, status_code=200):
        self.text = text if text is not None else ""
        self._json = json_data
        self.content = content if content is not None else b""
        self.status_code = status_code

    def json(self):
        return self._json


def test_fetch_nass_news_uses_fixture_feed(monkeypatch) -> None:
    import app.services.research_news as news_module

    def _fake_get(url, **kwargs):
        assert "nass.usda.gov/rss/news.xml" in url
        return _FakeResponse(text=_fixture("nass-news-fixture.xml"))

    monkeypatch.setattr(news_module.requests, "get", _fake_get)
    payload = fetch_nass_news(limit=50)
    assert payload["count"] == 5
    assert payload["source"] == "USDA NASS Newsroom"
    assert payload["items"][0]["title"].startswith("USDA Requests Producer Input")


def test_fetch_ethanol_with_key_parses_both_routes(monkeypatch) -> None:
    import app.services.research_news as news_module

    def _fake_get(url, **kwargs):
        assert "DEMO_KEY" not in url
        if "wprode" in url:
            return _FakeResponse(json_data=_fixture_json("eia-production.json"))
        if "wstk" in url:
            return _FakeResponse(json_data=_fixture_json("eia-stocks.json"))
        raise AssertionError(f"unexpected EIA url {url}")

    monkeypatch.setattr(news_module.requests, "get", _fake_get)
    payload = fetch_ethanol(api_key="test-key-not-a-real-key")
    assert payload["as_of"] == "2026-11-27"
    assert payload["production"][0]["value"] == 1142.0
    assert payload["stocks"][0]["value"] > 24000


def test_fetch_drought_uses_usdm_fixture_for_every_state(monkeypatch) -> None:
    import app.services.research_news as news_module

    calls: list[str] = []
    headers_seen: list[dict[str, str]] = []

    def _fake_get(url, **kwargs):
        # The USDM service defaults to XML without an explicit
        # Accept header (verified live 2026-12-06: without it every
        # state fails identically) — so the header is asserted here.
        calls.append(url)
        headers_seen.append(dict(kwargs.get("headers") or {}))
        return _FakeResponse(json_data=_fixture_json("usdm-iowa.json"))

    monkeypatch.setattr(news_module.requests, "get", _fake_get)
    payload = fetch_drought()
    assert payload["map_date"] == "2026-12-01"
    assert len(payload["states"]) == 16
    assert payload["failed_states"] == []
    assert payload["national"]["area"] == "CONUS"
    assert len(calls) == 17  # 16 states + CONUS
    assert all(h.get("Accept") == "application/json" for h in headers_seen)


# ---------------------------------------------------------------------------
# Routes (standalone app, in-memory SQLite, fetchers monkeypatched)
# ---------------------------------------------------------------------------


def _session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.tables["research_cache_entries"].create(bind=engine)
    Base.metadata.tables["daily_market_reports"].create(bind=engine)
    Base.metadata.tables["subscriptions"].create(bind=engine)
    session = Session(bind=engine)
    # Paywall: dataset routes are free (2026-12-15), but /analysis
    # is still Research Pro, so seed an active Grower subscription
    # for the test org.
    from app.models.subscription import Subscription

    session.add(
        Subscription(org_id=ORG_ID, pro=True, research=True, bundle="grower", status="active")
    )
    session.commit()
    return session


def _client(session: Session) -> TestClient:
    app = FastAPI()
    app.include_router(research_news_route.router)
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_request_context] = lambda: RequestContext(
        org_id=ORG_ID, user_email="test@example.com", user_role="admin"
    )
    return TestClient(app)


def test_news_route_serves_cached_items(monkeypatch) -> None:
    session = _session()
    monkeypatch.setattr(
        research_news_route,
        "fetch_nass_news",
        lambda limit=50: {
            "items": [
                {
                    "title": "Test release",
                    "link": "https://example.invalid/x",
                    "published": "2026-12-06T00:00:00+00:00",
                    "summary": "Corn and soybeans.",
                    "grain_related": True,
                    "source": "USDA NASS Newsroom",
                }
            ],
            "count": 1,
            "grain_related_count": 1,
            "source": "USDA NASS Newsroom",
            "feed_url": "https://www.nass.usda.gov/rss/news.xml",
        },
    )
    response = _client(session).get("/api/research/news")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    assert body["items"][0]["title"] == "Test release"
    assert body["cache"]["state"] == "fetched"


def test_drought_barge_river_routes_serve_cached_rows(monkeypatch) -> None:
    session = _session()
    monkeypatch.setattr(
        research_news_route,
        "fetch_drought",
        lambda: {
            "map_date": "2026-12-01",
            "states": [{"state": "IA", "map_date": "2026-12-01", "drought_pct": 0.17}],
            "national": {"map_date": "2026-12-01", "d1_or_worse_pct": 37.83},
            "failed_states": [],
            "source": "U.S. Drought Monitor (UNL / NOAA / USDA)",
            "note": "Percentages are cumulative.",
        },
    )
    monkeypatch.setattr(
        research_news_route,
        "fetch_barge",
        lambda: {
            "week_ending": "2026-12-01",
            "rates": [{"location_code": "ILL", "rate_pct_of_tariff": 627.5,
                       "week_ending": "2026-12-01"}],
            "movements": [{"commodity": "All grains", "tons": 817672,
                           "week_ending": "2026-11-28"}],
            "unavailable": [],
            "source": "USDA AMS Grain Transportation Report",
        },
    )
    monkeypatch.setattr(
        research_news_route,
        "fetch_river_levels",
        lambda: {
            "gauges": [{"gauge": "Kaub", "river": "Rhine", "value_cm": 86.0,
                        "observed_at": "2026-12-06T18:00:00+01:00",
                        "source": "PEGELONLINE (WSV, Germany)"}],
            "unavailable": [],
            "source": "USGS NWIS / PEGELONLINE / Panama Canal Authority",
        },
    )
    client = _client(session)
    drought = client.get("/api/research/drought")
    assert drought.status_code == 200
    assert drought.json()["map_date"] == "2026-12-01"
    assert drought.json()["states"][0]["state"] == "IA"
    barge = client.get("/api/research/barge")
    assert barge.status_code == 200
    assert barge.json()["rates"][0]["rate_pct_of_tariff"] == 627.5
    assert barge.json()["movements"][0]["tons"] == 817672
    rivers = client.get("/api/research/river-levels")
    assert rivers.status_code == 200
    assert rivers.json()["gauges"][0]["value_cm"] == 86.0


def test_warmup_targets_include_ethanol_only_with_key(monkeypatch) -> None:
    import app.jobs.warm_research_cache as warmup

    monkeypatch.setattr(warmup.settings, "eia_api_key", "")
    assert "research_ethanol" not in [
        t.dataset for t in warmup.build_targets(None, 2026, dry_run=True)
    ]
    monkeypatch.setattr(warmup.settings, "eia_api_key", "test-key-not-a-real-key")
    assert "research_ethanol" in [
        t.dataset for t in warmup.build_targets(None, 2026, dry_run=True)
    ]


def test_ethanol_route_is_503_without_key() -> None:
    session = _session()
    response = _client(session).get("/api/research/ethanol")
    assert response.status_code == 503
    assert "EIA" in response.json()["detail"]


def test_analysis_route_from_seeded_caches() -> None:
    session = _session()
    now = datetime.now(timezone.utc)
    seeded = {
        "scraped_futures_strip": {
            "as_of": "2026-12-04",
            "rows": [
                {
                    "exchange": "CBOT",
                    "commodity": "Corn",
                    "contracts": [
                        {"month": 3, "year": 2027, "price": 444.5, "change": 2.25},
                        {"month": 5, "year": 2027, "price": 452.0, "change": 1.0},
                    ],
                },
                {
                    "exchange": "CBOT",
                    "commodity": "Soybeans",
                    "contracts": [{"month": 1, "year": 2027, "price": 1258.0, "change": -6.5}],
                },
            ],
        },
        "research_drought": {
            "map_date": "2026-12-01",
            "states": [
                {"state": "IA", "map_date": "2026-12-01", "none_pct": 99.83,
                 "d0_pct": 0.17, "d1_or_worse_pct": 0.0, "d2_or_worse_pct": 0.0,
                 "d3_or_worse_pct": 0.0, "d4_pct": 0.0, "drought_pct": 0.17},
                {"state": "TX", "map_date": "2026-12-01", "none_pct": 60.0,
                 "d0_pct": 40.0, "d1_or_worse_pct": 25.0, "d2_or_worse_pct": 10.0,
                 "d3_or_worse_pct": 2.0, "d4_pct": 0.0, "drought_pct": 40.0},
            ],
            "national": {"map_date": "2026-12-01", "d1_or_worse_pct": 37.83},
            "failed_states": [],
        },
        "research_barge": {
            "week_ending": "2026-12-01",
            "rates": [
                {"location_code": "ILL", "location": "Illinois River",
                 "rate_pct_of_tariff": 627.5, "week_ending": "2026-12-01",
                 "previous_week_rate": 635.7, "change_wow_pct": -1.3,
                 "year_ago_rate": 500.0, "change_yoy_pct": 25.5}
            ],
            "movements": [
                {"commodity": "All grains", "tons": 817672,
                 "four_week_avg_tons": 823220, "yoy_change_pct": 7.34,
                 "ytd_thousand_tons": 27312.466, "week_ending": "2026-11-28"}
            ],
            "unavailable": [],
        },
        "research_river_levels": {
            "gauges": [
                {"gauge": "Mississippi River at St. Louis, MO", "river": "Mississippi River",
                 "value_ft": 3.73, "observed_at": "2026-12-06T11:00:00.000-06:00",
                 "source": "USGS National Water Information System"},
                {"gauge": "Kaub", "river": "Rhine", "value_cm": 86.0,
                 "observed_at": "2026-12-06T18:00:00+01:00", "source": "PEGELONLINE (WSV, Germany)"},
                {"gauge": "Gatun Lake", "river": "Panama Canal", "value_ft": 86.4,
                 "observed_date": "Dec.06,2026",
                 "source": "Panama Canal Authority (EVTMS daily water indicators)"},
            ],
            "unavailable": [],
        },
        "research_news": {
            "items": [
                {"title": "Corn production up", "link": "https://example.invalid/1",
                 "published": "2026-12-05T00:00:00+00:00", "summary": "",
                 "grain_related": True, "source": "USDA NASS Newsroom"}
            ],
            "count": 1,
        },
    }
    for dataset, payload in seeded.items():
        session.add(
            ResearchCacheEntry(
                dataset=dataset, cache_key="latest", payload=payload,
                source="test", fetched_at=now,
            )
        )
    session.add(
        DailyMarketReport(
            org_id=ORG_ID, issue_key="daily-2026-12-06",
            report_date=datetime(2026, 12, 6).date(),
            subject="GrainBids Daily Market Report — December 6, 2026",
            text="", html="", payload={}, generated_at=now,
        )
    )
    session.commit()

    body = build_templated_analysis(session, ORG_ID)
    assert body["report_date"] == "2026-12-06"
    headings = [s["heading"] for s in body["sections"]]
    assert headings == ["Futures", "Drought", "Barge freight", "River levels", "USDA news"]
    assert "ethanol" in " ".join(body["unavailable"]).lower()
    futures = next(s for s in body["sections"] if s["heading"] == "Futures")
    assert "$4.45/bu" in futures["body"]
    assert "¢/bu" not in futures["body"]
    assert "Soybeans" in body["headline"] and "down $0.07/bu" in body["headline"]
    drought = next(s for s in body["sections"] if s["heading"] == "Drought")
    assert "37.83%" in drought["body"] and "TX 40.0%" in drought["body"]
    barge = next(s for s in body["sections"] if s["heading"] == "Barge freight")
    assert "627.5% of tariff" in barge["body"] and "817,672 tons" in barge["body"]
    rivers = next(s for s in body["sections"] if s["heading"] == "River levels")
    assert "3.73 ft" in rivers["body"] and "86 cm" in rivers["body"] and "86.40 ft" in rivers["body"]

    response = _client(session).get("/api/research/analysis")
    assert response.status_code == 200
    assert response.json()["headline"] == body["headline"]


def test_analysis_with_no_caches_lists_everything_unavailable() -> None:
    session = _session()
    body = build_templated_analysis(session, ORG_ID)
    assert body["sections"] == []
    assert len(body["unavailable"]) == 6
