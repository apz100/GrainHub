# Retention/archive — Dec 26, 2026 (execution built, not run)

Adam: no monthly database bill. Dec 26 13:43 EST he approved the
retention windows + archive destination and said build execution.
**Maintenance window and dedupe wiring were not approved**: no
production deletes/VACUUM have run, dedupe stays unwired, and
scheduled retention stays disabled until Adam's merge + execute
and merge + enable decisions.

## Measured basis (Dec 26, read-only)

DB 754.4 MB; `normalized_prices` 682.9 MB / 907,834 rows
(0–14d 321,521; 15–30d 249,446; 31–90d 86,569; >90d 250,298),
~752 bytes/row incl. indexes, growth ~17.3 MB/day.
`alerts` 27.1 MB / 102,422 rows (~3.8k/day).

Exact production dry-run Dec 26 13:46 EST (run 51992024341,
read-only): `normalized_prices` 913,626 rows → keep 477,590
(327,313 full 14d + 125,013 daily 15–90d + 25,264 weekly >90d),
archive **436,036 rows**, archive CSV.gz **~23 MB labelled
estimate**, DB after **~426.5 MB labelled estimate** (earlier
~313 MB estimate assumed a smaller daily/weekly keep set; the
exact series count keeps more). Under the 500 MB limit with
~73 MB headroom — dedupe/scheduled retention still matter.
`alerts` archive only 15 of 102,507: nearly all rows are
`status='new'`, which the approved policy keeps regardless of
age, so alerts keep growing ~3.8k/day until a status lifecycle
or cap is decided separately. Diagnostics archive: raw_uploads
1,510; ingestion_runs 1,760; source_health_snapshots 2,610;
research_cache_entries 0.

## Approved policy (`app/jobs/retention_archive.py`)

- `normalized_prices`: every capture 14 days; 15–90 days last
  capture per series per day; >90 days last per series per week.
  Series = company/location/commodity/source/delivery-end/
  futures-month/currency/price-kind. History API defaults to
  90 days: default view keeps daily points; long-range history
  gets weekly points, not a gap.
- `alerts`: keep 30 days + any `status='new'` regardless of age.
- Diagnostics: `raw_uploads` 30d, `ingestion_runs` 90d,
  `source_health_snapshots` 30d, `research_cache_entries` 30d.
- Archive before delete: CSV.gz + JSON manifest (row count,
  oldest/newest, sha256) per batch. Durable homes: GitHub
  Release asset on the public repo (uploaded by the archive
  phase, before any delete) + local DuckDB warehouse load:
  `duckdb grain-data/warehouse.duckdb -c "CREATE TABLE
  normalized_prices_archive AS SELECT * FROM
  read_csv('retention-archive/normalized_prices-*.csv.gz')"`.
- Index candidate `company_resolution_source` (10.8 MB, 0 scans
  measured) is NOT dropped by this code; separate decision.
- Dedupe-on-unchanged helper (`price_unchanged`) NOT wired:
  wiring changes history/basis-change semantics, needs its own
  approval + tests. Without dedupe or scheduled retention,
  growth refills the DB in ~2 months even after a shrink.

## Fail-closed execution design

Phases (manual workflow dispatch, dry-run default, no schedule):

1. `dry-run` — read-only exact counts + archive size estimate.
2. `archive-only` (confirm `RETENTION-ARCHIVE-APPROVED`) —
   exports every batch, verifies sha256 + row count + exact id
   set by re-reading each file, deletes nothing. Workflow then
   uploads the archive to a GitHub Release and prints the tag.
3. `delete-from-archive` (confirm `RETENTION-DELETE-APPROVED`,
   release tag input) — downloads the release, re-verifies each
   batch, deletes only ids present in verified archives, in
   committed chunks. `.deleted.json` sidecars make it resumable
   and idempotent; a tampered/mismatched archive blocks deletes.
4. `vacuum-full` (confirm `VACUUM-FULL-APPROVED`) — separate
   dispatch, never called by archive/delete/execute. Locks each
   table; maintenance window only.

Local all-in-one `--execute` exists for a durable local archive
dir (archive batch → verify → delete batch, resumes interrupted
archives first, `--batch-size`/`--max-rows` caps). In CI use the
two phases so the archive is uploaded before any delete.

Rollback: `--restore <batch>.csv.gz --confirm
RETENTION-RESTORE-APPROVED` re-imports a verified batch,
skipping existing ids (idempotent). Empty CSV fields restore as
NULL. Restore before any further tier runs if counts don't
reconcile (kept + archived = pre-count, or stop).

## Decisions still Adam's

1. Merge this branch.
2. Maintenance window + execute: proposed **late evening after
   the ~15:05 Toronto ingestion + snapshot publish, e.g. 22:00
   Toronto**, archive phase first (no lock, safe anytime),
   delete phase after release upload verified, VACUUM FULL last
   in the same window. Homepage snapshot/API fallback covers
   reads; ingestion must not run during delete/vacuum.
   Timing: restriction lifts Jan 17 only if every metric is
   under limit and DB quota is a daily average — execute soon
   after approval, do not wait for January.
3. Dedupe wiring: separate yes/no.
4. Enable scheduled retention (weekly dry-run first, then
   execute on the approved policy) + weekly usage monitoring
   (alert 400 MB / 3.5 GB).
5. Vercel `SNAPSHOT_BASE_URL` activation (snapshot merged
   0fa05c2) so egress stays down after the shrink.

After execution: re-measure (target <450 MB, estimate ~426.5 MB exact dry-run
labelled), homepage/API/best-bids/history live check, dashboard
size/egress/restriction check.
