"""Read-only database size measurement (2026-12-26 no-spend fix).

Supabase free tier: DB 729.8/500 MB, egress 9.851/5 GB, services
restricted. Before anyone proposes deleting history, measure where
the bytes actually are: total DB size, per-table heap/index/toast
sizes, estimated row counts, and exact age buckets + JSONB share
for the likely driver tables. Strictly read-only: the transaction
is set READ ONLY and every statement is a SELECT. Nothing is
deleted, vacuumed, or altered here -- retention windows are Adam's
decision, made from these numbers.
"""

from __future__ import annotations

import json
import logging

from sqlalchemy import text

from app.db.session import get_sessionmaker

logger = logging.getLogger(__name__)

# (table, timestamp column) for exact age buckets. Column names are
# fixed literals from the models, never user input.
AGE_TABLES = [
    ("normalized_prices", "created_at"),
    ("price_snapshots", "captured_at"),
    ("source_health_snapshots", "captured_at"),
    ("ingestion_runs", "started_at"),
    ("research_cache_entries", "fetched_at"),
    ("alerts", "triggered_at"),
    ("raw_uploads", "uploaded_at"),
]

TABLE_SIZES_SQL = """
SELECT
    c.relname AS table_name,
    pg_total_relation_size(c.oid) AS total_bytes,
    pg_relation_size(c.oid) AS heap_bytes,
    pg_indexes_size(c.oid) AS index_bytes,
    COALESCE(pg_total_relation_size(c.reltoastrelid), 0) AS toast_bytes,
    GREATEST(c.reltuples, 0)::bigint AS est_rows
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind IN ('r', 'm')
ORDER BY total_bytes DESC
"""

INDEX_SIZES_SQL = """
SELECT
    t.relname AS table_name,
    i.relname AS index_name,
    pg_relation_size(i.oid) AS index_bytes,
    COALESCE(s.idx_scan, 0) AS idx_scan
FROM pg_class i
JOIN pg_namespace n ON n.oid = i.relnamespace
JOIN pg_index x ON x.indexrelid = i.oid
JOIN pg_class t ON t.oid = x.indrelid
LEFT JOIN pg_stat_user_indexes s ON s.indexrelid = i.oid
WHERE n.nspname = 'public' AND i.relkind = 'i'
ORDER BY index_bytes DESC
LIMIT 30
"""


def _age_buckets_sql(table: str, column: str) -> str:
    return f"""
    SELECT
        count(*) AS total_rows,
        count(*) FILTER (WHERE {column} >= now() - interval '14 days') AS rows_0_14d,
        count(*) FILTER (WHERE {column} < now() - interval '14 days'
                           AND {column} >= now() - interval '30 days') AS rows_15_30d,
        count(*) FILTER (WHERE {column} < now() - interval '30 days'
                           AND {column} >= now() - interval '90 days') AS rows_31_90d,
        count(*) FILTER (WHERE {column} < now() - interval '90 days') AS rows_over_90d,
        min({column}) AS oldest,
        max({column}) AS newest
    FROM {table}
    """


def measure(db) -> dict:
    """Collect the measurement dict. Read-only; safe on production."""
    db.execute(text("SET TRANSACTION READ ONLY"))
    total = db.execute(
        text("SELECT pg_database_size(current_database())")
    ).scalar_one()
    tables = [
        dict(row)
        for row in db.execute(text(TABLE_SIZES_SQL)).mappings().all()
    ]
    indexes = [
        dict(row)
        for row in db.execute(text(INDEX_SIZES_SQL)).mappings().all()
    ]
    ages: dict[str, dict] = {}
    for table, column in AGE_TABLES:
        exists = db.execute(
            text("SELECT to_regclass(:name)"), {"name": f"public.{table}"}
        ).scalar_one()
        if exists is None:
            continue
        has_column = db.execute(
            text(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = :t "
                "AND column_name = :c"
            ),
            {"t": table, "c": column},
        ).scalar_one_or_none()
        if not has_column:
            ages[table] = {"error": f"no {column} column"}
            continue
        row = db.execute(text(_age_buckets_sql(table, column))).mappings().one()
        ages[table] = {
            key: (value.isoformat() if hasattr(value, "isoformat") else value)
            for key, value in dict(row).items()
        }
    # JSONB share on the snapshot payloads: average + total stored
    # size of raw_payload_json, split by age, so dropping old
    # payloads can be priced exactly.
    jsonb = None
    if db.execute(
        text("SELECT to_regclass('public.price_snapshots')")
    ).scalar_one() is not None:
        row = db.execute(
            text(
                """
                SELECT
                    count(*) FILTER (WHERE raw_payload_json IS NOT NULL)
                        AS rows_with_payload,
                    COALESCE(sum(pg_column_size(raw_payload_json)), 0)
                        AS payload_bytes,
                    COALESCE(sum(pg_column_size(raw_payload_json)) FILTER (
                        WHERE captured_at < now() - interval '30 days'), 0)
                        AS payload_bytes_over_30d,
                    COALESCE(sum(pg_column_size(raw_payload_json)) FILTER (
                        WHERE captured_at < now() - interval '90 days'), 0)
                        AS payload_bytes_over_90d
                FROM price_snapshots
                """
            )
        ).mappings().one()
        jsonb = dict(row)
    db.rollback()
    return {
        "database_total_bytes": int(total),
        "tables": tables,
        "top_indexes": indexes,
        "age_buckets": ages,
        "price_snapshot_jsonb": jsonb,
    }


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    session_local = get_sessionmaker()
    with session_local() as db:
        result = measure(db)
    mb = 1_000_000
    logger.info(
        "database total: %.1f MB", result["database_total_bytes"] / mb
    )
    for table in result["tables"]:
        logger.info(
            "table %-32s total %8.1f MB heap %8.1f index %8.1f "
            "toast %8.1f est_rows %d",
            table["table_name"],
            table["total_bytes"] / mb,
            table["heap_bytes"] / mb,
            table["index_bytes"] / mb,
            table["toast_bytes"] / mb,
            table["est_rows"],
        )
    print(json.dumps(result, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
