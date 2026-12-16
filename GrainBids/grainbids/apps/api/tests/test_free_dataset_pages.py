"""Dataset pages are free content (Adam's decision, 2026-12-15).

Raw public datasets (USDA/EIA/USGS numbers) serve without a
subscription — they are the shop window. The composed analysis
briefing stays behind Research Pro (402). These tests seed NO
subscription row, so the org is Free: every dataset route must
answer 200 (or ethanol's honest 503 awaiting the EIA key), and
/analysis must still answer 402.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.api.routes.research as research_route  # noqa: E402
import app.api.routes.research_news as research_news_route  # noqa: E402
from app.core.request_context import RequestContext, get_request_context  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402

ORG_ID = uuid.uuid4()


def _client() -> TestClient:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.tables["research_cache_entries"].create(bind=engine)
    Base.metadata.tables["subscriptions"].create(bind=engine)
    session = Session(bind=engine)
    app = FastAPI()
    app.include_router(research_route.router)
    app.include_router(research_news_route.router)
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_request_context] = lambda: RequestContext(
        org_id=ORG_ID, user_email=None, user_role="member"
    )
    return TestClient(app)


def test_research_dataset_routes_serve_free_org(monkeypatch) -> None:
    monkeypatch.setattr(
        research_route, "fetch_fas_psd_country", lambda **kw: []
    )
    monkeypatch.setattr(research_route, "_psd_names", lambda db, kind: {})
    monkeypatch.setattr(research_route, "_psd_country_names", lambda db: {})
    monkeypatch.setattr(research_route, "parse_fas_psd_rows", lambda rows, **kw: [])
    monkeypatch.setattr(research_route, "fetch_export_sales", lambda: [])
    monkeypatch.setattr(research_route, "fetch_export_inspections", lambda: [])
    monkeypatch.setattr(research_route, "fetch_crop_progress", lambda: [])
    client = _client()
    for path in (
        "/api/research/fas-psd/country",
        "/api/research/export-sales",
        "/api/research/export-inspections",
        "/api/research/crop-progress/latest",
    ):
        response = client.get(path)
        assert response.status_code == 200, path
        assert response.json()["rows"] == []


def test_news_dataset_routes_serve_free_org(monkeypatch) -> None:
    monkeypatch.setattr(
        research_news_route,
        "fetch_nass_news",
        lambda limit=50: {"items": [], "count": 0, "grain_related_count": 0},
    )
    monkeypatch.setattr(
        research_news_route, "fetch_drought", lambda: {"states": []}
    )
    monkeypatch.setattr(
        research_news_route,
        "fetch_barge",
        lambda: {"rates": [], "movements": [], "unavailable": []},
    )
    monkeypatch.setattr(
        research_news_route,
        "fetch_river_levels",
        lambda: {"gauges": [], "unavailable": []},
    )
    client = _client()
    for path in (
        "/api/research/news",
        "/api/research/drought",
        "/api/research/barge",
        "/api/research/river-levels",
    ):
        response = client.get(path)
        assert response.status_code == 200, path


def test_ethanol_free_org_gets_honest_503_not_402() -> None:
    # No EIA key in the test environment: the awaiting-key state must
    # surface as 503, not be masked by the old paywall 402.
    response = _client().get("/api/research/ethanol")
    assert response.status_code == 503
    assert "EIA" in response.json()["detail"]


def test_analysis_still_paywalled_for_free_org() -> None:
    response = _client().get("/api/research/analysis")
    assert response.status_code == 402
