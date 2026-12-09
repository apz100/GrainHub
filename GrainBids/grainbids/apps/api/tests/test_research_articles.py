"""Research articles: one article per USDA release, templated, cache-only.

Generator tests use real cached payloads (or values taken from the
real parser fixtures in ``tests/test_research.py`` and
``tests/test_research_news.py``) — no invented figures. Where a
fixture value is synthetic (round numbers used only to exercise
formatting), it is marked as such in the comment above it.

Honesty assertions matter as much as the numbers: articles that
cannot compare against a previous release must say so, and must
never claim a change.
"""

from __future__ import annotations

import sys
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.api.routes.research_articles as articles_route  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.models.research_cache import ResearchCacheEntry  # noqa: E402
from app.models.research_report import ResearchReport  # noqa: E402
from app.services.daily_market_report import build_daily_market_report  # noqa: E402
from app.services.daily_newsletter import generate_daily_draft  # noqa: E402
from app.services.research_articles import (  # noqa: E402
    ARTICLE_TYPES,
    article_summaries,
    build_all_articles,
    build_article,
    render_article,
    render_barge,
    render_commitments_of_traders,
    render_crop_progress,
    render_drought,
    render_export_inspections,
    render_export_sales,
    render_wasde,
)
from app.services.social_posts import build_article_posts  # noqa: E402

