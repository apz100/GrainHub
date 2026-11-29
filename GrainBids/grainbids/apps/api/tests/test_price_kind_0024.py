"""Tests for migration 0024 (normalized_prices.price_kind) and the
relaxed ingestion gate for non-bid price kinds.

The Quebec + Prairies batch (2026-11-29) adds the first sources
that are NOT per-elevator cash-bid boards: PDQ regional averages
and the GrainWiz Quebec average (``regional_average``), and
Johnston's Grain brokered trade prints (``trade``). None of those
carries a basis or a futures month, and the old completeness gate
rejected every such row. The honest fix (migration 0024) is to
record what a row IS and relax the gate for non-bid kinds, rather
than invent a basis or a futures month for a price that has
neither.

Covered here:
- migration 0024 upgrade/downgrade on a real SQLite DB (same
  pattern as the 0022/0023 migration tests): the column appears,
  existing rows read back as ``cash_bid`` via the server default,
  the downgrade drops it and keeps the rows.
- ``_normalize_price_kind``: known kinds pass through, anything
  else falls back to the strict ``cash_bid`` gate.
- ``_infer_cash_price_bu`` (new, mirror of ``_infer_cash_price_mt``)
  and the corrected bushel-per-tonne factors: $/t-native sources
  (PDQ, GrainWiz) publish only a $/t price; the $/bu figure is
  this documented conversion. Peas/barley/oats previously fell
  back to the corn factor (39.368) — now they use their own
  standard bushel weights.
- ``_check_completeness``: the cash-bid gate is unchanged; a
  regional-average or trade row needs only a place, a commodity
  and at least one cash price.
- ``persist_normalized_rows`` end to end (SQLite, same harness as
  test_currency_0022): a PDQ-shaped average row and a Johnston's
  trade row insert with the kind stored and the missing $/bu
  inferred; a cash-bid row missing its basis is still rejected.
- ``source_scope``: GrainWiz -> region Quebec, PDQ -> region
  Prairies, Johnston's Grain -> company (it IS a broker company).
"""

from __future__ import annotations

import importlib.util
import sys
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import JSON, create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.base import Base  # noqa: E402
from app.models.commodity import Commodity  # noqa: E402
from app.models.normalized_price import PRICE_KINDS, NormalizedPrice  # noqa: E402
from app.models.organization import Organization  # noqa: E402
from app.models.source import Source  # noqa: E402
from app.services.market_canonicalization import source_scope  # noqa: E402
from app.services.upload_csv import (  # noqa: E402
    _bushels_per_tonne,
    _check_completeness,
    _infer_cash_price_bu,
    _infer_cash_price_mt,
    _normalize_price_kind,
    persist_normalized_rows,
)

API_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = API_ROOT / "alembic" / "versions" / "0024_add_normalized_price_price_kind.py"


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_0024", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _run_migration(module, engine, direction: str) -> None:
    with engine.begin() as conn:
        context = MigrationContext.configure(conn)
        with Operations.context(context):
            getattr(module, direction)()


def _pre_0024_schema():
    """normalized_prices in its pre-0024 shape (no price_kind)."""
    engine = create_engine("sqlite://")
    meta = sa.MetaData()
    prices = sa.Table(
        "normalized_prices",
        meta,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("snapshot_id", sa.String(36), nullable=False),
        sa.Column("location", sa.String(200), nullable=False),
        sa.Column("commodity_name", sa.String(120), nullable=False),
        sa.Column("composite_key", sa.String(400), nullable=False),
    )
    meta.create_all(engine)
    return engine, prices


