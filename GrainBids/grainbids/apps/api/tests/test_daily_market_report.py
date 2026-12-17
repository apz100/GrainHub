"""Tests for the daily market report (build + store + routes + social drafts).

Build tests inject all data (AMS settlements payload, regional
payload, price rows, research rows) — no database, no network,
no invented prices. Store + route tests use a real in-memory
SQLite database (same pattern as test_regional_prices.py).
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timezone
from pathlib import Path
import tempfile
import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api.routes.daily_market_report import router as daily_report_router  # noqa: E402
from app.core.request_context import RequestContext, get_request_context  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.jobs.daily_market_report import write_output_files  # noqa: E402
from app.models.daily_market_report import DailyMarketReport  # noqa: E402
from app.models.organization import Organization  # noqa: E402
from app.services.daily_market_report import (  # noqa: E402
    build_daily_market_report,
    daily_issue_key,
    serialize_daily_report,
    store_daily_market_report,
)
from app.services.market_report import compile_market_report  # noqa: E402
from app.services.daily_newsletter import generate_daily_draft  # noqa: E402
from app.services.social_posts import build_social_posts  # noqa: E402

REPORT_DATE = date(2026, 12, 4)
ORG_ID = uuid.uuid4()


def _settlements_payload() -> dict:
    return {
        "as_of": "2026-12-03",
        "source": "USDA AMS Market News",
        "rows": [
            {
                "exchange": "CBOT",
                "commodity": "Corn",
                "contracts": [
                    {"month": 12, "year": 2026, "price": 449.0},
                    {"month": 3, "year": 2027, "price": 464.5},
                    {"month": 5, "year": 2027, "price": 475.0},
                ],
            },
            {
                "exchange": "CBOT",
                "commodity": "Soybeans",
                "contracts": [
                    {"month": 1, "year": 2027, "price": 1244.0},
                    {"month": 3, "year": 2027, "price": 1246.5},
                ],
            },
            {
                "exchange": "CBOT",
                "commodity": "Wheat",
                "contracts": [{"month": 12, "year": 2026, "price": 565.5}],
            },
            {
                "exchange": "KCBT",
                "commodity": "Wheat",
                "contracts": [{"month": 12, "year": 2026, "price": 604.0}],
            },
            {
                "exchange": "MGE",
                "commodity": "Wheat",
                "contracts": [{"month": 12, "year": 2026, "price": 641.5}],
            },
            {
                "exchange": "CBOT",
                "commodity": "White Oats",
                "contracts": [{"month": 12, "year": 2026, "price": 353.25}],
            },
        ],
    }


def _regional_payload() -> dict:
    return {
        "groups": [
            {
                "region": "Iowa (AMS state average)",
                "currency": "USD",
                "rows": [
                    {
                        "region": "Iowa (AMS state average)",
                        "commodity_name": "Corn",
                        "price_kind": "regional_average",
                        "price": 4.01,
                        "unit": "bu",
                        "currency": "USD",
                        "quote_date": "2026-12-03",
                        "source": "USDA AMS",
                    },
                    {
                        "region": "Iowa (AMS state average)",
                        "commodity_name": "Soybeans",
                        "price_kind": "regional_average",
                        "price": 12.44,
                        "unit": "bu",
                        "currency": "USD",
                        "quote_date": "2026-12-03",
                        "source": "USDA AMS",
                    },
                ],
            },
            {
                "region": "Quebec (province average)",
                "currency": "CAD",
                "rows": [
                    {
                        "region": "Quebec (province average)",
                        "commodity_name": "Corn",
                        "price_kind": "regional_average",
                        "price": 253.02,
                        "unit": "mt",
                        "currency": "CAD",
                        "quote_date": "2026-12-03",
                        "source": "GrainWiz",
                    }
                ],
            },
        ]
    }


def _price_rows() -> dict[str, list[dict]]:
    return {
        "Corn": [
            {
                "cash_price_bu": 5.45,
                "basis": 1.30,
                "location": "Testville",
                "company_name": "Test Elevator Co.",
                "delivery_label": "December 2026",
                "futures_month": "Dec 2026",
                "captured_at": "2026-12-04T13:00:00+00:00",
            }
        ],
        "Soybeans": [
            {
                "cash_price_bu": 12.10,
                "basis": 0.85,
                "location": "Demoville",
                "company_name": "Test Elevator Co.",
                "delivery_label": "January 2027",
                "futures_month": "Jan 2027",
                "captured_at": "2026-12-04T13:00:00+00:00",
            }
        ],
        "Wheat": [],
    }


def _research_rows() -> list[dict]:
    return [
        {
            "report_type": "wasde",
            "commodity": "Corn",
            "report_date": "2026-12-04",
            "vintage": "2026-12-04",
            "source": "USDA WASDE",
            "payload": {"values": []},
        }
    ]


def _compiled():
    # Best-bid sections built by the pure compiler (no DB): the
    # preview loader's SQL uses Postgres-only JSON operators, so a
    # real-SQLite run cannot load bids from the database.
    return compile_market_report(
        _price_rows(),
        generated_at=datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc),
        region="Eastern Ontario",
    )


def _build_full():
    return build_daily_market_report(
        None,
        REPORT_DATE,
        org_id=None,
        settlements_payload=_settlements_payload(),
        regional_payload=_regional_payload(),
        price_rows=_price_rows(),
        research_rows=_research_rows(),
        upcoming_events=[],
        generated_at=datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc),
    )


def test_issue_key_format() -> None:
    assert daily_issue_key(REPORT_DATE) == "daily-2026-12-04"


def test_build_full_report_futures_exact() -> None:
    data = _build_full()
    assert data.issue_key == "daily-2026-12-04"
    assert data.subject == "GrainBids Daily Market Report — December 4, 2026"
    futures = data.futures
    assert futures["empty"] is False
    assert futures["as_of"] == "2026-12-03"
    by_commodity = {item["commodity"]: item for item in futures["items"]}
    assert by_commodity["Corn"]["symbol"] == "ZCZ26"
    assert by_commodity["Corn"]["settle"] == 449.0
    assert by_commodity["Corn"]["contract_month"] == "Dec 2026"
    assert by_commodity["Soybeans"]["symbol"] == "ZSF27"
    assert by_commodity["Soybeans"]["settle"] == 1244.0
    assert by_commodity["Wheat (SRW)"]["settle"] == 565.5
    assert by_commodity["Wheat (HRW)"]["settle"] == 604.0
    assert by_commodity["Wheat (HRS)"]["settle"] == 641.5
    assert by_commodity["Oats"]["settle"] == 353.25
    # Canola is not in the AMS block: it must not appear as a price.
    assert "Canola" not in by_commodity
    assert "Canola" in data.text
    assert "$4.49/bu" in data.text
    assert "¢/bu" not in data.text
    assert "ZCZ26" in data.text
    assert "ZCZ26" in data.html
    # Futures section carries the EOD honesty label.
    assert "End-of-day" in data.text


def test_build_full_report_regional_sample() -> None:
    data = _build_full()
    regional = data.regional
    assert regional["empty"] is False
    assert len(regional["items"]) == 3
    first = regional["items"][0]
    assert first["region"] == "Iowa (AMS state average)"
    assert first["price"] == 4.01
    assert first["unit"] == "bu"
    assert "Iowa" in data.text
    assert "Quebec" in data.text


def test_build_full_report_newsletter_and_social() -> None:
    data = _build_full()
    newsletter = data.newsletter
    assert newsletter["issue_key"] == "daily-2026-12-04"
    assert "$4.49/bu" in newsletter["text"]
    assert "Iowa" in newsletter["text"]
    assert "ZCZ26" in newsletter["html"]
    assert newsletter["delivery"]["enabled"] is False
    posts = {post["platform"]: post for post in data.social_posts}
    assert set(posts) == {"x", "facebook", "linkedin"}
    x_post = posts["x"]
    assert x_post["within_limit"] is True
    assert x_post["chars"] <= 280
    assert x_post["postable"] is True
    assert "$4.49/bu" in x_post["text"]
    assert "2026-12-03" in x_post["text"]
    for post in data.social_posts:
        assert post["within_limit"] is True


def test_build_empty_report_invents_nothing() -> None:
    data = build_daily_market_report(
        None,
        REPORT_DATE,
        org_id=None,
        settlements_payload={"as_of": None, "rows": []},
        regional_payload={"groups": []},
        price_rows={"Corn": [], "Soybeans": [], "Wheat": []},
        research_rows=[],
        upcoming_events=[],
        generated_at=datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc),
    )
    assert data.futures["empty"] is True
    assert data.regional["empty"] is True
    assert "No futures settlements on file" in data.text
    assert "No regional averages or trades on file" in data.text
    assert "449" not in data.text
    assert "449" not in data.newsletter["text"]
    posts = {post["platform"]: post for post in data.social_posts}
    assert posts["x"]["postable"] is False
    assert "no new market data" in posts["x"]["text"].casefold()


def test_newsletter_draft_futures_and_regional_sections() -> None:
    data = _build_full()
    draft = generate_daily_draft(
        None,
        REPORT_DATE,
        price_rows=_price_rows(),
        research_rows=_research_rows(),
        upcoming_events=[],
        futures_section=data.futures,
        regional_section=data.regional,
        generated_at=datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc),
    )
    kinds = [section["kind"] for section in draft.sections]
    assert "futures" in kinds
    assert "regional_prices" in kinds
    assert "ZCZ26" in draft.text
    assert "Iowa" in draft.text
    assert "Iowa" in draft.html


def test_newsletter_draft_without_sections_is_honestly_empty() -> None:
    draft = generate_daily_draft(
        None,
        REPORT_DATE,
        price_rows={"Corn": [], "Soybeans": [], "Wheat": []},
        research_rows=[],
        upcoming_events=[],
        generated_at=datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc),
    )
    kinds = {section["kind"]: section for section in draft.sections}
    assert kinds["futures"]["empty"] is True
    assert kinds["regional_prices"]["empty"] is True
    assert "No futures settlements on file" in draft.text


def test_social_posts_fit_limits() -> None:
    posts = build_social_posts(
        report_date=REPORT_DATE,
        futures_items=[
            {"commodity": "Corn", "contract_month": "Dec 2026", "settle": 449.0},
            {"commodity": "Soybeans", "contract_month": "Jan 2027", "settle": 1244.0},
            {"commodity": "Wheat (SRW)", "contract_month": "Dec 2026", "settle": 565.5},
        ],
        regional_items=[
            {"region": "Iowa (AMS state average)", "commodity_name": "Corn",
             "price_kind": "regional_average", "price": 4.01, "unit": "bu",
             "currency": "USD"},
        ],
        top_bids=[{"cash_price_bu": 5.45, "company_name": "Test Elevator Co.", "location": "Testville"}],
        futures_as_of="2026-12-03",
    )
    by_platform = {post["platform"]: post for post in posts}
    assert by_platform["x"]["chars"] <= 280
    assert by_platform["facebook"]["chars"] <= 500
    assert by_platform["linkedin"]["chars"] <= 700
    assert all(post["within_limit"] for post in posts)
    assert all(post["postable"] for post in posts)


def _sqlite_session():
    # Create only the tables this test needs (same pattern as
    # test_regional_prices.py): a full Base.metadata.create_all
    # fails on SQLite because unrelated tables use Postgres JSONB.
    from sqlalchemy import JSON, create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    Base.metadata.tables["price_snapshots"].c.raw_payload_json.type = JSON()
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    for table in (
        "organizations",
        "sources",
        "commodities",
        "price_snapshots",
        "normalized_prices",
        "daily_market_reports",
    ):
        Base.metadata.tables[table].create(bind=engine)
    return sessionmaker(bind=engine)()


def test_store_round_trip_and_upsert_sqlite() -> None:
    db = _sqlite_session()
    try:
        org = Organization(id=ORG_ID, name="GrainBids Demo Org")
        db.add(org)
        db.commit()
        data = build_daily_market_report(
            db,
            REPORT_DATE,
            org_id=ORG_ID,
            settlements_payload=_settlements_payload(),
            regional_payload=_regional_payload(),
            price_rows=_price_rows(),
            research_rows=_research_rows(),
            upcoming_events=[],
            compiled_report=_compiled(),
            generated_at=datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc),
        )
        row = store_daily_market_report(db, org_id=ORG_ID, data=data)
        assert row.issue_key == "daily-2026-12-04"
        assert row.payload["futures"]["items"][0]["settle"] == 449.0
        # A re-run for the same day upserts instead of duplicating.
        row2 = store_daily_market_report(db, org_id=ORG_ID, data=data)
        assert row2.id == row.id
        from sqlalchemy import func, select

        count = db.execute(
            select(func.count()).select_from(DailyMarketReport)
        ).scalar_one()
        assert count == 1
        serialized = serialize_daily_report(row2)
        assert serialized["issue_key"] == "daily-2026-12-04"
        assert serialized["newsletter"]["issue_key"] == "daily-2026-12-04"
        assert len(serialized["social_posts"]) == 3
    finally:
        db.close()


def _route_client(db):
    app = FastAPI()
    app.include_router(daily_report_router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_request_context] = lambda: RequestContext(
        org_id=ORG_ID, user_email=None, user_role="admin"
    )
    return TestClient(app)


def test_routes_latest_by_date_and_social() -> None:
    db = _sqlite_session()
    try:
        org = Organization(id=ORG_ID, name="GrainBids Demo Org")
        db.add(org)
        db.commit()
        data = build_daily_market_report(
            db,
            REPORT_DATE,
            org_id=ORG_ID,
            settlements_payload=_settlements_payload(),
            regional_payload=_regional_payload(),
            price_rows=_price_rows(),
            research_rows=_research_rows(),
            upcoming_events=[],
            compiled_report=_compiled(),
            generated_at=datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc),
        )
        store_daily_market_report(db, org_id=ORG_ID, data=data)
        client = _route_client(db)
        latest = client.get("/api/market-report/daily")
        assert latest.status_code == 200, latest.text
        assert latest.json()["issue_key"] == "daily-2026-12-04"
        assert "$4.49/bu" in latest.json()["text"]
        by_date = client.get("/api/market-report/daily/2026-12-04")
        assert by_date.status_code == 200
        assert by_date.json()["date"] == "2026-12-04"
        social = client.get("/api/market-report/daily/2026-12-04/social")
        assert social.status_code == 200
        assert len(social.json()["posts"]) == 3
        assert social.json()["posts"][0]["platform"] == "x"
        missing = client.get("/api/market-report/daily/2026-12-05")
        assert missing.status_code == 404
        bad = client.get("/api/market-report/daily/not-a-date")
        assert bad.status_code == 400
    finally:
        db.close()


def test_routes_empty_database_404() -> None:
    db = _sqlite_session()
    try:
        client = _route_client(db)
        response = client.get("/api/market-report/daily")
        assert response.status_code == 404
    finally:
        db.close()


def _store_fixture_report(db, report_date: date, generated_at: datetime) -> None:
    data = build_daily_market_report(
        db,
        report_date,
        org_id=ORG_ID,
        settlements_payload=_settlements_payload(),
        regional_payload=_regional_payload(),
        price_rows=_price_rows(),
        research_rows=_research_rows(),
        upcoming_events=[],
        compiled_report=_compiled(),
        generated_at=generated_at,
    )
    store_daily_market_report(db, org_id=ORG_ID, data=data)


def test_serialize_includes_data_as_of() -> None:
    db = _sqlite_session()
    try:
        org = Organization(id=ORG_ID, name="GrainBids Demo Org")
        db.add(org)
        db.commit()
        _store_fixture_report(db, REPORT_DATE, datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc))
        client = _route_client(db)
        latest = client.get("/api/market-report/daily")
        assert latest.status_code == 200, latest.text
        # Resolved from the AMS settlements date (futures first).
        assert latest.json()["data_as_of"] == "2026-12-03"
        by_date = client.get("/api/market-report/daily/2026-12-04")
        assert by_date.json()["data_as_of"] == "2026-12-03"
    finally:
        db.close()


def test_archive_lists_reports_newest_first() -> None:
    db = _sqlite_session()
    try:
        org = Organization(id=ORG_ID, name="GrainBids Demo Org")
        db.add(org)
        db.commit()
        _store_fixture_report(db, date(2026, 12, 3), datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc))
        _store_fixture_report(db, REPORT_DATE, datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc))
        client = _route_client(db)
        # "archive" must hit the archive handler, not the {date} route.
        response = client.get("/api/market-report/daily/archive")
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["count"] == 2
        assert [r["date"] for r in body["reports"]] == ["2026-12-04", "2026-12-03"]
        assert [r["issue_key"] for r in body["reports"]] == [
            "daily-2026-12-04",
            "daily-2026-12-03",
        ]
        assert body["reports"][0]["data_as_of"] == "2026-12-03"
        assert body["reports"][0]["subject"].startswith("GrainBids Daily Market Report")
    finally:
        db.close()


def test_archive_limit_and_empty() -> None:
    db = _sqlite_session()
    try:
        client = _route_client(db)
        empty = client.get("/api/market-report/daily/archive")
        assert empty.status_code == 200
        assert empty.json() == {"reports": [], "count": 0}
        org = Organization(id=ORG_ID, name="GrainBids Demo Org")
        db.add(org)
        db.commit()
        _store_fixture_report(db, date(2026, 12, 3), datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc))
        _store_fixture_report(db, REPORT_DATE, datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc))
        limited = client.get("/api/market-report/daily/archive?limit=1")
        assert limited.status_code == 200
        assert limited.json()["count"] == 1
        assert limited.json()["reports"][0]["date"] == "2026-12-04"
    finally:
        db.close()


def test_job_write_output_files() -> None:
    data = _build_full()
    with tempfile.TemporaryDirectory() as tmp:
        written = write_output_files(tmp, data)
        assert set(written) == {
            "report-2026-12-04.txt",
            "report-2026-12-04.html",
            "newsletter-2026-12-04.txt",
            "newsletter-2026-12-04.html",
            "social-2026-12-04.txt",
        }
        report_text = (Path(tmp) / "report-2026-12-04.txt").read_text(encoding="utf-8")
        assert "$4.49/bu" in report_text
        assert "Iowa" in report_text
        newsletter_text = (Path(tmp) / "newsletter-2026-12-04.txt").read_text(encoding="utf-8")
        assert "Preview only" in newsletter_text
        social_text = (Path(tmp) / "social-2026-12-04.txt").read_text(encoding="utf-8")
        assert "nothing was sent" in social_text.casefold() or "nothing posted" in social_text.casefold()
