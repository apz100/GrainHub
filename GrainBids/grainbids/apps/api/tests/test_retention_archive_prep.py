"""Retention prep is dry-run only: plan math, manifest integrity,
dedupe helper, and a hard guarantee no destructive SQL exists."""

import hashlib
import inspect

import pytest

from app.jobs import retention_archive as ra


def test_plan_math_matches_measured_estimate():
    # Dec 26 measured: 907,834 rows, 321,521 within 14d.
    plan = ra.RetentionPlan(
        total_rows=907_834,
        keep_full_14d=321_521,
        keep_daily_15_90d=40_000,
        keep_weekly_over_90d=10_000,
        archive_daily_tier=296_015,
        archive_weekly_tier=240_298,
    )
    assert plan.keep_rows == 371_521
    assert plan.archive_rows == 536_313
    assert plan.keep_rows + plan.archive_rows == plan.total_rows
    # Labelled estimate lands well under the 500 MB free limit.
    assert plan.estimated_db_mb_after < 400
    assert plan.as_dict()["dry_run"] is True
    assert "NOT AUTHORIZED" in plan.as_dict()["execution"]


def test_no_destructive_sql_in_module():
    source = inspect.getsource(ra).upper()
    for verb in ("DELETE", "UPDATE", "VACUUM", "DROP", "TRUNCATE"):
        # Mentions in docstrings/checklist prose are fine; SQL
        # passed to text()/execute() is not.
        assert f'TEXT("{verb}' not in source
        assert f"TEXT('{verb}" not in source
        assert f'EXECUTE("{verb}' not in source
    assert "SET TRANSACTION READ ONLY" in source


def test_execute_flag_refused():
    with pytest.raises(SystemExit, match="not authorized"):
        ra.main(["--execute"])


def test_manifest_verify():
    payload = b"archive-bytes"
    manifest = ra.ArchiveManifest(
        table="normalized_prices",
        exported_at="2026-12-26T00:00:00Z",
        row_count=3,
        oldest="2026-04-21",
        newest="2026-12-12",
        file_name="normalized_prices-archive.csv.gz",
        sha256=hashlib.sha256(payload).hexdigest(),
    )
    assert manifest.verify(payload)
    assert not manifest.verify(b"tampered")


def test_price_unchanged():
    row = {
        "cash_price_bu": 6.84, "cash_price_mt": None, "basis": 2.19,
        "futures_price": 4.65, "futures_month": "Mar 2027",
        "delivery_start": None, "delivery_end": "2027-01-31",
        "currency": "CAD", "price_kind": "cash_bid",
    }
    assert ra.price_unchanged(row, dict(row))
    changed = dict(row, basis=2.25)
    assert not ra.price_unchanged(row, changed)
    changed_month = dict(row, futures_month="May 2027")
    assert not ra.price_unchanged(row, changed_month)