def test_migration_upgrade_adds_price_kind_with_cash_bid_default() -> None:
    module = _load_migration()
    assert module.revision == "0024"
    assert module.down_revision == "0023"
    engine, prices = _pre_0024_schema()
    row_id = str(uuid.uuid4())
    with engine.begin() as conn:
        conn.execute(
            prices.insert().values(
                id=row_id,
                snapshot_id=str(uuid.uuid4()),
                location="Regina, SK",
                commodity_name="Yellow Peas",
                composite_key="regina, sk|yellow peas|||",
            )
        )
    _run_migration(module, engine, "upgrade")
    columns = {col["name"] for col in sa.inspect(engine).get_columns("normalized_prices")}
    assert "price_kind" in columns
    reflected = sa.Table("normalized_prices", sa.MetaData(), autoload_with=engine)
    with engine.connect() as conn:
        stored = conn.execute(
            sa.select(reflected.c.price_kind).where(reflected.c.id == row_id)
        ).scalar_one()
    # No backfill needed: every pre-0024 row is a cash bid, and the
    # server default says so.
    assert stored == "cash_bid"


def test_migration_downgrade_drops_price_kind_and_keeps_rows() -> None:
    module = _load_migration()
    engine, prices = _pre_0024_schema()
    with engine.begin() as conn:
        conn.execute(
            prices.insert().values(
                id=str(uuid.uuid4()),
                snapshot_id=str(uuid.uuid4()),
                location="Quebec (province average)",
                commodity_name="Corn",
                composite_key="quebec (province average)|corn|||",
            )
        )
    _run_migration(module, engine, "upgrade")
    _run_migration(module, engine, "downgrade")
    columns = {col["name"] for col in sa.inspect(engine).get_columns("normalized_prices")}
    assert "price_kind" not in columns
    with engine.connect() as conn:
        assert conn.execute(sa.select(sa.func.count()).select_from(prices)).scalar() == 1


def test_price_kinds_are_exactly_the_three_documented() -> None:
    assert PRICE_KINDS == ("cash_bid", "regional_average", "trade")
    column = NormalizedPrice.__table__.c.price_kind
    assert column.default is not None and column.default.arg == "cash_bid"
    assert column.server_default is not None
    assert "cash_bid" in str(column.server_default.arg)


def test_normalize_price_kind_falls_back_to_cash_bid() -> None:
    assert _normalize_price_kind("regional_average") == "regional_average"
    assert _normalize_price_kind("trade") == "trade"
    assert _normalize_price_kind("cash_bid") == "cash_bid"
    assert _normalize_price_kind("Regional_Average") == "regional_average"
    assert _normalize_price_kind("") == "cash_bid"
    assert _normalize_price_kind(None) == "cash_bid"
    # A misspelled kind must never smuggle a row past the strict gate.
    assert _normalize_price_kind("bid") == "cash_bid"
    assert _normalize_price_kind("average") == "cash_bid"


def test_infer_cash_price_bu_uses_the_same_factors_as_mt() -> None:
    # PDQ Nov 25, 2026, S Alberta: CWRS $325.09/t, canola $730.89/t.
    assert _infer_cash_price_bu(commodity_name="Wheat — CWRS", cash_price_mt=Decimal("325.09")) == Decimal("8.85")
    assert _infer_cash_price_bu(commodity_name="Canola", cash_price_mt=Decimal("730.89")) == Decimal("16.58")
    # Peas: 36.744 bu/t, not the old corn fallback (39.368).
    assert _infer_cash_price_bu(commodity_name="Yellow Peas", cash_price_mt=Decimal("371.46")) == Decimal("10.11")
    assert _infer_cash_price_bu(commodity_name="Corn", cash_price_mt=None) is None


def test_bushel_factors_corrected_for_peas_barley_oats() -> None:
    # Before 0024 these all fell back to the corn factor (39.368).
    assert _bushels_per_tonne("Yellow Peas") == Decimal("36.744")
    assert _bushels_per_tonne("Barley") == Decimal("45.930")
    assert _bushels_per_tonne("Feed Barley") == Decimal("45.930")
    assert _bushels_per_tonne("Oats") == Decimal("68.894")
    assert _bushels_per_tonne("Wheat — CWRS") == Decimal("36.744")
    assert _bushels_per_tonne("Wheat — HRW") == Decimal("36.744")
    assert _bushels_per_tonne("Canary Seed") == Decimal("44.092")
    assert _bushels_per_tonne("Something Entirely New") == Decimal("39.368")


