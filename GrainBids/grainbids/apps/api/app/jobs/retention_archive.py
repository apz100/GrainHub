"""14-day retention/archive execution -- fail-closed (2026-12-26).

Adam approved the windows + archive destination Dec 26 13:43 EST:
- normalized_prices: every capture 14 days; 15-90 days last
  capture per series per day; >90 days last per series per week.
- alerts: keep 30 days plus any status='new' regardless of age.
- diagnostics: raw_uploads 30d, ingestion_runs 90d,
  source_health_snapshots 30d, research_cache_entries 30d.
- archive-before-delete: CSV.gz + JSON manifest (row count,
  oldest/newest, sha256) per batch; DuckDB local + GitHub
  Release are the durable homes (see
  docs/decisions/retention-archive-dec26.md).

Maintenance window and dedupe wiring were NOT approved: nothing
here runs against production until Adam's separate merge +
execute decision, dedupe helper stays unwired, and VACUUM FULL
is a separate explicit step that execute never calls.

Fail-closed design:
- Default is dry-run plan (read-only counts + archive estimate).
- Archive and delete are separate phases. Deletes only ever
  remove ids that are present in a sha256/count-verified archive
  file on disk; there is no delete path that skips the archive.
- Execute/delete/vacuum/restore each require their own typed
  confirmation token; a missing/wrong token refuses before any
  write.
- Batched with --batch-size / --max-rows limits; idempotent and
  resumable: a verified archive batch without its .deleted
  sidecar is finished first on the next run, and re-deleting
  already-deleted ids is a no-op.
- Scheduled retention stays disabled: the workflow is manual
  dispatch only, dry-run by default.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import bindparam, inspect, text

logger = logging.getLogger(__name__)

FULL_DAYS = 14
DAILY_DAYS = 90
ALERTS_DAYS = 30
MEASURED_BYTES_PER_ROW = 752  # Dec 26, incl. indexes
MEASURED_HEAP_BYTES_PER_ROW = 352  # 319.3 MB heap / 907,834 rows
MEASURED_DB_MB = 754.4
ARCHIVE_GZ_RATIO = 0.15  # labelled estimate for CSV.gz size

EXECUTE_CONFIRM = "RETENTION-DELETE-APPROVED"
ARCHIVE_CONFIRM = "RETENTION-ARCHIVE-APPROVED"
VACUUM_CONFIRM = "VACUUM-FULL-APPROVED"
RESTORE_CONFIRM = "RETENTION-RESTORE-APPROVED"


@dataclass(frozen=True)
class AgeTable:
    name: str
    ts_column: str
    keep_days: int
    extra_keep_sql: str = ""  # rows kept regardless of age


# Simple age-based tables (normalized_prices is tiered, separate).
AGE_TABLES = (
    AgeTable("alerts", "triggered_at", ALERTS_DAYS, "status = 'new'"),
    AgeTable("raw_uploads", "uploaded_at", 30),
    AgeTable("ingestion_runs", "started_at", 90),
    AgeTable("source_health_snapshots", "captured_at", 30),
    AgeTable("research_cache_entries", "fetched_at", 30),
)
ALL_TABLES = ("normalized_prices",) + tuple(t.name for t in AGE_TABLES)
TS_COLUMNS = {"normalized_prices": "created_at",
              **{t.name: t.ts_column for t in AGE_TABLES}}


def _series_key(dialect: str) -> str:
    cast = (lambda c: f"{c}::text") if dialect == "postgresql" \
        else (lambda c: f"cast({c} as text)")
    return (
        f"coalesce({cast('company_id')},''), "
        f"coalesce({cast('location_id')},''), "
        "location, commodity_name, coalesce(source_name,''), "
        "coalesce(delivery_end,''), coalesce(futures_month,''), "
        "coalesce(currency,''), price_kind"
    )


def _id_text(dialect: str) -> str:
    return "id::text" if dialect == "postgresql" else "cast(id as text)"


def _ranked_sql(dialect: str) -> str:
    day = "date_trunc('day', created_at)" if dialect == "postgresql" \
        else "date(created_at)"
    week = "date_trunc('week', created_at)" if dialect == "postgresql" \
        else "strftime('%Y-%W', created_at)"
    return f"""
    WITH ranked AS (
        SELECT id, created_at,
            row_number() OVER (
                PARTITION BY {_series_key(dialect)}, {day}
                ORDER BY created_at DESC, id DESC) AS rn_day,
            row_number() OVER (
                PARTITION BY {_series_key(dialect)}, {week}
                ORDER BY created_at DESC, id DESC) AS rn_week
        FROM normalized_prices
    )
    """


# Archive condition for normalized_prices given cutoffs. A row is
# archived only if it is older than the full-retention window and
# is not the kept daily (15-90d) or weekly (>90d) representative.
ARCHIVE_CONDITION = """
    (created_at < :full_cutoff AND created_at >= :daily_cutoff
        AND rn_day > 1)
    OR (created_at < :daily_cutoff AND rn_week > 1)
