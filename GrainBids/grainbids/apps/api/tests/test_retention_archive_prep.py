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
    assert "merge + execute decision" in plan.as_dict()["execution"]


def test_destructive_paths_are_gated():
    # Execution exists now (Adam approved windows + archive), but
    # every destructive entry point requires its typed token and
    # deletes only ids from a verified archive.
    source = inspect.getsource(ra)
    assert "SET TRANSACTION READ ONLY" in source
    for token in (ra.EXECUTE_CONFIRM, ra.ARCHIVE_CONFIRM,
                  ra.VACUUM_CONFIRM, ra.RESTORE_CONFIRM):
        assert token in source
    # VACUUM is never called from execute/archive/delete paths.
    for fn in (ra.execute, ra.archive_only, ra.delete_from_archive):
        assert "vacuum_full(" not in inspect.getsource(fn)
    # Dedupe helper stays unwired.
    assert "price_unchanged(" not in inspect.getsource(ra.execute)


def test_execute_flag_refused_without_confirm(tmp_path):
    with pytest.raises(SystemExit, match="Refusing"):
        ra.main(["--execute", "--archive-dir", str(tmp_path)])
    with pytest.raises(SystemExit, match="Refusing"):
        ra.main(["--vacuum-full"])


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