def test_infer_cash_price_mt_now_uses_correct_peas_factor() -> None:
    # 10.00 $/bu yellow peas: 367.44 $/t with the pea factor;
    # the old corn fallback gave 393.68.
    assert _infer_cash_price_mt(commodity_name="Yellow Peas", cash_price_bu=Decimal("10.00")) == Decimal("367.44")
    # Wheat display names likewise no longer take the corn factor.
    assert _infer_cash_price_mt(commodity_name="Wheat — HRW", cash_price_bu=Decimal("5.68")) == Decimal("208.71")


def _base_kwargs(**overrides):
    kwargs = {
        "source_name": "PDQ",
        "delivery_end": "",
        "delivery_label": "Spot",
        "futures_month": "",
        "futures_month_raw": "",
        "futures_change": None,
        "basis": None,
        "cash_price_bu": None,
        "cash_price_mt": Decimal("325.09"),
    }
    kwargs.update(overrides)
    return kwargs


def test_completeness_cash_bid_gate_unchanged() -> None:
    # A cash bid missing its basis is still rejected, as before.
    reasons = _check_completeness(**_base_kwargs(price_kind="cash_bid"))
    assert "missing_basis" in reasons
    assert "missing_futures_month" in reasons
    assert "missing_cash_price_bu" in reasons
    # ... and a complete cash bid still passes.
    reasons = _check_completeness(
        **_base_kwargs(
            price_kind="cash_bid",
            delivery_end="December 2026",
            futures_month="December 2026",
            basis=Decimal("-0.15"),
            cash_price_bu=Decimal("8.85"),
        )
    )
    assert reasons == []


def test_completeness_regional_average_needs_only_a_cash_price() -> None:
    assert _check_completeness(**_base_kwargs(price_kind="regional_average")) == []
    # No cash price at all is still a reject.
    reasons = _check_completeness(
        **_base_kwargs(price_kind="regional_average", cash_price_mt=None)
    )
    assert reasons == ["missing_cash_price"]


def test_completeness_trade_row_passes_without_basis_or_futures() -> None:
    reasons = _check_completeness(
        **_base_kwargs(
            price_kind="trade",
            source_name="Johnston's Grain",
            delivery_end="2027-03-31",
            delivery_label="Jan 4, 2027 – Mar 31, 2027",
            cash_price_bu=Decimal("10.00"),
            cash_price_mt=Decimal("367.44"),
        )
    )
    assert reasons == []


def test_completeness_unknown_kind_falls_back_to_strict_gate() -> None:
    reasons = _check_completeness(**_base_kwargs(price_kind="listing"))
    assert "missing_basis" in reasons


# ---------------------------------------------------------------------------
# persist_normalized_rows end to end (SQLite, harness as test_currency_0022)
# ---------------------------------------------------------------------------

_ORG_ID = uuid.uuid4()
_TABLES = (
    "organizations",
    "sources",
    "commodities",
    "companies",
    "locations",
    "price_snapshots",
    "normalized_prices",
    "raw_uploads",
)


def _make_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    for table_name in _TABLES:
        table = Base.metadata.tables[table_name]
        for column in table.columns:
            if isinstance(column.type, JSONB):
                column.type = JSON()
        table.create(bind=engine)
    session = Session(bind=engine)
    session.add(Organization(id=_ORG_ID, name="Price Kind Test Org"))
    session.flush()
    return session


def _seed_source(session: Session, *, name: str, adapter_key: str) -> tuple[Source, Commodity]:
    source = Source(
        id=uuid.uuid4(),
        org_id=_ORG_ID,
        name=name,
        adapter_key=adapter_key,
        source_type="automated",
    )
    commodity = Commodity(id=uuid.uuid4(), name="Corn")
    session.add_all([source, commodity])
    session.flush()
    return source, commodity


def _stub_historical_changes(monkeypatch) -> None:
    # apply_historical_changes uses Postgres-only extract('isodow')
    # (see test_currency_0022); the kind + inference under test
    # happen in the persist row loop, before that step.
    monkeypatch.setattr(
        "app.services.upload_csv.apply_historical_changes",
        lambda *args, **kwargs: None,
    )


