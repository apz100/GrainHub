"""Tests for migration 0023 (alert_rules.notification_channels_json).

The pre-Cycle-7 model carried this column; the current model dropped
it, but an old ingestion process still running against production
selects it on every run and fails with
``column alert_rules.notification_channels_json does not exist``
(Hensall 309 / Andersons 310 consecutive failures, 0% parse, as of
2026-11-28 morning). Prices still land — they commit before the
alert check — but the runs are marked failed and the sources show
broken forever. Adam decided 2026-11-28 to add the column back
rather than cut the old process off or leave the noise.

The column is nullable JSONB: NULL means "no channels configured",
the same convention as the sibling ``delivery_months_json``. No
backfill — old rows keep NULL, and the current alert evaluator does
not read this column.
"""

from __future__ import annotations

import importlib.util
import sys
import uuid
from decimal import Decimal
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import JSON, create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.base import Base  # noqa: E402
from app.models.alert_rule import AlertRule  # noqa: E402
from app.models.organization import Organization  # noqa: E402

API_ROOT = Path(__file__).resolve().parents[1]
MIGRATION_PATH = (
    API_ROOT / "alembic" / "versions" / "0023_add_alert_rule_notification_channels.py"
)


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_0023", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _run_migration(module, engine, direction: str) -> None:
    with engine.begin() as conn:
        context = MigrationContext.configure(conn)
        with Operations.context(context):
            getattr(module, direction)()


def _pre_0023_schema():
    """alert_rules in its pre-0023 shape (no notification column)."""
    engine = create_engine("sqlite://")
    meta = sa.MetaData()
    rules = sa.Table(
        "alert_rules",
        meta,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("org_id", sa.String(36), nullable=False),
        sa.Column("rule_type", sa.String(50), nullable=False),
        sa.Column("threshold_value", sa.Numeric(18, 6), nullable=False),
        sa.Column("comparison_operator", sa.String(10), nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False),
    )
    meta.create_all(engine)
    return engine, rules


def test_migration_0023_chain() -> None:
    module = _load_migration()
    assert module.revision == "0023"
    assert module.down_revision == "0022"


def test_migration_upgrade_adds_column_and_downgrade_drops_it() -> None:
    module = _load_migration()
    engine, rules = _pre_0023_schema()
    rule_id = str(uuid.uuid4())
    with engine.begin() as conn:
        conn.execute(
            rules.insert().values(
                id=rule_id,
                org_id=str(uuid.uuid4()),
                rule_type="basis",
                threshold_value=Decimal("0.50"),
                comparison_operator=">",
                is_active=True,
            )
        )

    _run_migration(module, engine, "upgrade")
    columns = {col["name"] for col in sa.inspect(engine).get_columns("alert_rules")}
    assert "notification_channels_json" in columns

    # The pre-existing row survives the upgrade with NULL channels.
    reflected = sa.Table("alert_rules", sa.MetaData(), autoload_with=engine)
    with engine.connect() as conn:
        row = conn.execute(
            sa.select(reflected.c.notification_channels_json).where(
                reflected.c.id == rule_id
            )
        ).scalar_one()
    assert row is None

    _run_migration(module, engine, "downgrade")
    columns = {col["name"] for col in sa.inspect(engine).get_columns("alert_rules")}
    assert "notification_channels_json" not in columns
    with engine.connect() as conn:
        assert conn.execute(sa.select(sa.func.count()).select_from(rules)).scalar() == 1


def _make_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    # SQLite's compiler has no visit_JSONB, so the JSONB columns are
    # created as plain JSON here — exactly the swap the currency tests
    # use. The swap mutates the shared model metadata in place, so
    # the original types are restored afterwards: other tests (and
    # the column-type assertion below) must see JSONB.
    swapped: list[tuple[sa.Column, object]] = []
    for table_name in ("organizations", "alert_rules"):
        table = Base.metadata.tables[table_name]
        for column in table.columns:
            if isinstance(column.type, JSONB):
                swapped.append((column, column.type))
                column.type = JSON()
        table.create(bind=engine)
    for column, original_type in swapped:
        column.type = original_type
    return Session(bind=engine)


def test_model_round_trips_notification_channels() -> None:
    session = _make_session()
    org_id = uuid.uuid4()
    session.add(Organization(id=org_id, name="Channels Test Org"))
    session.flush()
    rule = AlertRule(
        org_id=org_id,
        rule_type="basis",
        threshold_value=Decimal("0.50"),
        comparison_operator=">",
        notification_channels_json=["email", "sms"],
    )
    unset = AlertRule(
        org_id=org_id,
        rule_type="basis",
        threshold_value=Decimal("0.25"),
        comparison_operator=">",
    )
    session.add_all([rule, unset])
    session.flush()

    stored = {
        r.threshold_value: r.notification_channels_json
        for r in session.query(AlertRule).all()
    }
    assert stored[Decimal("0.500000")] == ["email", "sms"]
    assert stored[Decimal("0.250000")] is None


def test_model_column_is_nullable_jsonb() -> None:
    column = AlertRule.__table__.c.notification_channels_json
    assert isinstance(column.type, JSONB)
    assert column.nullable is True
