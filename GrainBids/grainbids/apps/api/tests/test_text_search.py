"""Full-set company/town text search (AgriCharts fix, 2026-12-28).

Search used to read top-cash preview pools, so most AgriCharts /
Farm Market News rows never surfaced. These tests pin, on SQLite:
company search returns every matching bid (not a top-cash slice),
FMN town rows display as "Town · Farm Market News" with no invented
company, basis-only rows are labelled not hidden, and regional
averages / FOB labels are excluded.
"""

from __future__ import annotations

import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import JSON, create_engine  # noqa: E402
from sqlalchemy.dialects.postgresql import JSONB  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.api.routes.normalized_prices as np_route  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.models.commodity import Commodity  # noqa: E402
from app.models.company import Company  # noqa: E402
from app.models.location import Location  # noqa: E402
from app.models.normalized_price import NormalizedPrice  # noqa: E402
from app.models.organization import Organization  # noqa: E402
from app.models.price_snapshot import PriceSnapshot  # noqa: E402
from app.models.source import Source  # noqa: E402

ORG_ID = uuid.uuid4()
NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)
_TABLES = (
    "organizations", "sources", "commodities", "companies", "locations",
    "price_snapshots", "normalized_prices", "ingestion_runs",
)


def _session() -> Session:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    for name in _TABLES:
        table = Base.metadata.tables[name]
        for column in table.columns:
            if isinstance(column.type, JSONB):
                column.type = JSON()
        table.create(engine, checkfirst=True)
    db = Session(engine)
    db.add(Organization(id=ORG_ID, name="GrainBids"))
    db.commit()
    return db


def _seed(db: Session) -> None:
    commodity = Commodity(id=uuid.uuid4(), name="Corn")
    kokomo = Company(id=uuid.uuid4(), org_id=ORG_ID, name="Kokomo Grain",
                     canonical_key="kokomo grain")
    lac = Company(id=uuid.uuid4(), org_id=ORG_ID,
                  name="London Agricultural Commodities",
                  canonical_key="london agricultural commodities")
    db.add_all([commodity, kokomo, lac])
    sources = {}
    for name in ("Kokomo Grain", "fmn", "lac"):
        source = Source(id=uuid.uuid4(), org_id=ORG_ID, name=name,
                        source_type="automated")
        sources[name] = source
        db.add(source)
    db.flush()
    snapshots = {}
    for name, source in sources.items():
        snap = PriceSnapshot(id=uuid.uuid4(), source_id=source.id,
                             commodity_id=commodity.id, captured_at=NOW,
                             raw_payload_json={})
        snapshots[name] = snap
        db.add(snap)
    db.flush()

    def price(source_name, location, *, company_id=None, cash=None, basis=None,
              kind="cash_bid", canonical=False, delivery="January 2027"):
        db.add(NormalizedPrice(
            id=uuid.uuid4(), snapshot_id=snapshots[source_name].id,
            company_id=company_id, location=location, commodity_name="Corn",
            source_name=source_name, delivery_label=delivery,
            futures_month="March 2027", currency="USD",
            futures_price=4.50 if cash is not None else None,
            basis=basis, cash_price_bu=cash,
            cash_price_mt=(cash * 39.37 if cash is not None else None),
            price_kind=kind, is_canonical=canonical,
            composite_key=f"{source_name}|{location}|{delivery}|{uuid.uuid4()}",
        ))

    # Kokomo: 3 towns, one basis-only — all must be findable.
    price("Kokomo Grain", "Frankfort", company_id=kokomo.id, cash=4.71, basis=0.21)
    price("Kokomo Grain", "Kokomo", company_id=kokomo.id, cash=4.65, basis=0.15)
    price("Kokomo Grain", "Greentown", company_id=kokomo.id, cash=None, basis=0.10)
    # FMN board: town row, no company; average + FOB labels excluded.
    price("fmn", "Alliston", cash=5.90, basis=1.40)
    price("fmn", "Ontario Average", cash=5.80, basis=1.30)
    price("fmn", "Kent FOB", cash=5.70, basis=1.20)
    price("fmn", "Alliston", cash=5.85, basis=None, kind="regional_average",
          delivery="February 2027")
    # LAC: stored under full company name, source slug "lac".
    price("lac", "Alliston", company_id=lac.id, cash=5.95, basis=1.45)
    db.commit()


def _search(db: Session, q: str) -> dict:
    np_route._fresh_snapshot_cache.clear()
    return np_route._load_text_search_payload(
        context=SimpleNamespace(org_id=ORG_ID), db=db, q=q, limit=200
    )


def test_company_search_returns_all_bids_including_basis_only() -> None:
    db = _session()
    _seed(db)
    payload = _search(db, "Kokomo")
    labels = {row["display_label"] for row in payload["rows"]}
    assert payload["total_count"] == 3
    assert "Kokomo Grain – Frankfort" in labels
    basis_only = [r for r in payload["rows"] if r["basis_only"]]
    assert len(basis_only) == 1
    assert basis_only[0]["cash_price_bu"] is None
    assert basis_only[0]["basis"] == 0.10


def test_fmn_town_row_labelled_farm_market_news_no_invented_company() -> None:
    db = _session()
    _seed(db)
    payload = _search(db, "Alliston")
    assert payload["total_count"] == 2
    row = next(r for r in payload["rows"] if r["company_name"] is None)
    assert row["display_label"] == "Alliston · Farm Market News"
    assert row["source_label"] == "Farm Market News"


def test_lac_compact_label_full_name_kept_and_alias_search() -> None:
    # Adam 2026-12-28: LAC in tight rows, full name where spacious;
    # search matches LAC, London, and the full name.
    db = _session()
    _seed(db)
    for q in ("LAC", "London", "London Agricultural Commodities", "lac alliston"):
        payload = _search(db, q)
        lac_rows = [r for r in payload["rows"]
                    if r["company_name"] == "London Agricultural Commodities"]
        assert len(lac_rows) == 1, q
        row = lac_rows[0]
        assert row["display_label"] == "LAC – Alliston"
        assert row["company_name_compact"] == "LAC"
        assert row["company_name_full"] == "London Agricultural Commodities"


def test_averages_and_fob_labels_excluded() -> None:
    db = _session()
    _seed(db)
    assert _search(db, "Ontario")["total_count"] == 0
    assert _search(db, "Kent")["total_count"] == 0


def test_multi_token_search_narrows_by_company_and_town() -> None:
    db = _session()
    _seed(db)
    payload = _search(db, "kokomo frankfort")
    assert payload["total_count"] == 1
    assert payload["rows"][0]["display_label"] == "Kokomo Grain – Frankfort"