def _pdq_row(**overrides) -> dict[str, object]:
    row: dict[str, object] = {
        "location": "Southern Alberta (PDQ region)",
        "commodity": "Wheat — CWRS",
        "source_name": "PDQ",
        "delivery_label": "Spot",
        "delivery_end": "",
        "delivery_start": "",
        "futures_month": "",
        "futures_price": "",
        "basis": "",
        "cash_price_bu": "",
        "cash_price_mt": "325.09",
        "currency": "CAD",
        "price_kind": "regional_average",
    }
    row.update(overrides)
    return row


def test_persist_regional_average_row_inserts_with_inferred_bu(monkeypatch) -> None:
    _stub_historical_changes(monkeypatch)
    session = _make_session()
    source, commodity = _seed_source(session, name="pdq", adapter_key="pdq")
    result = persist_normalized_rows(
        session,
        source=source,
        commodity=commodity,
        rows=[_pdq_row()],
        headers=list(_pdq_row().keys()),
    )
    assert result.inserted_rows == 1
    assert result.rejected_row_count == 0
    stored = session.execute(select(NormalizedPrice)).scalars().one()
    assert stored.price_kind == "regional_average"
    assert stored.location == "Southern Alberta (PDQ region)"
    assert stored.commodity_name == "Wheat — CWRS"
    assert stored.currency == "CAD"
    # Published $/t verbatim; $/bu is the documented conversion.
    assert stored.cash_price_mt == Decimal("325.09")
    assert stored.cash_price_bu == Decimal("8.85")
    assert stored.basis is None
    assert stored.futures_month is None


def test_persist_trade_row_inserts_without_basis_or_futures(monkeypatch) -> None:
    _stub_historical_changes(monkeypatch)
    session = _make_session()
    source, commodity = _seed_source(session, name="johnstons", adapter_key="johnstons")
    row = {
        "location": "Regina, SK",
        "commodity": "Yellow Peas",
        "source_name": "Johnston's Grain",
        "delivery_label": "Jan 4, 2027 – Mar 31, 2027",
        "delivery_end": "2027-03-31",
        "delivery_start": "2027-01-04",
        "futures_month": "",
        "futures_price": "",
        "basis": "",
        "cash_price_bu": "10.00",
        "cash_price_mt": "",
        "currency": "CAD",
        "price_kind": "trade",
    }
    result = persist_normalized_rows(
        session,
        source=source,
        commodity=commodity,
        rows=[row],
        headers=list(row.keys()),
    )
    assert result.inserted_rows == 1
    stored = session.execute(select(NormalizedPrice)).scalars().one()
    assert stored.price_kind == "trade"
    assert stored.cash_price_bu == Decimal("10.00")
    assert stored.cash_price_mt == Decimal("367.44")
    assert stored.basis is None
    assert stored.delivery_start == "2027-01-04"
    assert stored.delivery_end == "2027-03-31"


def test_persist_cash_bid_row_missing_basis_still_rejected(monkeypatch) -> None:
    _stub_historical_changes(monkeypatch)
    session = _make_session()
    source, commodity = _seed_source(session, name="pdq", adapter_key="pdq")
    row = _pdq_row(price_kind="cash_bid")
    result = persist_normalized_rows(
        session,
        source=source,
        commodity=commodity,
        rows=[row],
        headers=list(row.keys()),
        fail_on_empty=False,
    )
    assert result.inserted_rows == 0
    assert result.rejected_row_count == 1
    assert "missing_basis" in result.row_reject_reasons


def test_source_scope_regions_and_company() -> None:
    assert source_scope("GrainWiz") == ("region", "Quebec")
    assert source_scope("grainwiz") == ("region", "Quebec")
    assert source_scope("PDQ") == ("region", "Prairies")
    assert source_scope("pdq") == ("region", "Prairies")
    # Johnston's Grain IS a broker company — its trades carry a
    # company identity, unlike the two average publishers.
    assert source_scope("Johnston's Grain") == ("company", "Johnston's Grain")
    assert source_scope("Eastern Ontario Cash Bids") == ("region", "Eastern Ontario")