"""


def _cutoffs(as_of: datetime) -> dict:
    return {
        "full_cutoff": as_of - timedelta(days=FULL_DAYS),
        "daily_cutoff": as_of - timedelta(days=DAILY_DAYS),
    }


def _bind_ts(dialect: str, value: datetime):
    """SQLite stores ISO strings in tests; Postgres takes datetime."""
    return value if dialect == "postgresql" else value.isoformat()


@dataclass
class RetentionPlan:
    total_rows: int
    keep_full_14d: int
    keep_daily_15_90d: int
    keep_weekly_over_90d: int
    archive_daily_tier: int
    archive_weekly_tier: int
    alerts_total: int = 0
    alerts_keep: int = 0
    alerts_archive: int = 0
    diagnostics_archive: dict = field(default_factory=dict)
    bytes_per_row: int = MEASURED_BYTES_PER_ROW

    @property
    def keep_rows(self) -> int:
        return self.keep_full_14d + self.keep_daily_15_90d \
            + self.keep_weekly_over_90d

    @property
    def archive_rows(self) -> int:
        return self.archive_daily_tier + self.archive_weekly_tier

    @property
    def estimated_db_mb_after(self) -> float:
        """Labelled estimate: measured DB minus archived rows x
        measured bytes/row. Real size only after VACUUM FULL."""
        saved_mb = self.archive_rows * self.bytes_per_row / 1_000_000
        return round(MEASURED_DB_MB - saved_mb, 1)

    @property
    def estimated_archive_gz_mb(self) -> float:
        """Labelled estimate: archived rows x measured heap
        bytes/row as CSV, gzipped at an assumed ratio."""
        raw_mb = self.archive_rows * MEASURED_HEAP_BYTES_PER_ROW / 1_000_000
        return round(raw_mb * ARCHIVE_GZ_RATIO, 1)

    def as_dict(self) -> dict:
        return {
            "dry_run": True,
            "policy": {
                "full_days": FULL_DAYS,
                "daily_until_days": DAILY_DAYS,
                "weekly_after_days": DAILY_DAYS,
                "alerts_days": ALERTS_DAYS,
                "diagnostics_days": {
                    t.name: t.keep_days for t in AGE_TABLES
                    if t.name != "alerts"
                },
            },
            "normalized_prices": {
                "total_rows": self.total_rows,
                "keep_full_14d": self.keep_full_14d,
                "keep_daily_15_90d": self.keep_daily_15_90d,
                "keep_weekly_over_90d": self.keep_weekly_over_90d,
                "archive_rows": self.archive_rows,
                "keep_rows": self.keep_rows,
            },
            "alerts": {
                "total_rows": self.alerts_total,
                "keep_rows": self.alerts_keep,
                "archive_rows": self.alerts_archive,
            },
            "diagnostics_archive_rows": self.diagnostics_archive,
            "estimated_archive_csv_gz_mb_labelled":
                self.estimated_archive_gz_mb,
            "estimated_db_mb_after_labelled": self.estimated_db_mb_after,
            "execution": "archive + delete need Adam's merge + "
            "execute decision and typed confirmation; VACUUM FULL "
            "is a separate explicit step",
        }


def _table_exists(db, name: str) -> bool:
    return inspect(db.bind).has_table(name)


def plan(db, as_of: datetime | None = None) -> RetentionPlan:
    """Read-only plan counts. Safe on production."""
    as_of = as_of or datetime.now(timezone.utc)
    dialect = db.bind.dialect.name
    cuts = {k: _bind_ts(dialect, v) for k, v in _cutoffs(as_of).items()}
    if dialect == "postgresql":
        db.execute(text("SET TRANSACTION READ ONLY"))
    row = db.execute(text(_ranked_sql(dialect) + f"""
        SELECT
            count(*) AS total_rows,
            count(*) FILTER (WHERE created_at >= :full_cutoff)
                AS keep_full_14d,
            count(*) FILTER (WHERE created_at < :full_cutoff
                AND created_at >= :daily_cutoff AND rn_day = 1)
                AS keep_daily_15_90d,
            count(*) FILTER (WHERE created_at < :daily_cutoff
                AND rn_week = 1) AS keep_weekly_over_90d,
            count(*) FILTER (WHERE created_at < :full_cutoff
                AND created_at >= :daily_cutoff AND rn_day > 1)
                AS archive_daily_tier,
            count(*) FILTER (WHERE created_at < :daily_cutoff
                AND rn_week > 1) AS archive_weekly_tier
        FROM ranked
    """), cuts).mappings().one()
    alerts = {"total_rows": 0, "keep_rows": 0, "archive_rows": 0}
    diagnostics: dict[str, int] = {}
    for table in AGE_TABLES:
        if not _table_exists(db, table.name):
            continue
        cutoff = _bind_ts(
            dialect, as_of - timedelta(days=table.keep_days))
        keep_extra = f" OR {table.extra_keep_sql}" \
            if table.extra_keep_sql else ""
        counts = db.execute(text(f"""
            SELECT count(*) AS total_rows,
                count(*) FILTER (WHERE {table.ts_column} >= :cutoff
                    {keep_extra}) AS keep_rows,
                count(*) FILTER (WHERE {table.ts_column} < :cutoff
                    AND NOT ({table.extra_keep_sql or 'false'}))
                    AS archive_rows
            FROM {table.name}
        """), {"cutoff": cutoff}).mappings().one()
        if table.name == "alerts":
            alerts = dict(counts)
        else:
            diagnostics[table.name] = counts["archive_rows"]
    db.rollback()
    return RetentionPlan(
        total_rows=row["total_rows"],
        keep_full_14d=row["keep_full_14d"],
        keep_daily_15_90d=row["keep_daily_15_90d"],
        keep_weekly_over_90d=row["keep_weekly_over_90d"],
        archive_daily_tier=row["archive_daily_tier"],
        archive_weekly_tier=row["archive_weekly_tier"],
        alerts_total=alerts["total_rows"],
        alerts_keep=alerts["keep_rows"],
        alerts_archive=alerts["archive_rows"],
        diagnostics_archive=diagnostics,
    )


@dataclass
class ArchiveManifest:
    """Manifest beside every archive batch; deletes and restores
    verify sha256 + row count against it before touching data."""

    table: str
    exported_at: str
    row_count: int
    oldest: str | None
    newest: str | None
    file_name: str
    sha256: str = field(default="")

    def verify(self, file_bytes: bytes) -> bool:
        return hashlib.sha256(file_bytes).hexdigest() == self.sha256

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def _csv_value(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def select_archive_ids(db, table: str, as_of: datetime,
                       limit: int) -> list[str]:
    """Next batch of archive-candidate ids, oldest first."""
    dialect = db.bind.dialect.name
    if table == "normalized_prices":
        cuts = {k: _bind_ts(dialect, v)
                for k, v in _cutoffs(as_of).items()}
        rows = db.execute(text(_ranked_sql(dialect) + f"""
            SELECT {_id_text(dialect)} AS id FROM ranked
            WHERE {ARCHIVE_CONDITION}
            ORDER BY created_at, id LIMIT :limit
        """), {**cuts, "limit": limit}).scalars().all()
        return [str(r) for r in rows]
    spec = next(t for t in AGE_TABLES if t.name == table)
    cutoff = _bind_ts(dialect, as_of - timedelta(days=spec.keep_days))
    rows = db.execute(text(f"""
        SELECT {_id_text(dialect)} AS id FROM {table}
        WHERE {spec.ts_column} < :cutoff
          AND NOT ({spec.extra_keep_sql or 'false'})
        ORDER BY {spec.ts_column}, id LIMIT :limit
    """), {"cutoff": cutoff, "limit": limit}).scalars().all()
    return [str(r) for r in rows]


def _fetch_rows(db, table: str, ids: list[str]) -> list[dict]:
    dialect = db.bind.dialect.name
    stmt = text(
        f"SELECT * FROM {table} WHERE {_id_text(dialect)} IN :ids "
        f"ORDER BY {TS_COLUMNS[table]}, id"
    ).bindparams(bindparam("ids", expanding=True))
    return [dict(r) for r in db.execute(stmt, {"ids": ids}).mappings()]


def export_batch(db, table: str, ids: list[str], archive_dir: Path,
                 batch_no: int, as_of: datetime) -> dict:
    """Write one CSV.gz batch + manifest, then verify by re-reading:
    sha256, row count, and exact id set must all match before the
    caller may delete anything."""
    if table not in ALL_TABLES:
        raise ValueError(f"table not in retention allowlist: {table}")
    rows = _fetch_rows(db, table, ids)
    if len(rows) != len(ids):
        raise RuntimeError(
            f"{table}: fetched {len(rows)} of {len(ids)} ids; "
            "refusing to archive a partial batch")
    archive_dir.mkdir(parents=True, exist_ok=True)
    stamp = as_of.strftime("%Y%m%dT%H%M%SZ")
    file_name = f"{table}-{stamp}-batch{batch_no:04d}.csv.gz"
    path = archive_dir / file_name
    suffix = 1
    while path.exists():  # never overwrite an earlier archive
        suffix += 1
        file_name = f"{table}-{stamp}-batch{batch_no:04d}-{suffix}.csv.gz"
        path = archive_dir / file_name
    buffer = io.StringIO()
    columns = list(rows[0].keys()) if rows else ["id"]
    writer = csv.DictWriter(buffer, fieldnames=columns)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: _csv_value(v) for k, v in row.items()})
    payload = gzip.compress(buffer.getvalue().encode(), mtime=0)
    path.write_bytes(payload)
    ts_values = [str(r[TS_COLUMNS[table]]) for r in rows]
    manifest = ArchiveManifest(
        table=table,
        exported_at=as_of.isoformat(),
        row_count=len(rows),
        oldest=min(ts_values) if ts_values else None,
        newest=max(ts_values) if ts_values else None,
        file_name=file_name,
        sha256=hashlib.sha256(payload).hexdigest(),
    )
    manifest_path = archive_dir / (file_name + ".manifest.json")
    manifest_path.write_text(json.dumps(manifest.as_dict(), indent=2))
    verified_ids = verify_archive(path, manifest_path)
    if set(verified_ids) != set(ids):
        raise RuntimeError(
            f"{table}: archive id set mismatch after verify; "
            "refusing to proceed to delete")
    return {**manifest.as_dict(), "path": str(path),
            "manifest_path": str(manifest_path)}


def verify_archive(path: Path, manifest_path: Path) -> list[str]:
    """Verify sha256 + row count; return archived ids."""
    manifest = json.loads(manifest_path.read_text())
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest["sha256"]:
        raise RuntimeError(f"sha256 mismatch: {path}")
    text_csv = gzip.decompress(payload).decode()
    rows = list(csv.DictReader(io.StringIO(text_csv)))
    if len(rows) != manifest["row_count"]:
        raise RuntimeError(
            f"row count mismatch: {path} manifest "
            f"{manifest['row_count']} vs file {len(rows)}")
    return [r["id"] for r in rows]


def pending_archives(archive_dir: Path) -> list[tuple[Path, Path]]:
    """Verified archive batches not yet marked deleted (resume)."""
    pending = []
    if not archive_dir.exists():
        return pending
    for manifest_path in sorted(archive_dir.glob("*.manifest.json")):
        archive_path = archive_dir / manifest_path.name.replace(
            ".manifest.json", "")
        deleted_marker = Path(str(archive_path) + ".deleted.json")
        if archive_path.exists() and not deleted_marker.exists():
            pending.append((archive_path, manifest_path))
    return pending


def delete_ids(db, table: str, ids: list[str],
               chunk: int = 1000) -> int:
    """Batched, committed, idempotent deletes of archived ids."""
    if table not in ALL_TABLES:
        raise ValueError(f"table not in retention allowlist: {table}")
    dialect = db.bind.dialect.name
    deleted = 0
    for start in range(0, len(ids), chunk):
        part = ids[start:start + chunk]
        stmt = text(
            f"DELETE FROM {table} WHERE {_id_text(dialect)} IN :ids"
        ).bindparams(bindparam("ids", expanding=True))
        result = db.execute(stmt, {"ids": part})
        db.commit()
        deleted += result.rowcount or 0
    return deleted


def _require_confirm(given: str | None, expected: str, action: str):
    if given != expected:
        raise SystemExit(
            f"Refusing {action}: confirmation token missing or "
            f"wrong. Re-run with --confirm {expected} only after "
            "Adam's explicit approval for this step.")


def archive_only(db, archive_dir: Path, confirm: str | None,
                 as_of: datetime | None = None,
                 batch_size: int = 20_000,
                 max_rows: int | None = None,
                 tables: tuple = ALL_TABLES) -> dict:
    """Phase 1: export every archive batch, delete nothing.
    Upload archive_dir to the GitHub Release / DuckDB home, then
    run delete_from_archive as phase 2."""
    _require_confirm(confirm, ARCHIVE_CONFIRM, "archive export")
    as_of = as_of or datetime.now(timezone.utc)
    summary: dict[str, dict] = {}
    total = 0
    for table in tables:
        if not _table_exists(db, table):
            continue
        batches, rows_done = 0, 0
        # Exported rows stay in the DB in this phase, so page by
        # excluding ids already archived in this run.
        seen: set[str] = set()
        while max_rows is None or total < max_rows:
            limit = batch_size
            if max_rows is not None:
                limit = min(limit, max_rows - total)
            ids = [i for i in select_archive_ids(
                db, table, as_of, limit + len(seen)) if i not in seen]
            ids = ids[:limit]
            if not ids:
                break
            batches += 1
            export_batch(db, table, ids, archive_dir, batches, as_of)
            seen.update(ids)
            rows_done += len(ids)
            total += len(ids)
            if len(ids) < limit:
                break
        summary[table] = {"batches": batches, "archived_rows": rows_done}
    return {"phase": "archive-only", "tables": summary,
            "total_archived_rows": total, "deleted_rows": 0}


def delete_from_archive(db, archive_dir: Path, confirm: str | None,
                        chunk: int = 1000) -> dict:
    """Phase 2: delete only ids in verified archive batches.
    Resumable/idempotent via .deleted.json sidecars."""
    _require_confirm(confirm, EXECUTE_CONFIRM, "retention delete")
    summary: dict[str, int] = {}
    for archive_path, manifest_path in pending_archives(archive_dir):
        manifest = json.loads(manifest_path.read_text())
        table = manifest["table"]
        ids = verify_archive(archive_path, manifest_path)
        deleted = delete_ids(db, table, ids, chunk=chunk)
        Path(str(archive_path) + ".deleted.json").write_text(
            json.dumps({"table": table, "archived_rows": len(ids),
                        "deleted_rows": deleted,
                        "deleted_at": datetime.now(timezone.utc).isoformat()},
                       indent=2))
        summary[table] = summary.get(table, 0) + deleted
    return {"phase": "delete-from-archive", "deleted_by_table": summary,
            "total_deleted_rows": sum(summary.values())}


def execute(db, archive_dir: Path, confirm: str | None,
            as_of: datetime | None = None, batch_size: int = 20_000,
            max_rows: int | None = None,
            tables: tuple = ALL_TABLES) -> dict:
    """Local all-in-one: archive batch -> verify -> delete batch,
    repeat. Only for a durable local archive_dir; in CI use the
    two phases so the archive is uploaded before any delete."""
    _require_confirm(confirm, EXECUTE_CONFIRM, "retention execute")
    as_of = as_of or datetime.now(timezone.utc)
    # Finish any interrupted prior run first.
    resumed = delete_from_archive(db, archive_dir, EXECUTE_CONFIRM)
    summary: dict[str, dict] = {}
    total_archived = total_deleted = 0
    for table in tables:
        if not _table_exists(db, table):
            continue
        batches = archived = deleted = 0
        while max_rows is None or total_archived < max_rows:
            limit = batch_size
            if max_rows is not None:
                limit = min(limit, max_rows - total_archived)
            ids = select_archive_ids(db, table, as_of, limit)
            if not ids:
                break
            batches += 1
            export_batch(db, table, ids, archive_dir, batches, as_of)
            result = delete_from_archive(db, archive_dir, EXECUTE_CONFIRM)
            archived += len(ids)
            deleted += result["total_deleted_rows"]
            total_archived += len(ids)
            total_deleted += result["total_deleted_rows"]
            if len(ids) < limit:
                break
        summary[table] = {"batches": batches, "archived_rows": archived,
                          "deleted_rows": deleted}
    return {"phase": "execute", "resumed_deleted_rows":
            resumed["total_deleted_rows"], "tables": summary,
            "total_archived_rows": total_archived,
            "total_deleted_rows": total_deleted,
            "vacuum": "not run -- separate explicit step"}


def vacuum_full(db, confirm: str | None,
                tables: tuple = ("normalized_prices", "alerts")) -> dict:
    """Separate explicit step, never called by execute. Locks each
    table; run only in Adam's approved maintenance window."""
    _require_confirm(confirm, VACUUM_CONFIRM, "VACUUM FULL")
    if db.bind.dialect.name != "postgresql":
        raise SystemExit("VACUUM FULL is Postgres-only")
    for table in tables:
        if table not in ALL_TABLES:
            raise ValueError(f"table not in retention allowlist: {table}")
    # Fresh engine connection: db.connection() autobegins a session
    # transaction, and SQLAlchemy then refuses to alter its
    # isolation level (hit live 2026-12-26, run 52051742446).
    with db.get_bind().connect().execution_options(
            isolation_level="AUTOCOMMIT") as connection:
        for table in tables:
            logger.info("VACUUM FULL %s", table)
            connection.execute(text(f"VACUUM FULL {table}"))
    return {"phase": "vacuum-full", "tables": list(tables)}


