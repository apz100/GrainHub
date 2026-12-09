"""CFTC Disaggregated COT (futures+options combined, dataset kh3c-gbw2).

Parser + fetcher + warmup-target wiring. The fixture is recorded
live: 2026-12-01 rows (CORN, SOYBEANS, WHEAT-SRW, WHEAT-HRSpring,
CANOLA) verbatim from publicreporting.cftc.gov/resource/kh3c-gbw2.json
on 2026-12-08, trimmed to the fields the parser reads, plus one
non-grain market (GULF # 6 FUEL OIL CRACK) and one real prior-week
CORN row (2026-11-24, OI 2260541) to prove date filtering. No live
API calls are made from these tests.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.jobs import warm_research_cache as warmup  # noqa: E402
from app.services.research import (  # noqa: E402
    ResearchUpstreamError,
    fetch_commitments_of_traders_disaggregated,
    parse_commitments_of_traders_disaggregated_text,
)
from app.services.research_cache import TTL_HOURS  # noqa: E402

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "cot_disaggregated_latest.json"


def _fixture_text() -> str:
    return FIXTURE_PATH.read_text(encoding="utf-8")


def test_parse_disaggregated_keeps_latest_grain_week_only() -> None:
    values = parse_commitments_of_traders_disaggregated_text(_fixture_text())
    by_key = {(v["commodity"], v["metric"]): v["value"] for v in values}
    # Verbatim live values, week of 2026-12-01.
    assert by_key[("Corn", "open_interest")] == "2231256"
    assert by_key[("Corn", "producer_long")] == "541280"
    assert by_key[("Corn", "producer_short")] == "826956"
    assert by_key[("Corn", "swap_long")] == "323419"
    # Double-underscore upstream fields, read as-is.
    assert by_key[("Corn", "swap_short")] == "12215"
    assert by_key[("Corn", "swap_spread")] == "67759"
    assert by_key[("Corn", "managed_money_long")] == "217964"
    assert by_key[("Corn", "managed_money_short")] == "326334"
    assert by_key[("Corn", "managed_money_spread")] == "349287"
    assert by_key[("Corn", "other_long")] == "86343"
    assert by_key[("Corn", "other_spread")] == "415150"
    assert by_key[("Soybeans", "open_interest")] == "1186724"
    assert by_key[("Wheat (SRW)", "open_interest")] == "552292"
    # Spring wheat arrives as WHEAT-HRSPRING (MIAX), not WHEAT-HRS.
    assert by_key[("Wheat (HRS)", "open_interest")] == "62511"
    # Canola is covered by the CFTC dataset itself.
    assert by_key[("Canola", "open_interest")] == "345510"
    assert by_key[("Canola", "producer_long")] == "203433"
    # Older week and non-grain markets are excluded entirely.
    assert "2260541" not in by_key.values()
    assert not any("FUEL OIL" in str(v.get("market", "")) for v in values)
    assert all(v["report_date"] == "2026-12-01" for v in values)
    assert all(v["unit"] == "contracts" for v in values)
    assert all(v["source"] == "CFTC Commitments of Traders (Disaggregated)" for v in values)
    assert all(v["market"] for v in values)


def test_parse_disaggregated_exact_category_values() -> None:
    """Pin the full category split for one market, not just OI."""
    values = parse_commitments_of_traders_disaggregated_text(_fixture_text())
    by_key = {(v["commodity"], v["metric"]): v["value"] for v in values}
    assert by_key[("Canola", "producer_short")] == "165956"
    assert by_key[("Canola", "swap_long")] == "2825"
    assert by_key[("Canola", "swap_short")] == "9799"
    assert by_key[("Canola", "managed_money_long")] == "55332"
    assert by_key[("Canola", "managed_money_short")] == "61526"
    assert by_key[("Canola", "other_long")] == "7926"
    assert by_key[("Canola", "other_short")] == "32141"


def test_parse_disaggregated_skips_missing_fields() -> None:
    rows = json.loads(_fixture_text())
    corn = next(r for r in rows if r["contract_market_name"] == "CORN")
    del corn["m_money_positions_spread"]
    values = parse_commitments_of_traders_disaggregated_text(json.dumps(rows))
    by_key = {(v["commodity"], v["metric"]): v["value"] for v in values}
    assert ("Corn", "managed_money_spread") not in by_key
    assert by_key[("Corn", "open_interest")] == "2231256"


def test_parse_disaggregated_returns_nothing_for_bad_input() -> None:
    assert parse_commitments_of_traders_disaggregated_text("not json") == []
    assert parse_commitments_of_traders_disaggregated_text("{}") == []
    assert parse_commitments_of_traders_disaggregated_text("") == []


def test_fetch_disaggregated_parses_live_shape(monkeypatch) -> None:
    """Fetcher passes the Socrata payload straight to the parser."""
    import requests

    class FakeResponse:
        status_code = 200
        text = _fixture_text()

        def json(self):  # pragma: no cover - parser uses .text
            return json.loads(self.text)

    captured: dict = {}

    def fake_get(url, *, params=None, headers=None, timeout=None):
        captured["url"] = url
        captured["params"] = params
        return FakeResponse()

    monkeypatch.setattr(requests, "get", fake_get)
    values = fetch_commitments_of_traders_disaggregated()
    assert captured["url"].endswith("/resource/kh3c-gbw2.json")
    assert captured["params"]["$limit"] == "500"
    assert {(v["commodity"], v["metric"]): v["value"] for v in values}[
        ("Corn", "open_interest")
    ] == "2231256"


def test_fetch_disaggregated_raises_on_upstream_error(monkeypatch) -> None:
    import requests

    class FakeResponse:
        status_code = 503
        text = ""

    monkeypatch.setattr(requests, "get", lambda *a, **k: FakeResponse())
    with pytest.raises(ResearchUpstreamError):
        fetch_commitments_of_traders_disaggregated()


def test_warmup_has_cot_disaggregated_target() -> None:
    targets = warmup.build_targets(None, 2026, dry_run=True)
    matches = [t for t in targets if (t.dataset, t.cache_key) == ("cot_disaggregated", "latest")]
    assert len(matches) == 1
    assert matches[0].source == "CFTC Commitments of Traders (Disaggregated)"
    # Weekly publication: 7-day TTL, following the other weeklies.
    assert TTL_HOURS["cot_disaggregated"] == 24 * 7


def test_route_serves_warmed_disaggregated_rows(monkeypatch) -> None:
    """The new GET route reads the warmed cache row (hit), no upstream."""
    import uuid

    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session as _Session
    from sqlalchemy.pool import StaticPool

    import app.api.routes.research as research_route
    from app.core.request_context import RequestContext, get_request_context
    from app.db.base import Base
    from app.db.session import get_db
    from app.services.research_cache import get_or_fetch

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.tables["research_cache_entries"].create(bind=engine)
    session = _Session(bind=engine)
    org_id = uuid.uuid4()
    try:
        rows = parse_commitments_of_traders_disaggregated_text(_fixture_text())
        get_or_fetch(
            session,
            dataset="cot_disaggregated",
            cache_key="latest",
            source="CFTC Commitments of Traders (Disaggregated)",
            fetcher=lambda: {"rows": rows},
        )

        def tripwire(*args, **kwargs):
            raise AssertionError("route must not call upstream after warmup")

        monkeypatch.setattr(
            research_route, "fetch_commitments_of_traders_disaggregated", tripwire
        )
        app = FastAPI()
        app.include_router(research_route.router)
        app.dependency_overrides[get_db] = lambda: session
        app.dependency_overrides[get_request_context] = lambda: RequestContext(
            org_id=org_id, user_email="test@example.com", user_role="admin"
        )
        client = TestClient(app)
        resp = client.get("/api/research/commitments-of-traders")
        assert resp.status_code == 200
        assert resp.json()["cache"]["state"] == "hit"
        assert resp.json()["source"] == "CFTC Commitments of Traders (Disaggregated)"
        commodities = sorted({r["commodity"] for r in resp.json()["rows"]})
        assert commodities == ["Canola", "Corn", "Soybeans", "Wheat (HRS)", "Wheat (SRW)"]
        canola = client.get("/api/research/commitments-of-traders?commodity=Canola")
        assert canola.status_code == 200
        assert {r["metric"] for r in canola.json()["rows"]} >= {
            "open_interest", "producer_long", "managed_money_short",
        }
        assert all(r["commodity"] == "Canola" for r in canola.json()["rows"])
    finally:
        session.close()