ORG_ID = uuid.uuid4()
NOW = datetime(2026, 12, 7, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Fixtures — values from the real parser fixtures, unless marked synthetic
# ---------------------------------------------------------------------------


def _psd_rows() -> tuple[dict[str, list[dict]], dict[str, list[dict]]]:
    # Synthetic round numbers (formatting exercise only).
    def row(code, metric, value, country_code="00", country=None):
        return {
            "commodity": code,
            "metric": metric,
            "value": value,
            "unit": "1000 MT",
            "market_year": 2026,
            "month": 11,
            "country_code": country_code,
            "country": country,
            "source": "USDA FAS PSD",
        }

    world = {
        "0440000": [
            row("0440000", "Production", 1280000),
            row("0440000", "Ending Stocks", 300000),
        ],
        "2222000": [
            row("2222000", "Production", 420000),
            row("2222000", "Ending Stocks", 120000),
        ],
        "0410000": [
            row("0410000", "Production", 800000),
            row("0410000", "Ending Stocks", 260000),
        ],
    }
    country = {
        "0440000": [
            row("0440000", "Production", 400000, "US", "United States"),
            row("0440000", "Ending Stocks", 50000, "US", "United States"),
            row("0440000", "Production", 130000, "BR", "Brazil"),
            row("0440000", "Production", 55000, "AR", "Argentina"),
        ],
        "2222000": [
            row("2222000", "Production", 120000, "US", "United States"),
            row("2222000", "Ending Stocks", 15000, "US", "United States"),
        ],
        "0410000": [
            row("0410000", "Production", 50000, "US", "United States"),
            row("0410000", "Ending Stocks", 20000, "US", "United States"),
        ],
    }
    return world, country


def _export_sales_rows() -> list[dict]:
    # Values from the real export-sales fixture in test_research.py
    # (week ending 2007-10-18): Corn TOTAL net 6929, weekly exports
    # 6929, outstanding 500, commitments 7429; Wheat HRW TOTAL net 300,
    # SRW TOTAL net 500; corn destinations Albania 5929, Brazil 1000.
    def row(commodity, type_, country, metric, value):
        return {
            "commodity": commodity,
            "type": type_,
            "country": country,
            "metric": metric,
            "value": str(value),
            "unit": "Metric Tons",
            "week_ending": "2007-10-18",
            "marketing_year": "2007/08",
            "source": "USDA FAS Export Sales",
        }

    return [
        row("Corn", None, "TOTAL", "net_sales", 6929),
        row("Corn", None, "TOTAL", "weekly_exports", 6929),
        row("Corn", None, "TOTAL", "outstanding_sales", 500),
        row("Corn", None, "TOTAL", "total_commitments", 7429),
        row("Corn", None, "Albania", "net_sales", 5929),
        row("Corn", None, "Brazil", "net_sales", 1000),
        row("Wheat", "HRW", "TOTAL", "net_sales", 300),
        row("Wheat", "HRW", "Japan", "net_sales", 200),
        row("Wheat", "HRW", "Mexico", "net_sales", 100),
        row("Wheat", "SRW", "TOTAL", "net_sales", 500),
        row("Wheat", "SRW", "Egypt", "net_sales", 300),
        row("Wheat", "SRW", "Nigeria", "net_sales", 200),
    ]


def _crop_progress_rows() -> list[dict]:
    # Values from the real crop-progress fixture in test_research.py
    # (week ending 2026-11-29): Corn harvested Iowa 96 (prev 92, last
    # yr 100, 5yr avg 99), "18 States" 97; Winter Wheat condition
    # Kansas good 49 + excellent 16, "18 States" 46 + 11, Previous week
    # 43 + 11; Arkansas topsoil very_short 57; Kansas fieldwork 6.0 days.
    week = "2026-11-29"
    return [
        {"commodity": "Corn", "metric": "harvested", "state": "18 States",
         "unit": "percent", "value": 97, "value_previous_week": 92,
         "value_last_year": 100, "value_average_5yr": 99, "week_ending": week},
        {"commodity": "Corn", "metric": "harvested", "state": "Iowa",
         "unit": "percent", "value": 96, "value_previous_week": 92,
         "value_last_year": 100, "value_average_5yr": 99, "week_ending": week},
        {"commodity": "Corn", "metric": "harvested", "state": "Colorado",
         "unit": "percent", "value": 98, "value_previous_week": 95,
         "value_last_year": 100, "value_average_5yr": 99, "week_ending": week},
        {"commodity": "Winter Wheat", "metric": "condition", "state": "18 States",
         "good": 46, "excellent": 11, "week_ending": week},
        {"commodity": "Winter Wheat", "metric": "condition", "state": "Previous week",
         "good": 43, "excellent": 11, "week_ending": week},
        {"commodity": "Winter Wheat", "metric": "condition", "state": "Kansas",
         "good": 49, "excellent": 16, "week_ending": week},
        {"commodity": "Winter Wheat", "metric": "condition", "state": "California",
         "good": 80, "excellent": 5, "week_ending": week},
        {"commodity": "Topsoil Moisture", "metric": "condition", "state": "Arkansas",
         "very_short": 57, "short": 29, "adequate": 14, "surplus": 0,
         "week_ending": week},
        {"commodity": "Fieldwork", "metric": "days_suitable", "state": "Kansas",
         "unit": "days", "value": 6.0, "value_previous_week": 6.1,
         "value_last_year": 4.1, "week_ending": week},
        {"commodity": "Fieldwork", "metric": "days_suitable", "state": "Alabama",
         "unit": "days", "value": 5.0, "value_previous_week": 5.2,
         "value_last_year": 4.8, "week_ending": week},
    ]


def _cot_values() -> list[dict]:
    # Synthetic values (formatting exercise only).
    def row(market, metric, value):
        return {
            "commodity": market,
            "metric": metric,
            "value": str(value),
            "unit": "contracts",
            "report_date": "2026-12-04",
            "market": market,
            "source": "CFTC Commitments of Traders",
        }

    return [
        row("CORN", "open_interest", 1500000),
        row("CORN", "noncommercial_long", 200000),
        row("CORN", "noncommercial_short", 150000),
        row("CORN", "noncommercial_spread", 30000),
        row("CORN", "commercial_long", 800000),
        row("CORN", "commercial_short", 900000),
        row("SOYBEANS", "open_interest", 800000),
        row("SOYBEANS", "noncommercial_long", 100000),
        row("SOYBEANS", "noncommercial_short", 120000),
        row("SOYBEANS", "commercial_long", 400000),
        row("SOYBEANS", "commercial_short", 380000),
    ]


def _inspections_rows() -> list[dict]:
    # Week values from the real export-inspections fixture in
    # test_research.py (week ending 2026-11-26): CORN week 704,960 vs
    # prev 1,203,875 vs same week last year 1,630,296; Total 1,957,837;
    # soybeans TOTAL 1,123,659; soybean destinations Mexico 35,855,
    # Lebanon 31,551, Indonesia 14,887. The Total row's week_previous
    # and both MYTD figures are synthetic round numbers.
    week = "2026-11-26"

    def summary(commodity, metric, value):
        return {"commodity": commodity, "metric": metric, "value": value,
                "week_ending": week}

    return [
        summary("Total", "week_current", 1957837),
        summary("Total", "week_previous", 3185969),
        summary("Total", "week_same_last_year", 2997837),
        summary("Total", "mytd_current", 40000000),
        summary("Total", "mytd_previous", 42000000),
        summary("Corn", "week_current", 704960),
        summary("Corn", "week_previous", 1203875),
        summary("Corn", "week_same_last_year", 1630296),
        summary("Soybeans", "week_current", 1123659),
        summary("Wheat", "week_current", 129194),
        {"commodity": "Soybeans", "metric": "inspected_tons", "value": 35855,
         "port_area": "N. TEXAS", "country": "MEXICO", "week_ending": week},
        {"commodity": "Soybeans", "metric": "inspected_tons", "value": 31551,
         "port_area": "N. TEXAS", "country": "LEBANON", "week_ending": week},
        {"commodity": "Soybeans", "metric": "inspected_tons", "value": 14887,
         "port_area": "INTERIOR", "country": "INDONESIA", "week_ending": week},
    ]


def _drought_payload() -> dict:
    # CONUS D1 37.83% and TX 40.0% are the values the templated
    # analysis test asserts from the live USDM response; the other
    # states are synthetic.
    return {
        "map_date": "2026-12-01",
        "national": {"d1_or_worse_pct": 37.83, "drought_pct": 45.2},
        "states": [
            {"state": "TX", "fips": "48", "map_date": "2026-12-01",
             "none_pct": 50.0, "d0_pct": 10.0, "d1_or_worse_pct": 40.0,
             "d2_or_worse_pct": 25.0, "d3_or_worse_pct": 10.0,
             "d4_pct": 5.0, "drought_pct": 40.0},
            {"state": "IA", "fips": "19", "map_date": "2026-12-01",
             "none_pct": 85.0, "d0_pct": 2.5, "d1_or_worse_pct": 12.5,
             "d2_or_worse_pct": 4.0, "d3_or_worse_pct": 0.0,
             "d4_pct": 0.0, "drought_pct": 12.5},
            {"state": "NE", "fips": "31", "map_date": "2026-12-01",
             "none_pct": 100.0, "d0_pct": 0.0, "d1_or_worse_pct": 0.0,
             "d2_or_worse_pct": 0.0, "d3_or_worse_pct": 0.0,
             "d4_pct": 0.0, "drought_pct": 0.0},
        ],
        "failed_states": [],
        "source": "U.S. Drought Monitor",
    }


def _barge_payload() -> dict:
    # Illinois 627.5% of tariff and All grains 817,672 tons (yoy
    # +7.34%) are the values the templated analysis test asserts from
    # the live GTR files; the other segments are synthetic.
    return {
        "week_ending": "2026-11-28",
        "rates": [
            {"location_code": "ILL", "location": "Illinois River",
             "rate_pct_of_tariff": 627.5, "week_ending": "2026-11-28",
             "previous_week_rate": 615.0, "change_wow_pct": 2.1,
             "year_ago_rate": 650.0, "change_yoy_pct": -3.4},
            {"location_code": "TWC", "location": "Twin Cities",
             "rate_pct_of_tariff": 500.0, "week_ending": "2026-11-28",
             "previous_week_rate": 505.0, "change_wow_pct": -1.0,
             "year_ago_rate": 520.0, "change_yoy_pct": -3.8},
            {"location_code": "MM", "location": "Mid-Mississippi",
             "rate_pct_of_tariff": 450.0, "week_ending": "2026-11-28",
             "previous_week_rate": 428.0, "change_wow_pct": 5.0,
             "year_ago_rate": 470.0, "change_yoy_pct": -4.3},
        ],
        "movements": [
            {"commodity": "All grains", "tons": 817672,
             "four_week_avg_tons": 823220, "yoy_change_pct": 7.34,
             "ytd_thousand_tons": 27312.466, "week_ending": "2026-11-28"},
            {"commodity": "Corn", "tons": 450000, "week_ending": "2026-11-28"},
            {"commodity": "Soybeans", "tons": 300000, "week_ending": "2026-11-28"},
        ],
        "unavailable": [],
        "source": "USDA AMS Grain Transportation Report",
    }


# ---------------------------------------------------------------------------
# Generators — real numbers, honest comparisons
# ---------------------------------------------------------------------------


def test_wasde_covers_all_grains_and_says_no_prior_vintage() -> None:
    world, country = _psd_rows()
    article = render_wasde(world, country)
    assert article["available"] is True
    assert article["slug"] == "wasde"
    assert article["headline"] == (
        "World corn ending stocks: 300 million metric tons "
        "(2026/27 marketing year)"
    )
    text = " ".join(article["paragraphs"])
    assert "1,280 million metric tons" in text  # world corn production
    assert "Brazil (130 million metric tons)" in text
    assert "United States" in text
    # Honesty: no prior vintage exists, so the article must say so.
    assert "no previous vintage" in text
    labels = [item["label"] for item in article["key_numbers"]]
    assert "World corn production" in labels
    assert "U.S. corn ending stocks" in labels
    assert article["as_of"] == "2026/27 marketing year"


def test_wasde_empty_is_unavailable_not_fake() -> None:
    article = render_wasde({}, {})
    assert article["available"] is False
    assert "not cached yet" in article["unavailable_reason"]


def test_export_sales_keeps_wheat_classes_separate() -> None:
    article = render_export_sales(_export_sales_rows())
    assert article["available"] is True
    assert article["headline"] == (
        "Corn leads export sales at 6,929 metric tons "
        "for the week ending October 18, 2007"
    )
    text = " ".join(article["paragraphs"])
    # HRW and SRW must both appear — keying by commodity alone
    # would have dropped one class.
    assert "wheat (HRW)" in text
    assert "wheat (SRW)" in text
    assert "Albania (5,929 metric tons)" in text
    assert "7,429 metric tons" in text  # corn total commitments
    # Honesty: no week-over-week claim.
    assert "previous week's table is not kept" in text
    assert article["as_of"] == "2007-10-18"


def test_export_sales_empty_is_unavailable() -> None:
    assert render_export_sales([])["available"] is False


def test_crop_progress_reports_real_changes() -> None:
    article = render_crop_progress(_crop_progress_rows())
    assert article["available"] is True
    assert article["headline"] == (
        "Corn harvested 97% complete, up 5 points on the week"
    )
    text = " ".join(article["paragraphs"])
    assert "up 5 points on the week (92%)" in text
    assert "100% a year ago" in text
    assert "a five-year average of 99%" in text
    assert "57% good to excellent" in text
    assert "up 3 points from 54% last week" in text
    assert "California leads at 85%" in text
    assert "Kansas is lowest at 65%" in text
    assert "Arkansas" in text  # driest topsoil
    assert "6 days suitable for fieldwork" in text
    assert article["as_of"] == "2026-11-29"


def test_crop_progress_empty_is_unavailable() -> None:
    assert render_crop_progress([])["available"] is False


def test_cot_reports_net_position_and_legacy_only() -> None:
    article = render_commitments_of_traders(_cot_values(), "2026-12-04")
    assert article["available"] is True
    assert article["headline"] == (
        "Non-commercial traders net long 50,000 contracts in corn"
    )
    text = " ".join(article["paragraphs"])
    assert "soybeans: non-commercial traders are net short 20,000 contracts" in text
    assert "1,500,000 contracts" in text  # corn open interest
    assert "Legacy futures-only" in text
    assert "only the latest report is kept" in text
    assert article["as_of"] == "2026-12-04"


def test_cot_empty_is_unavailable() -> None:
    article = render_commitments_of_traders([], None)
    assert article["available"] is False
    assert "ingested" in article["unavailable_reason"]


def test_export_inspections_reports_real_changes() -> None:
    article = render_export_inspections(_inspections_rows())
    assert article["available"] is True
    assert "1,957,837 metric tons" in article["headline"]
    text = " ".join(article["paragraphs"])
    # Corn week over week: (704960 - 1203875) / 1203875 = -41.4%.
    assert "down 41.4% from 1,203,875 metric tons last week" in text
    assert "MEXICO (35,855 metric tons)" in text
    assert article["as_of"] == "2026-11-26"


def test_export_inspections_empty_is_unavailable() -> None:
    assert render_export_inspections([])["available"] is False


def test_drought_ranks_states_on_one_map_only() -> None:
    article = render_drought(_drought_payload())
    assert article["available"] is True
    assert article["headline"] == "Drought covers 37.8% of the contiguous U.S."
    text = " ".join(article["paragraphs"])
    assert "TX (40%)" in text
    assert "1 of the 3 grain states in this map show no drought at all" in text
    # Honesty: one map only, no week-over-week claim.
    assert "previous week's map is not kept" in text
    assert article["as_of"] == "2026-12-01"


def test_drought_empty_is_unavailable() -> None:
    assert render_drought({})["available"] is False


def test_barge_reports_rate_and_movements() -> None:
    article = render_barge(_barge_payload())
    assert article["available"] is True
    assert article["headline"] == "Illinois River barge rate at 627.5% of tariff"
    text = " ".join(article["paragraphs"])
    assert "817,672 metric tons" in text
    assert "up 7.3% on a year ago" in text
    assert "Twin Cities" in text
    assert article["as_of"] == "2026-11-28"


def test_barge_empty_is_unavailable() -> None:
    assert render_barge({})["available"] is False


def test_render_article_unknown_type_raises() -> None:
    with pytest.raises(ValueError, match="Unknown article type"):
        render_article("nope", {})


def test_registry_is_one_article_per_report() -> None:
    # Seven articles, one per release — not one per commodity.
    assert len(ARTICLE_TYPES) == 7
    slugs = [entry["slug"] for entry in ARTICLE_TYPES]
    assert slugs == [
        "wasde",
        "export-sales",
        "crop-progress",
        "commitments-of-traders",
        "export-inspections",
        "drought",
        "barge",
    ]


# ---------------------------------------------------------------------------
# Routes + build layer (seeded cache, TestClient)
# ---------------------------------------------------------------------------


def _session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.tables["research_cache_entries"].create(bind=engine)
    Base.metadata.tables["research_reports"].create(bind=engine)
    Base.metadata.tables["daily_market_reports"].create(bind=engine)
    return Session(bind=engine)


def _client(session: Session) -> TestClient:
    app = FastAPI()
    app.include_router(articles_route.router)
    app.dependency_overrides[get_db] = lambda: session
    return TestClient(app)


def _seed_all(session: Session) -> None:
    world, country = _psd_rows()
    year = datetime.now().year
    for code, rows in world.items():
        session.add(
            ResearchCacheEntry(
                dataset="fas_psd_world", cache_key=f"{code}/{year}",
                payload=rows, source="test", fetched_at=NOW,
            )
        )
    for code, rows in country.items():
        session.add(
            ResearchCacheEntry(
                dataset="fas_psd_country", cache_key=f"{code}/{year}/all",
                payload=rows, source="test", fetched_at=NOW,
            )
        )
    session.add(
        ResearchCacheEntry(
            dataset="fas_export_sales", cache_key="latest",
            payload=_export_sales_rows(), source="test", fetched_at=NOW,
        )
    )
    session.add(
        ResearchCacheEntry(
            dataset="crop_progress", cache_key="latest",
            payload=_crop_progress_rows(), source="test", fetched_at=NOW,
        )
    )
    session.add(
        ResearchCacheEntry(
            dataset="export_inspections", cache_key="latest",
            payload=_inspections_rows(), source="test", fetched_at=NOW,
        )
    )
    session.add(
        ResearchCacheEntry(
            dataset="research_drought", cache_key="latest",
            payload=_drought_payload(), source="test", fetched_at=NOW,
        )
    )
    session.add(
        ResearchCacheEntry(
            dataset="research_barge", cache_key="latest",
            payload=_barge_payload(), source="test", fetched_at=NOW,
        )
    )
    session.add(
        ResearchReport(
            org_id=ORG_ID, report_type="commitments_of_traders",
            commodity="CORN", report_date="2026-12-04",
            source="CFTC Commitments of Traders",
            payload={"values": _cot_values()},
        )
    )
    session.commit()


def test_build_all_articles_empty_session_is_all_unavailable() -> None:
    session = _session()
    articles = build_all_articles(session)
    assert len(articles) == 7
    assert all(not article["available"] for article in articles)
    assert all(article["unavailable_reason"] for article in articles)


def test_build_article_unknown_slug_raises() -> None:
    session = _session()
    with pytest.raises(ValueError, match="Unknown article type"):
        build_article(session, "nope")


def test_articles_list_route_serves_all_seven() -> None:
    session = _session()
    _seed_all(session)
    response = _client(session).get("/api/research/articles")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 7
    assert body["total"] == 7
    assert body["unavailable"] == []
    headlines = {item["slug"]: item["headline"] for item in body["articles"]}
    assert headlines["wasde"].startswith("World corn ending stocks")
    assert headlines["export-sales"].startswith("Corn leads export sales")
    assert headlines["crop-progress"].startswith("Corn harvested 97%")
    assert headlines["commitments-of-traders"].startswith(
        "Non-commercial traders net long"
    )
    assert "1,957,837 metric tons" in headlines["export-inspections"]
    assert headlines["drought"] == "Drought covers 37.8% of the contiguous U.S."
    assert headlines["barge"] == "Illinois River barge rate at 627.5% of tariff"
    assert all(
        item["url"].startswith("https://grainbids.com/research/articles/")
        for item in body["articles"]
    )


def test_article_detail_route_and_404() -> None:
    session = _session()
    _seed_all(session)
    client = _client(session)
    response = client.get("/api/research/articles/crop-progress")
    assert response.status_code == 200
    article = response.json()["article"]
    assert article["slug"] == "crop-progress"
    assert len(article["paragraphs"]) >= 3
    assert article["key_numbers"]
    assert client.get("/api/research/articles/nope").status_code == 404


def test_article_detail_route_unavailable_when_cache_empty() -> None:
    session = _session()
    response = _client(session).get("/api/research/articles/wasde")
    assert response.status_code == 200
    article = response.json()["article"]
    assert article["available"] is False
    assert "not cached yet" in article["unavailable_reason"]


def test_article_summaries_only_includes_available() -> None:
    session = _session()
    articles = build_all_articles(session)
    assert article_summaries(articles) == []
    _seed_all(session)
    articles = build_all_articles(session)
    summaries = article_summaries(articles)
    assert len(summaries) == 7
    assert all("headline" in item and "url" in item for item in summaries)


# ---------------------------------------------------------------------------
# Newsletter + social feed
# ---------------------------------------------------------------------------


def _summary() -> list[dict]:
    return [
        {
            "slug": "crop-progress",
            "title": "Crop Progress",
            "headline": "Corn harvested 97% complete, up 5 points on the week",
            "url": "https://grainbids.com/research/articles/crop-progress",
            "as_of": "2026-11-29",
        },
        {
            "slug": "wasde",
            "title": "WASDE — World Supply & Demand",
            "headline": "World corn ending stocks: 300 million metric tons",
            "url": "https://grainbids.com/research/articles/wasde",
            "as_of": "2026/27 marketing year",
        },
    ]


def test_newsletter_carries_articles_section() -> None:
    draft = generate_daily_draft(
        None,
        date(2026, 11, 30),
        price_rows={},
        research_rows=[],
        upcoming_events=[],
        articles=_summary(),
    )
    section = next(s for s in draft.sections if s["kind"] == "articles")
    assert section["empty"] is False
    assert len(section["articles"]) == 2
    assert "Corn harvested 97% complete" in draft.text
    assert "https://grainbids.com/research/articles/crop-progress" in draft.text
    assert "https://grainbids.com/research/articles/crop-progress" in draft.html


def test_newsletter_articles_empty_state_when_none() -> None:
    draft = generate_daily_draft(
        None,
        date(2026, 11, 30),
        price_rows={},
        research_rows=[],
        upcoming_events=[],
    )
    section = next(s for s in draft.sections if s["kind"] == "articles")
    assert section["empty"] is True
    assert "No research articles are available yet" in draft.text


def test_article_posts_only_fresh_articles() -> None:
    report_date = date(2026, 11, 30)
    articles = [
        {
            "slug": "crop-progress",
            "headline": "Corn harvested 97% complete, up 5 points on the week",
            "url": "https://grainbids.com/research/articles/crop-progress",
            "as_of": "2026-11-29",  # 1 day old — fresh
            "available": True,
        },
        {
            "slug": "barge",
            "headline": "Illinois River barge rate at 627.5% of tariff",
            "url": "https://grainbids.com/research/articles/barge",
            "as_of": "2026-11-28",  # 2 days old — fresh, but older
            "available": True,
        },
        {
            "slug": "export-inspections",
            "headline": "Export inspections: 1,957,837 metric tons",
            "url": "https://grainbids.com/research/articles/export-inspections",
            "as_of": "2026-11-26",  # 4 days old — stale
            "available": True,
        },
        {
            "slug": "wasde",
            "headline": "World corn ending stocks: 300 million metric tons",
            "url": "https://grainbids.com/research/articles/wasde",
            "as_of": "2026/27 marketing year",  # not a date — never posted
            "available": True,
        },
    ]
    posts = build_article_posts(articles, report_date)
    # One post per platform, for the freshest article only.
    assert len(posts) == 3
    assert [post["platform"] for post in posts] == ["x", "facebook", "linkedin"]
    assert all(post["postable"] for post in posts)
    assert all(post["within_limit"] for post in posts)
    assert all(post["article_slug"] == "crop-progress" for post in posts)
    assert all(post["kind"] == "article" for post in posts)
    assert all(
        "https://grainbids.com/research/articles/crop-progress" in post["text"]
        for post in posts
    )


def test_article_posts_empty_when_nothing_fresh() -> None:
    report_date = date(2026, 11, 30)
    stale = [
        {
            "slug": "export-sales",
            "headline": "Corn leads export sales",
            "url": "https://grainbids.com/research/articles/export-sales",
            "as_of": "2007-10-18",
            "available": True,
        }
    ]
    assert build_article_posts(stale, report_date) == []
    assert build_article_posts([], report_date) == []
    assert build_article_posts(None, report_date) == []


def test_article_posts_keep_link_under_x_limit() -> None:
    # A very long headline must still leave the link intact on X.
    report_date = date(2026, 11, 30)
    articles = [
        {
            "slug": "crop-progress",
            "headline": " ".join(["Corn harvested"] + ["97% complete,"] * 40),
            "url": "https://grainbids.com/research/articles/crop-progress",
            "as_of": "2026-11-29",
            "available": True,
        }
    ]
    posts = build_article_posts(articles, report_date)
    x_post = next(post for post in posts if post["platform"] == "x")
    assert x_post["chars"] <= 280
    assert "https://grainbids.com/research/articles/crop-progress" in x_post["text"]


# ---------------------------------------------------------------------------
# Daily report integration — articles feed the newsletter + social drafts
# ---------------------------------------------------------------------------


def test_daily_report_feeds_articles_into_newsletter_and_social() -> None:
    session = _session()
    _seed_all(session)
    # Report date 2026-11-30: crop progress (2026-11-29) and barge
    # (2026-11-28) are fresh; inspections (2026-11-26) is 4 days old;
    # drought's map (2026-12-01) is in the future; WASDE has no date.
    data = build_daily_market_report(
        session,
        date(2026, 11, 30),
        settlements_payload={},
        regional_payload={"groups": []},
        price_rows={},
        research_rows=[],
        upcoming_events=[],
    )
    assert len(data.articles) == 7
    assert all(article["available"] for article in data.articles)
    newsletter = data.newsletter
    section = next(s for s in newsletter["sections"] if s["kind"] == "articles")
    assert section["empty"] is False
    assert len(section["articles"]) == 7
    assert "Corn harvested 97% complete" in newsletter["text"]
    # 3 daily drafts + 3 article drafts (freshest = crop progress).
    assert len(data.social_posts) == 6
    article_posts = [p for p in data.social_posts if p.get("kind") == "article"]
    assert len(article_posts) == 3
    assert all(p["article_slug"] == "crop-progress" for p in article_posts)
    assert all(p["postable"] for p in article_posts)
    # The stored payload carries the articles too.
    assert len(data.as_dict()["articles"]) == 7