def restore_archive(db, archive_path: Path, manifest_path: Path,
                    confirm: str | None, chunk: int = 1000) -> dict:
    """Rollback: re-import a verified archive batch. Existing ids
    are skipped (ON CONFLICT DO NOTHING / INSERT OR IGNORE), so
    restore is idempotent. Empty CSV fields restore as NULL."""
    _require_confirm(confirm, RESTORE_CONFIRM, "retention restore")
    manifest = json.loads(manifest_path.read_text())
    table = manifest["table"]
    if table not in ALL_TABLES:
        raise ValueError(f"table not in retention allowlist: {table}")
    verify_archive(archive_path, manifest_path)
    dialect = db.bind.dialect.name
    table_columns = {c["name"]: c for c in
                     inspect(db.bind).get_columns(table)}
    text_csv = gzip.decompress(archive_path.read_bytes()).decode()
    rows = list(csv.DictReader(io.StringIO(text_csv)))
    if not rows:
        return {"phase": "restore", "table": table, "restored_rows": 0}
    columns = [c for c in rows[0] if c in table_columns]
    placeholders = []
    for col in columns:
        col_type = str(table_columns[col]["type"]).upper()
        if dialect == "postgresql" and "JSON" in col_type:
            placeholders.append(f"CAST(:{col} AS jsonb)")
        else:
            placeholders.append(f":{col}")
    verb = "INSERT OR IGNORE" if dialect == "sqlite" else "INSERT"
    suffix = "" if dialect == "sqlite" else " ON CONFLICT DO NOTHING"
    stmt = text(
        f"{verb} INTO {table} ({', '.join(columns)}) "
        f"VALUES ({', '.join(placeholders)}){suffix}")
    restored = 0
    for start in range(0, len(rows), chunk):
        part = [{c: (row[c] or None) for c in columns}
                for row in rows[start:start + chunk]]
        result = db.execute(stmt, part)
        db.commit()
        restored += result.rowcount or 0
    return {"phase": "restore", "table": table,
            "archived_rows": len(rows), "restored_rows": restored}


