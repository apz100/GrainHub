"""Regression: /wasde and /crop-progress must not 500.

Both routes delegate to list_reports(); calling it without an explicit
limit left the FastAPI Query default object in place, so SQLAlchemy
received it as the LIMIT value and the live routes returned 500
(verified on grainhub-api.onrender.com, 2026-12-15).
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.api.routes.research as research_route  # noqa: E402
from app.core.request_context import RequestContext, get_request_context  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.models.research_report import ResearchReport  # noqa: E402

ORG_ID = uuid.uuid4()


def _client() -> TestClient:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.tables["research_reports"].create(bind=engine)
    session = Session(bind=engine)
    session.add(
        ResearchReport(
            org_id=ORG_ID,
            report_type="wasde",
            commodity="Corn",
            report_date="2026-12-09",
            source="USDA WASDE",
            payload={"values": []},
        )
    )
    session.commit()

    app = FastAPI()
    app.include_router(research_route.router)
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_request_context] = lambda: RequestContext(
        org_id=ORG_ID, user_email="test@example.com", user_role="admin"
    )
    return TestClient(app, raise_server_exceptions=False)


def test_wasde_route_returns_reports() -> None:
    response = _client().get("/api/research/wasde?limit=50")
    assert response.status_code == 200
    assert response.json()["count"] == 1


def test_crop_progress_route_returns_empty_list() -> None:
    response = _client().get("/api/research/crop-progress")
    assert response.status_code == 200
    assert response.json() == {"reports": [], "count": 0}
