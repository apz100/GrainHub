# Retention/archive prep — Dec 26, 2026 (branch-only, no deletes)

Adam: no monthly database bill; approved merging GitHub snapshot
(master 9062e8b → 0fa05c2) and prepping 14-day retention/archive.
This branch preps only. **No production deletes/writes/VACUUM have
run or are authorized by this prep.**

## Measured basis (Dec 26, read-only)

DB 754.4 MB; `normalized_prices` 682.9 MB / 907,834 rows
(0–14d 321,521; 15–30d 249,446; 31–90d 86,569; >90d 250,298),
~752 bytes/row incl. indexes, growth ~17.3 MB/day.
`alerts` 27.1 MB / 102,422 rows (~3.8k/day).
Labelled estimate: keep 14d full → DB ~313 MB; 30d → ~501 MB
(still at limit); 90d → ~566 MB.

## Prepped policy (`app/jobs/retention_archive.py`, dry-run only)

- `normalized_prices`: every capture 14 days; 15–90 days last
  capture per series per day; >90 days last per series per week.
  Series = company/location/commodity/source/delivery-end/
  futures-month/currency/price-kind. History API defaults to
  90 days: default view keeps daily points; long-range history
  gets weekly points, not a gap. Intraday captures older than
  14 days are archived, not kept hot.
- `alerts`: keep 30 days + any `status='new'` regardless of age.
- Diagnostics tables (`raw_uploads`, `ingestion_runs`,
  `source_health_snapshots`, `research_cache_entries`): propose
  30/90/30/30 days at execution time.
- `price_snapshots` JSONB >30d is only ~1.5 MB — optional.
- Index candidate: `company_resolution_source` 10.8 MB, 0 scans
  (measured) — drop candidate at execution, verify name/owner
  first. The two big indexes (140.0 + 135.2 MB) shrink with rows.
- Dedupe-on-unchanged helper prepped (`price_unchanged`), NOT
  wired: wiring changes history/basis-change semantics and needs
  its own approval + tests. Without dedupe/retention scheduling,
  growth refills the DB in ~2 months even after a shrink.
- Archive format: CSV.gz per table/tier + JSON manifest (row
  count, oldest/newest, sha256; `ArchiveManifest.verify`).
  Free durable homes: local DuckDB warehouse
  (`~/workspace/grain-data/`) + GitHub Release asset on the
  public repo (data already public). Adam picks/confirms.
- Scheduled retention: manual dry-run workflow only
  (`retention-plan-dry-run.yml`), fail-closed — the job refuses
  `--execute`; there is no delete code path in this prep.

## Execution checklist (only after Adam's explicit approval)

Decision needed from Adam, exact wording scope:
1. Retention windows above (14d full / daily to 90d / weekly
   after; alerts 30d + new) — approve or adjust.
2. Archive destination: DuckDB local + GitHub Release, or other.
3. Maintenance window for delete + VACUUM FULL (locks table;
   pooler workflow; homepage snapshot/API fallback covers reads).
4. Dedupe wiring: separate yes/no.

Then, in order: dry-run plan counts → archive export → verify
manifest counts/sha256 + spot-restore into DuckDB → delete
archived tiers in batches → VACUUM FULL/REINDEX → re-measure
(target <450 MB, estimate ~313 MB labelled) → homepage/API/
best-bids/history live check → dashboard size/egress/restriction
check → enable scheduled retention (dry-run default, execute
only on the approved policy) → weekly usage monitoring
(alert 400 MB / 3.5 GB).

Rollback: archive is the rollback — re-import CSV.gz rows by
manifest before any further tier runs; deletes happen tier by
tier with counts reconciled (kept + archived = pre-count) or
stop. VACUUM FULL is last, after counts reconcile.

Timing: restriction lifts Jan 17 only if every metric is under
limit and DB quota is a daily average — execute soon after
approval, do not wait for January.