def price_unchanged(previous: dict, current: dict) -> bool:
    """Dedupe-on-unchanged helper (NOT wired; dedupe wiring was
    not approved Dec 26 and needs its own decision + tests
    against basis-change semantics)."""
    keys = (
        "cash_price_bu", "cash_price_mt", "basis", "futures_price",
        "futures_month", "delivery_start", "delivery_end",
        "currency", "price_kind",
    )
    return all(previous.get(k) == current.get(k) for k in keys)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--archive-only", action="store_true",
                      help="phase 1: export verified archive, no deletes")
    mode.add_argument("--delete-from-archive", action="store_true",
                      help="phase 2: delete ids in verified archive")
    mode.add_argument("--execute", action="store_true",
                      help="local archive+delete batches (durable "
                      "archive dir only; CI uses the two phases)")
    mode.add_argument("--vacuum-full", action="store_true",
                      help="separate explicit VACUUM FULL step")
    mode.add_argument("--restore", metavar="ARCHIVE_CSV_GZ",
                      help="rollback: re-import one archive batch")
    parser.add_argument("--confirm", default=None,
                        help="typed confirmation token for the mode")
    parser.add_argument("--archive-dir", default=None)
    parser.add_argument("--batch-size", type=int, default=20_000)
    parser.add_argument("--max-rows", type=int, default=None,
                        help="cap rows archived/deleted this run")
    parser.add_argument("--as-of", default=None,
                        help="ISO timestamp anchoring the windows "
                        "(default: now UTC)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO,
                        format="%(levelname)s %(message)s")
    as_of = (datetime.fromisoformat(args.as_of)
             if args.as_of else datetime.now(timezone.utc))
    if as_of.tzinfo is None:
        as_of = as_of.replace(tzinfo=timezone.utc)

    # Refuse before even opening a DB connection.
    if args.archive_only:
        _require_confirm(args.confirm, ARCHIVE_CONFIRM, "archive export")
    elif args.delete_from_archive or args.execute:
        _require_confirm(args.confirm, EXECUTE_CONFIRM, "retention delete")
    elif args.vacuum_full:
        _require_confirm(args.confirm, VACUUM_CONFIRM, "VACUUM FULL")
    elif args.restore:
        _require_confirm(args.confirm, RESTORE_CONFIRM, "retention restore")

    from app.db.session import get_sessionmaker

    with get_sessionmaker()() as db:
        if args.archive_only:
            if not args.archive_dir:
                raise SystemExit("--archive-only needs --archive-dir")
            result = archive_only(db, Path(args.archive_dir),
                                  args.confirm, as_of,
                                  args.batch_size, args.max_rows)
        elif args.delete_from_archive:
            if not args.archive_dir:
                raise SystemExit(
                    "--delete-from-archive needs --archive-dir")
            result = delete_from_archive(db, Path(args.archive_dir),
                                         args.confirm)
        elif args.execute:
            if not args.archive_dir:
                raise SystemExit("--execute needs --archive-dir")
            result = execute(db, Path(args.archive_dir), args.confirm,
                             as_of, args.batch_size, args.max_rows)
        elif args.vacuum_full:
            result = vacuum_full(db, args.confirm)
        elif args.restore:
            archive_path = Path(args.restore)
            result = restore_archive(
                db, archive_path,
                Path(str(archive_path) + ".manifest.json"),
                args.confirm)
        else:
            result = plan(db, as_of).as_dict()
    print(json.dumps(result, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
