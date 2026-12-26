"""14-day retention/archive PREP -- dry-run only (2026-12-26).

Adam approved prepping 14-day retention/archive after the measured
DB hit 754.4 MB (normalized_prices 682.9 MB / 907,834 rows,
~752 bytes/row incl. indexes, ~17.3 MB/day growth). This module
PLANS only: read-only counts of what each retention tier would
keep/archive, an archive manifest format, and an unchanged-price
dedupe helper for ingestion. It contains no delete/update/vacuum
path at all -- execution needs Adam's separate explicit approval
of the exact windows + archive destination (see
docs/decisions/retention-archive-dec26.md).

Policy prepped:
- normalized_prices: keep every capture 14 days; 15-90 days keep
  last capture per series per day; >90 days keep last per series
  per week. Everything removed is archived first (CSV.gz +
  manifest with row counts + sha256), never silently dropped.
- alerts: keep 30 days plus any status='new' regardless of age.
- raw_uploads / ingestion_runs / source_health_snapshots /
  research_cache_entries: keep 30/90/30/30 days (diagnostics).
- price_snapshots JSONB payloads >30d are minor (1.5 MB measured);
  nulling them is optional, not the lever.
Estimated DB after normalized_prices tiering alone: ~313 MB
(labelled estimate from measured bytes/row, before VACUUM FULL).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
from dataclasses import dataclass, field

from sqlalchemy import text

logger = logging.getLogger(__name__)

FULL_DAYS = 14
DAILY_DAYS = 90
ALERTS_DAYS = 30
MEASURED_BYTES_PER_ROW = 752  # Dec 26 measurement, incl. indexes
MEASURED_DB_MB = 754.4

# Series identity for downsampling: one bid series over time.
SERIES_KEY = (
    "coalesce(company_id::text,''), coalesce(location_id::text,''), "
    "location, commodity_name, coalesce(source_name,''), "
    "coalesce(delivery_end,''), coalesce(futures_month,''), "
    "coalesce(currency,''), price_kind"
)

PLAN_SQL = f"""
WITH ranked AS (
    SELECT id, created_at,
        row_number() OVER (
            PARTITION BY {SERIES_KEY}, date_trunc('day', created_at)
            ORDER BY created_at DESC, id DESC) AS rn_day,
        row_number() OVER (
            PARTITION BY {SERIES_KEY}, date_trunc('week', created_at)
            ORDER BY created_at DESC, id DESC) AS rn_week
    FROM normalized_prices
)
SELECT
    count(*) AS total_rows,
    count(*) FILTER (WHERE created_at >= now() - interval '{FULL_DAYS} days')
        AS keep_full_14d,
    count(*) FILTER (WHERE created_at < now() - interval '{FULL_DAYS} days'
        AND created_at >= now() - interval '{DAILY_DAYS} days'
        AND rn_day = 1) AS keep_daily_15_90d,
    count(*) FILTER (WHERE created_at < now() - interval '{DAILY_DAYS} days'
        AND rn_week = 1) AS keep_weekly_over_90d,
    count(*) FILTER (WHERE created_at < now() - interval '{FULL_DAYS} days'
        AND created_at >= now() - interval '{DAILY_DAYS} days'
        AND rn_day > 1) AS archive_daily_tier,
    count(*) FILTER (WHERE created_at < now() - interval '{DAILY_DAYS} days'
        AND rn_week > 1) AS archive_weekly_tier
FROM ranked
"""

ALERTS_SQL = f"""
SELECT count(*) AS total_rows,
    count(*) FILTER (WHERE triggered_at >= now() - interval '{ALERTS_DAYS} days'
        OR status = 'new') AS keep_rows,
    count(*) FILTER (WHERE triggered_at < now() - interval '{ALERTS_DAYS} days'
        AND status <> 'new') AS archive_rows
FROM alerts
"""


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
    bytes_per_row: int = MEASURED_BYTES_PER_ROW

    @property
    def keep_rows(self) -> int:
        return self.keep_full_14d + self.keep_daily_15_90d + self.keep_weekly_over_90d

    @property
    def archive_rows(self) -> int:
        return self.archive_daily_tier + self.archive_weekly_tier

    @property
    def estimated_db_mb_after(self) -> float:
        """Labelled estimate: measured DB minus archived rows x
        measured bytes/row. Real size only after VACUUM FULL."""
        saved_mb = self.archive_rows * self.bytes_per_row / 1_000_000
        return round(MEASURED_DB_MB - saved_mb, 1)

    def as_dict(self) -> dict:
        return {
            "dry_run": True,
            "policy": {
                "full_days": FULL_DAYS,
                "daily_until_days": DAILY_DAYS,
                "weekly_after_days": DAILY_DAYS,
                "alerts_days": ALERTS_DAYS,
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
            "estimated_db_mb_after_labelled": self.estimated_db_mb_after,
            "execution": "NOT AUTHORIZED -- archive + delete + "
            "VACUUM FULL need Adam's separate explicit approval",
        }


def plan(db) -> RetentionPlan:
    """Read-only plan counts. Safe on production."""
    db.execute(text("SET TRANSACTION READ ONLY"))
    row = db.execute(text(PLAN_SQL)).mappings().one()
    alerts = db.execute(text(ALERTS_SQL)).mappings().one()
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
    )


@dataclass
class ArchiveManifest:
    """Manifest written beside every archive export so a restore
    can verify counts + integrity before any delete is approved."""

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


def price_unchanged(previous: dict, current: dict) -> bool:
    """Dedupe-on-unchanged helper for ingestion (prep, not wired).

    A re-polled bid whose cash/basis/futures/delivery/currency are
    identical to the last stored row for the same series does not
    need a new history row; ingestion would touch last-seen
    instead. Wiring this changes history semantics (basis-change
    detection reads prior rows), so it needs its own approval +
    tests against basis_change before enabling.
    """
    keys = (
        "cash_price_bu", "cash_price_mt", "basis", "futures_price",
        "futures_month", "delivery_start", "delivery_end",
        "currency", "price_kind",
    )
    return all(previous.get(k) == current.get(k) for k in keys)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--execute", action="store_true",
        help="REFUSED: execution is not implemented in prep; "
        "archive/delete/VACUUM need Adam's separate approval",
    )
    args = parser.parse_args(argv)
    if args.execute:
        raise SystemExit(
            "Refusing: retention execution is not authorized. "
            "Dry-run plan only until Adam approves exact windows "
            "+ archive destination."
        )
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    from app.db.session import get_sessionmaker

    with get_sessionmaker()() as db:
        result = plan(db)
    print(json.dumps(result.as_dict(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
