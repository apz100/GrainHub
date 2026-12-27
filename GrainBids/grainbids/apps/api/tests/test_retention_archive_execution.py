"""Retention execution: fail-closed phases on a local DB.

Proves tier selection (14d full / daily 15-90d / weekly >90d),
refusal without typed confirmation, archive-before-delete with
sha256/count/id-set verification, resume after interruption,
idempotent re-runs, restore rollback, and that VACUUM FULL is a
separate step execute never calls.
"""

import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.jobs import retention_archive as ra

AS_OF = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)


def _session() -> Session:
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE normalized_prices (
                id TEXT PRIMARY KEY, company_id TEXT, location_id TEXT,
                location TEXT, commodity_name TEXT, source_name TEXT,
                delivery_end TEXT, futures_month TEXT, currency TEXT,
                price_kind TEXT, cash_price_bu REAL, created_at TEXT)
        """))
        conn.execute(text("""
            CREATE TABLE alerts (
                id TEXT PRIMARY KEY, alert_rule_id TEXT,
                triggered_at TEXT, message TEXT, status TEXT)
        """))
    return Session(engine)


def _price(db, row_id, days_ago, hour=8):
    ts = (AS_OF - timedelta(days=days_ago)).replace(hour=hour)
    db.execute(text("""
        INSERT INTO normalized_prices VALUES
        (:id, 'c1', 'l1', 'Windsor', 'Corn', 'adm', '2027-01-31',
         'Mar 2027', 'CAD', 'cash_bid', 6.84, :ts)
    """), {"id": row_id, "ts": ts.isoformat()})
    db.commit()


def _seed_tiers(db):
    _price(db, "full-1d", 1)
    _price(db, "full-13d-a", 13, hour=8)
    _price(db, "full-13d-b", 13, hour=15)      # same day, both kept
    _price(db, "daily-30d-early", 30, hour=8)   # archived (not last)
    _price(db, "daily-30d-last", 30, hour=15)   # kept daily rep
    _price(db, "daily-89d", 89)
    _price(db, "weekly-120d-early", 120, hour=8)
    _price(db, "weekly-120d-last", 120, hour=15)
    _price(db, "weekly-200d", 200)


def _ids(db, table="normalized_prices"):
    return {r[0] for r in db.execute(text(f"SELECT id FROM {table}"))}


def test_tier_selection_and_plan_counts():
    db = _session()
    _seed_tiers(db)
    plan = ra.plan(db, AS_OF)
    assert plan.total_rows == 9
    assert plan.keep_full_14d == 3
    assert plan.keep_daily_15_90d == 2
    assert plan.keep_weekly_over_90d == 2
    assert plan.archive_rows == 2
    ids = ra.select_archive_ids(db, "normalized_prices", AS_OF, 100)
    assert set(ids) == {"daily-30d-early", "weekly-120d-early"}


def test_refusal_without_confirmation(tmp_path):
    db = _session()
    _seed_tiers(db)
    with pytest.raises(SystemExit, match="Refusing"):
        ra.execute(db, tmp_path, confirm=None, as_of=AS_OF)
    with pytest.raises(SystemExit, match="Refusing"):
        ra.execute(db, tmp_path, confirm="yes", as_of=AS_OF)
    with pytest.raises(SystemExit, match="Refusing"):
        ra.archive_only(db, tmp_path, confirm=None, as_of=AS_OF)
    with pytest.raises(SystemExit, match="Refusing"):
        ra.delete_from_archive(db, tmp_path, confirm=None)
    with pytest.raises(SystemExit, match="Refusing"):
        ra.vacuum_full(db, confirm=None)
    assert len(_ids(db)) == 9  # nothing touched
    assert list(tmp_path.iterdir()) == []


def test_vacuum_uses_fresh_autocommit_engine_connection():
    # Regression (live run 52051742446): db.connection() autobegins a
    # session transaction and SQLAlchemy refuses to change its
    # isolation level, so VACUUM FULL must open a fresh engine
    # connection with AUTOCOMMIT instead.
    executed = []

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execution_options(self, **kwargs):
            assert kwargs == {"isolation_level": "AUTOCOMMIT"}
            return self

        def execute(self, stmt):
            executed.append(str(stmt))

    class FakeEngine:
        dialect = type("D", (), {"name": "postgresql"})()

        def connect(self):
            return FakeConnection()

    class FakeDb:
        bind = FakeEngine()

        def get_bind(self):
            return self.bind

        def connection(self):  # must not be used
            raise AssertionError("session connection used for VACUUM")

    result = ra.vacuum_full(FakeDb(), ra.VACUUM_CONFIRM)
    assert result == {"phase": "vacuum-full",
                      "tables": ["normalized_prices", "alerts"]}
    assert executed == ["VACUUM FULL normalized_prices",
                        "VACUUM FULL alerts"]


def test_archive_only_deletes_nothing_then_delete_phase(tmp_path):
    db = _session()
    _seed_tiers(db)
    result = ra.archive_only(db, tmp_path, ra.ARCHIVE_CONFIRM,
                             as_of=AS_OF, batch_size=1,
                             tables=("normalized_prices",))
    assert result["total_archived_rows"] == 2
    assert result["deleted_rows"] == 0
    assert len(_ids(db)) == 9
    assert len(ra.pending_archives(tmp_path)) == 2

    result = ra.delete_from_archive(db, tmp_path, ra.EXECUTE_CONFIRM)
    assert result["total_deleted_rows"] == 2
    assert _ids(db) == {
        "full-1d", "full-13d-a", "full-13d-b", "daily-30d-last",
        "daily-89d", "weekly-120d-last", "weekly-200d"}
    # Idempotent: second delete phase is a no-op.
    assert ra.delete_from_archive(
        db, tmp_path, ra.EXECUTE_CONFIRM)["total_deleted_rows"] == 0


def test_tampered_archive_blocks_delete(tmp_path):
    db = _session()
    _seed_tiers(db)
    ra.archive_only(db, tmp_path, ra.ARCHIVE_CONFIRM, as_of=AS_OF,
                    tables=("normalized_prices",))
    archive_path, _ = ra.pending_archives(tmp_path)[0]
    archive_path.write_bytes(archive_path.read_bytes() + b"tamper")
    with pytest.raises(RuntimeError, match="sha256 mismatch"):
        ra.delete_from_archive(db, tmp_path, ra.EXECUTE_CONFIRM)
    assert len(_ids(db)) == 9


def test_execute_resumes_interrupted_archive(tmp_path):
    db = _session()
    _seed_tiers(db)
    # Simulate interruption: archive exported, delete never ran.
    ra.archive_only(db, tmp_path, ra.ARCHIVE_CONFIRM, as_of=AS_OF,
                    tables=("normalized_prices",))
    result = ra.execute(db, tmp_path, ra.EXECUTE_CONFIRM, as_of=AS_OF,
                        tables=("normalized_prices",))
    assert result["resumed_deleted_rows"] == 2
    assert result["total_deleted_rows"] == 0  # nothing left to tier
    assert len(_ids(db)) == 7
    assert result["vacuum"].startswith("not run")


def test_execute_batches_and_max_rows(tmp_path):
    db = _session()
    for i in range(10):
        _price(db, f"old-{i}", 30 + i, hour=8)
        _price(db, f"old-{i}-last", 30 + i, hour=15)
    result = ra.execute(db, tmp_path, ra.EXECUTE_CONFIRM, as_of=AS_OF,
                        batch_size=3, max_rows=4,
                        tables=("normalized_prices",))
    assert result["total_archived_rows"] == 4
    assert result["total_deleted_rows"] == 4
    assert len(_ids(db)) == 16
    # Resume without cap finishes the rest.
    result = ra.execute(db, tmp_path, ra.EXECUTE_CONFIRM, as_of=AS_OF,
                        batch_size=3, tables=("normalized_prices",))
    assert result["total_deleted_rows"] == 6
    assert len(_ids(db)) == 10


def test_alerts_keep_new_regardless_of_age(tmp_path):
    db = _session()
    old = (AS_OF - timedelta(days=60)).isoformat()
    recent = (AS_OF - timedelta(days=1)).isoformat()
    for row_id, ts, status in [("a-old-seen", old, "seen"),
                               ("a-old-new", old, "new"),
                               ("a-recent", recent, "seen")]:
        db.execute(text("INSERT INTO alerts VALUES "
                        "(:id, 'r1', :ts, 'msg', :status)"),
                   {"id": row_id, "ts": ts, "status": status})
    db.commit()
    result = ra.execute(db, tmp_path, ra.EXECUTE_CONFIRM, as_of=AS_OF,
                        tables=("alerts",))
    assert result["total_deleted_rows"] == 1
    assert _ids(db, "alerts") == {"a-old-new", "a-recent"}


def test_restore_rollback_roundtrip(tmp_path):
    db = _session()
    _seed_tiers(db)
    ra.execute(db, tmp_path, ra.EXECUTE_CONFIRM, as_of=AS_OF,
               tables=("normalized_prices",))
    assert len(_ids(db)) == 7
    archive_path = next(tmp_path.glob("*.csv.gz"))
    manifest_path = tmp_path / (archive_path.name + ".manifest.json")
    with pytest.raises(SystemExit, match="Refusing"):
        ra.restore_archive(db, archive_path, manifest_path, confirm=None)
    result = ra.restore_archive(db, archive_path, manifest_path,
                                ra.RESTORE_CONFIRM)
    assert result["restored_rows"] == 2
    assert len(_ids(db)) == 9
    # Idempotent restore.
    result = ra.restore_archive(db, archive_path, manifest_path,
                                ra.RESTORE_CONFIRM)
    assert result["restored_rows"] == 0


def test_manifest_contents(tmp_path):
    db = _session()
    _seed_tiers(db)
    ra.archive_only(db, tmp_path, ra.ARCHIVE_CONFIRM, as_of=AS_OF,
                    tables=("normalized_prices",))
    archive_path, manifest_path = ra.pending_archives(tmp_path)[0]
    manifest = json.loads(manifest_path.read_text())
    assert manifest["table"] == "normalized_prices"
    assert manifest["row_count"] == 2
    assert manifest["oldest"] < manifest["newest"]
    assert ra.verify_archive(archive_path, manifest_path)
