"""Tests for the public regional-prices page API.

Route tests run the regional_prices router standalone with the DB
dependency overridden by a fake session (same pattern as
test_best_bids.py). Critically, no request-context override is
installed and no auth headers are sent: the endpoint must work
publicly. No real database, no external calls, no invented prices.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api.routes.regional_prices import router as regional_prices_router  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.models.normalized_price import NormalizedPrice  # noqa: E402
from app.models.price_snapshot import PriceSnapshot  # noqa: E402


class _FakeResult:
    def __init__(self, *, rows=None) -> None:
        self._rows = list(rows or [])

    def all(self):
        return list(self._rows)


class _FakeSession:
    def __init__(self, *, price_rows=None) -> None:
        self._price_rows = list(price_rows or [])

    def execute(self, query):
        return _FakeResult(rows=self._price_rows)


def _make_snapshot(captured_at):
    return PriceSnapshot(
        id=uuid.uuid4(),
        source_id=uuid.uuid4(),
        commodity_id=uuid.uuid4(),
        captured_at=captured_at,
    )


def _make_price(captured_at, **overrides):
    values = {
        "snapshot_id": uuid.uuid4(),
        "location": "Iowa (AMS state average)",
        "commodity_name": "Corn",
        "cash_price_bu": Decimal("4.01"),
        "cash_price_mt": Decimal("157.87"),
        "basis": Decimal("0.25"),
        "delivery_label": "Current",
        "source_name": "AMS Iowa Daily Cash Grain Bids",
        "composite_key": "iowa|corn|current|",
        "price_kind": "regional_average",
        "currency": "USD",
    }
    values.update(overrides)
    return NormalizedPrice(**values)


def _pair(captured_at, **overrides):
    return (_make_price(captured_at, **overrides), _make_snapshot(captured_at))


def _make_client(db):
    # Deliberately no get_request_context override and no auth headers:
    # this endpoint is public.
    test_app = FastAPI()
    test_app.include_router(regional_prices_router)

    def override_db():
        yield db

    test_app.dependency_overrides[get_db] = override_db
    return TestClient(test_app)


def test_regional_prices_works_without_auth_headers() -> None:
    captured = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    rows = [_pair(captured)]
    client = _make_client(_FakeSession(price_rows=rows))
    response = client.get("/api/regional-prices")  # no headers at all
    assert response.status_code == 200
    body = response.json()
    assert body["row_count"] == 1
    group = body["groups"][0]
    assert group["region"] == "Iowa (AMS state average)"
    assert group["currency"] == "USD"
    row = group["rows"][0]
    assert row["commodity_name"] == "Corn"
    assert row["price_kind"] == "regional_average"
    assert row["price"] == 4.01
    assert row["unit"] == "bu"
    assert row["basis"] == 0.25
    assert row["delivery_label"] == "Current"
    assert row["quote_date"] == "2026-11-30"
    assert row["source"] == "AMS Iowa Daily Cash Grain Bids"
    assert row["currency"] == "USD"
    assert row["currency_unknown"] is False


def test_regional_prices_returns_empty_groups_when_no_prices_exist() -> None:
    client = _make_client(_FakeSession(price_rows=[]))
    response = client.get("/api/regional-prices")
    assert response.status_code == 200
    assert response.json()["groups"] == []
    assert response.json()["row_count"] == 0
    response = client.get("/api/regional-prices", params={"commodity": "corn"})
    assert response.status_code == 200
    assert response.json()["groups"] == []


def test_regional_prices_excludes_cash_bids() -> None:
    captured = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    rows = [
        _pair(captured, price_kind="regional_average"),
        _pair(captured, price_kind="cash_bid", location="Testville Elevator"),
    ]
    client = _make_client(_FakeSession(price_rows=rows))
    body = client.get("/api/regional-prices").json()
    assert body["row_count"] == 1
    assert body["groups"][0]["rows"][0]["price_kind"] == "regional_average"


def test_regional_prices_includes_trades_and_filters_by_kind() -> None:
    captured = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    rows = [
        _pair(captured, price_kind="regional_average"),
        _pair(
            captured,
            price_kind="trade",
            location="Winkler, MB",
            commodity_name="Canola",
            cash_price_bu=Decimal("13.50"),
            cash_price_mt=None,
            basis=None,
            delivery_label="01/04/27 – 03/31/27",
            source_name="Johnston's Daily Trades",
            currency="CAD",
        ),
    ]
    client = _make_client(_FakeSession(price_rows=rows))
    body = client.get("/api/regional-prices").json()
    assert body["row_count"] == 2
    assert {r["price_kind"] for g in body["groups"] for r in g["rows"]} == {
        "regional_average",
        "trade",
    }

    body = client.get("/api/regional-prices", params={"kind": "trade"}).json()
    assert body["row_count"] == 1
    assert body["groups"][0]["rows"][0]["price_kind"] == "trade"

    body = client.get("/api/regional-prices", params={"kind": "regional_average"}).json()
    assert body["row_count"] == 1
    assert body["groups"][0]["rows"][0]["price_kind"] == "regional_average"

    response = client.get("/api/regional-prices", params={"kind": "cash_bid"})
    assert response.status_code == 400


def test_regional_prices_filters_by_commodity_and_region() -> None:
    captured = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    rows = [
        _pair(captured, commodity_name="Corn"),
        _pair(
            captured,
            commodity_name="Soybeans",
            location="Illinois (AMS state average)",
            cash_price_bu=Decimal("11.63"),
        ),
    ]
    client = _make_client(_FakeSession(price_rows=rows))
    body = client.get("/api/regional-prices", params={"commodity": "soy"}).json()
    assert body["row_count"] == 1
    assert body["groups"][0]["rows"][0]["commodity_name"] == "Soybeans"

    body = client.get("/api/regional-prices", params={"region": "illinois"}).json()
    assert body["row_count"] == 1
    assert body["groups"][0]["region"] == "Illinois (AMS state average)"


def test_regional_prices_groups_by_currency_with_unknown_last() -> None:
    captured = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    rows = [
        _pair(captured, currency="USD"),
        _pair(
            captured,
            location="Manitoba Region 1",
            commodity_name="Wheat",
            cash_price_bu=None,
            cash_price_mt=Decimal("293.64"),
            basis=None,
            delivery_label="Spot",
            source_name="PDQ",
            currency="CAD",
        ),
        _pair(
            captured,
            location="Somewhere",
            commodity_name="Oats",
            cash_price_bu=Decimal("3.10"),
            currency=None,
        ),
    ]
    client = _make_client(_FakeSession(price_rows=rows))
    body = client.get("/api/regional-prices").json()
    assert body["row_count"] == 3
    assert [g["currency"] for g in body["groups"]] == ["CAD", "USD", None]
    assert body["groups"][2]["currency_unknown"] is True


def test_regional_prices_mt_only_row_uses_mt_price() -> None:
    captured = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    rows = [
        _pair(
            captured,
            location="Quebec",
            commodity_name="Soybeans",
            cash_price_bu=None,
            cash_price_mt=Decimal("607.41"),
            basis=None,
            delivery_label="Immediate delivery",
            source_name="GrainWiz",
            currency="CAD",
        ),
    ]
    client = _make_client(_FakeSession(price_rows=rows))
    row = client.get("/api/regional-prices").json()["groups"][0]["rows"][0]
    assert row["price"] == 607.41
    assert row["unit"] == "mt"
    assert row["cash_price_bu"] is None
    assert row["cash_price_mt"] == 607.41


def test_regional_prices_keeps_only_the_latest_row_per_region_commodity() -> None:
    old = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)
    new = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    rows = [
        _pair(old, cash_price_bu=Decimal("3.90")),
        _pair(new, cash_price_bu=Decimal("4.01")),
    ]
    client = _make_client(_FakeSession(price_rows=rows))
    body = client.get("/api/regional-prices").json()
    assert body["row_count"] == 1
    assert body["groups"][0]["rows"][0]["price"] == 4.01
    assert body["groups"][0]["rows"][0]["quote_date"] == "2026-11-30"


def test_regional_prices_response_contains_no_user_data() -> None:
    captured = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    client = _make_client(_FakeSession(price_rows=[_pair(captured)]))
    response = client.get("/api/regional-prices")
    assert response.status_code == 200
    lowered = response.text.lower()
    for forbidden in ("watchlist", "alert", "user", "password", "email", "account"):
        assert forbidden not in lowered


# --- Real-database check -------------------------------------------------
# The fake-session tests above cannot catch a broken SQL query (the
# fake ignores WHERE clauses). This one runs the route's actual query
# — join, kind filter, price-present filter, defer — against a real
# SQLite database seeded with rows shaped like the stored AMS, PDQ
# and Johnston's rows.

def _real_session():
    from sqlalchemy import JSON, create_engine  # noqa: PLC0415
    from sqlalchemy.orm import Session  # noqa: PLC0415
    from sqlalchemy.pool import StaticPool  # noqa: PLC0415

    from app.db.base import Base  # noqa: PLC0415
    from app.models.commodity import Commodity  # noqa: PLC0415
    from app.models.organization import Organization  # noqa: PLC0415
    from app.models.source import Source  # noqa: PLC0415

    Base.metadata.tables["price_snapshots"].c.raw_payload_json.type = JSON()
    # StaticPool + check_same_thread=False: TestClient serves the
    # request on another thread, which must share this in-memory DB.
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    for table in ("organizations", "sources", "commodities", "price_snapshots", "normalized_prices"):
        Base.metadata.tables[table].create(bind=engine)
    session = Session(bind=engine)
    org_id = uuid.uuid4()
    session.add(Organization(id=org_id, name="Regional Test Org"))
    source = Source(id=uuid.uuid4(), org_id=org_id, name="test-source", source_type="automated")
    commodity = Commodity(id=uuid.uuid4(), name="Corn")
    session.add_all([source, commodity])
    session.flush()
    captured = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    snapshot = PriceSnapshot(
        id=uuid.uuid4(),
        source_id=source.id,
        commodity_id=commodity.id,
        captured_at=captured,
    )
    session.add(snapshot)
    session.flush()

    def add_row(**overrides):
        values = {
            "snapshot_id": snapshot.id,
            "location": "Iowa (AMS state average)",
            "commodity_name": "Corn",
            "cash_price_bu": Decimal("4.01"),
            "cash_price_mt": Decimal("157.87"),
            "basis": Decimal("0.25"),
            "delivery_label": "Current",
            "source_name": "AMS Iowa Daily Cash Grain Bids",
            "composite_key": f"row-{uuid.uuid4()}",
            "price_kind": "regional_average",
            "currency": "USD",
        }
        values.update(overrides)
        session.add(NormalizedPrice(**values))

    add_row()  # AMS state average, USD, $/bu
    add_row(  # PDQ regional average, CAD, $/MT only
        location="Manitoba Region 1",
        commodity_name="Wheat",
        cash_price_bu=None,
        cash_price_mt=Decimal("293.64"),
        basis=None,
        delivery_label="Spot",
        source_name="PDQ",
        currency="CAD",
    )
    add_row(  # Johnston's trade, CAD
        location="Winkler, MB",
        commodity_name="Canola",
        cash_price_bu=Decimal("13.50"),
        cash_price_mt=None,
        basis=None,
        delivery_label="01/04/27 – 03/31/27",
        source_name="Johnston's Daily Trades",
        price_kind="trade",
        currency="CAD",
    )
    add_row(  # standing cash bid: must never appear here
        location="Testville Elevator",
        commodity_name="Corn",
        cash_price_bu=Decimal("5.25"),
        source_name="Great Lakes Grain",
        price_kind="cash_bid",
        currency="USD",
    )
    session.commit()
    return session


def test_regional_prices_real_db_end_to_end() -> None:
    session = _real_session()
    client = _make_client(session)
    response = client.get("/api/regional-prices")
    assert response.status_code == 200
    body = response.json()
    assert body["row_count"] == 3
    kinds = {r["price_kind"] for g in body["groups"] for r in g["rows"]}
    assert kinds == {"regional_average", "trade"}
    assert "Testville Elevator" not in [g["region"] for g in body["groups"]]
    # The MT-only PDQ row still shows a price, in $/MT.
    pdq = [r for g in body["groups"] for r in g["rows"] if r["source"] == "PDQ"][0]
    assert pdq["price"] == 293.64
    assert pdq["unit"] == "mt"
    # The page reads exactly these fields; assert the shape it needs.
    row = body["groups"][0]["rows"][0]
    for field in (
        "region",
        "commodity_name",
        "price_kind",
        "price",
        "unit",
        "basis",
        "delivery_label",
        "quote_date",
        "source",
    ):
        assert field in row
    session.close()
