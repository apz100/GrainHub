"""Warm the USDA research cache on a schedule.

Background (first scheduled ingestion run, 46099501182, 2026-11-27):
the twice-daily "Scheduled ingestion" workflow never calls the USDA
APIs — it runs a file cycle (currently 0 sources) and the web poll —
so NASS_API_KEY / FAS_DATA_GOV_API_KEY sat unused there, and USDA
data was only fetched on demand when a research page (or anything
else) first asked for it. Emails, the newsletter, alerts and other
features cannot rely on that: they need the data already cached in
``research_cache_entries`` before they run.

This job pre-fetches exactly what the research routes cache, using
the same fetchers and the same ``(dataset, cache_key)`` pairs, so a
warmed row is byte-for-byte what the route would have stored on its
first live call:

- FAS PSD attribute + unit name tables (``fas_psd_attributes`` /
  ``fas_psd_units``, key ``all``) — the lookups that decode world rows.
- FAS PSD world tables (``fas_psd_world``, key ``{code}/{year}``) for
  the seven commodities the web PSD page serves: Corn 0440000,
  Soybeans 2222000, Wheat 0410000, Barley 0430000, Oats 0452000,
  Sorghum 0459200, Rice (Milled) 0422110. (Codes verified live
  against the PSD catalogue 2026-12-06 — Oats is 0452000 and
  Sorghum 0459200, not the codes a guess would produce.)
- FAS PSD per-country tables (``fas_psd_country``, key
  ``{code}/{year}/all``) for the same seven commodities — the full
  balance sheet for every country (corn 2026: 125 countries), the
  WASDE-depth fill. Plus the country-name table
  (``fas_psd_countries``, key ``all``) that labels the codes.
- FAS PSD commodity catalogue (``fas_psd_commodities``, key ``{code}``)
  for the same seven codes. (The upstream ignores the code and returns
  the full 63-row list every time; the rows are filtered client-side,
  exactly as the route does — seven near-identical calls is the price
  of exact key parity with the route.)
- NASS Quick Stats series (``nass_series``, key ``{COMMODITY}/{year}``)
  for CORN / SOYBEANS / WHEAT / BARLEY / OATS / SORGHUM / RICE — the
  same seven grains.
- NASS acreage (``nass_acreage``, key ``{COMMODITY}/{year}``) — the
  planted / harvested acreage rows filtered out of the series above
  (national + state, unit ACRES; the biotech-% / size-group-% rows
  that share the AREA PLANTED category are excluded by short_desc).
  Derived from the cached series row, never a second upstream call.
- FSA acreage: NOT collected (2026-12-08). The FSA Crop Acreage Data
  files are confirmed live on fsa.usda.gov (2026 as of Nov 10, 2026
  and the 2025 final as of Jan 12, 2026), but fsa.usda.gov serves
  zero bytes to the VM / GitHub-runner-style egress used here — TLS
  completes, then a read timeout on every path — so no live download
  could be verified and no FSA parser was written. See the
  fsa-acreage report for the exact URLs and the shape lead.
- FAS Export Sales (``fas_export_sales``, key ``latest``) — the
  latest week, per destination country + national TOTAL (Socrata
  mirror, no key).
- AMS Export Inspections (``export_inspections``, key ``latest``) —
  the latest weekly wa_gr101.txt, all five tables (public file, no
  key).
- NASS Crop Progress (``crop_progress``, key ``latest``) — the
  latest weekly file, state x stage + conditions + moisture +
  fieldwork days (public file, no key).
- WASDE (``wasde_latest``, key ``latest``) — the current monthly
  release discovered on ESMIS, headline U.S. ending stocks per
  commodity (public file, no key). Added 2026-12-15: WASDE was
  manual-ingest-only and its parser returned zero rows on the real
  file format, so the page had never shown data.
- CFTC Disaggregated COT (``cot_disaggregated``, key ``latest``) —
  the latest weekly futures+options combined positioning for grain
  markets (Socrata, no key; CFTC publishes Fridays). 7-day TTL:
  the warmup runs twice daily, so a fresh week is picked up within
  a day of publication and a stale row is never served past a week.
  The Legacy COT stays manual-only (admin ingest-file) — it has no
  warm target, by design.
- AMS Futures Settlements (``ams_futures_settlements``, key
  ``latest``) — the CBOT strip's end-of-day closes, parsed from
  one state report PDF (the same block in every report).
- Slice 3 (2026-12-06): NASS news (``research_news``), USDM
  drought statistics (``research_drought``), GTR barge rates +
  movements (``research_barge``), river levels (``research_river_levels``)
  — all key ``latest``. Ethanol (``research_ethanol``) is warmed
  only when the free EIA key is configured (Adam's step).
- Scraped futures strip (``scraped_futures_strip``, key
  ``latest``) — the delayed quotes from the public pages (CME,
  Barchart Marketplace elevator boards, FMN, front-month
  cross-checks), 16 calendar months plus meal/oil. Last, so a
  slow or blocked scrape never delays the AMS warm above.

The year is the current calendar year, matching the site's defaults
(the PSD page defaults to 2026; ``--year`` overrides it for a
backfill or a check).

Idempotency comes free from ``get_or_fetch``: the cache has a unique
``(dataset, cache_key)`` constraint and a fresh row is never
re-fetched, so re-running the job is a no-op while the TTLs hold
(24 h for world / country / commodities / NASS series / the three
weeklies, 7 days for the name tables, 6 h for news, 1 h for river
levels, 7 days for drought / ethanol / barge). A run therefore
costs a few hundred upstream calls at most — the seven NASS series
dominate (~52 state chunks each) — plus the slice-3 feeds (4 calls,
5 when the EIA key is configured) — and usually near zero. Worst
case, if every NASS chunk failed on every attempt, the seven series
could take ~45 min inside the ingestion workflow's 60 min timeout;
the normal case is minutes, and a single dataset failing never fails
the run.

Exit-code contract (same shape as ``poll_sources.run_once``): 0 when
the cycle completed and at least one dataset refreshed; 1 when
nothing refreshed at all (e.g. keys missing — a systemic config
failure worth a red run) or the job itself crashed. A single
dataset failing (upstream down, rate-limited) does not fail the
run — the stale row, if any, stays in place and the next scheduled
run retries it.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_sessionmaker
from app.platform.market_data.sources.ams_source import fetch_ams_futures_settlements
from app.platform.market_data.sources.futures_scrape_source import (
    fetch_scraped_futures_strip,
)
from app.services.research import (
    NASS_COMMODITIES,
    fetch_commitments_of_traders_disaggregated,
    fetch_crop_progress,
    fetch_export_inspections,
    fetch_export_sales,
    fetch_fas_psd,
    fetch_fas_psd_attribute_names,
    fetch_fas_psd_country,
    fetch_fas_psd_country_names,
    fetch_fas_psd_unit_names,
    fetch_fas_psd_world,
    fetch_nass_quick_stats,
    fetch_wasde_latest,
    filter_nass_acreage_records,
    parse_fas_psd_rows,
    parse_nass_records,
)
from app.services.research_cache import get_cached, get_or_fetch
from app.services.research_news import (
    fetch_barge,
    fetch_drought,
    fetch_ethanol,
    fetch_nass_news,
    fetch_river_levels,
)

# The commodities the web PSD page serves (apps/web/app/research/psd).
# PSD codes are the catalogue's own identifiers; NASS names are the
# Quick Stats commodity_desc values.
PSD_COMMODITIES: tuple[tuple[str, str], ...] = (
    ("0440000", "Corn"),
    ("2222000", "Soybeans"),
    ("0410000", "Wheat"),
    ("0430000", "Barley"),
    ("0452000", "Oats"),
    ("0459200", "Sorghum"),
    ("0422110", "Rice"),
)
# NASS_COMMODITIES lives in app.services.research (imported above) —
# the same seven grains, shared with the /acreage route.


@dataclass(frozen=True)
class WarmTarget:
    dataset: str
    cache_key: str
    source: str
    fetcher: Callable[[], dict]


def _current_year() -> int:
    return datetime.now(timezone.utc).year


def _psd_names(db: Session | None, kind: str, *, dry_run: bool) -> dict[int, str]:
    """PSD attribute/unit name tables, exactly as the route resolves them.

    In a real run this goes through ``get_or_fetch`` (the name tables
    are themselves warm targets, warmed first, so this is a cache hit
    in practice). In dry-run mode there is no session, so the tables
    are fetched directly — the check still proves upstream
    reachability and decoding without writing anything.
    """
    if kind == "attributes":
        dataset, fetch_names = "fas_psd_attributes", fetch_fas_psd_attribute_names
    else:
        dataset, fetch_names = "fas_psd_units", fetch_fas_psd_unit_names
    if dry_run:
        return fetch_names()
    cached = get_or_fetch(
        db,
        dataset=dataset,
        cache_key="all",
        source="USDA FAS PSD",
        fetcher=lambda: {"names": {str(k): v for k, v in fetch_names().items()}},
    )
    return {int(k): str(v) for k, v in cached.payload.get("names", {}).items()}


def _fetch_psd_world(db: Session | None, code: str, year: int, *, dry_run: bool) -> dict:
    """Decoded world PSD table — the route's ``_fetch_world`` verbatim."""
    raw_rows = fetch_fas_psd_world(commodity_code=code, market_year=year)
    attributes = _psd_names(db, "attributes", dry_run=dry_run)
    units = _psd_names(db, "units", dry_run=dry_run)
    return {"rows": parse_fas_psd_rows(raw_rows, attribute_names=attributes, unit_names=units)}


def _psd_country_names(db: Session | None, *, dry_run: bool) -> dict[str, str]:
    """PSD country-code → country-name table, exactly as the route resolves it.

    Keys are two-letter codes, not ids, so they stay strings (the
    int-keyed ``_psd_names`` helper would crash on "BR").
    """
    if dry_run:
        return fetch_fas_psd_country_names()
    cached = get_or_fetch(
        db,
        dataset="fas_psd_countries",
        cache_key="all",
        source="USDA FAS PSD",
        fetcher=lambda: {"names": fetch_fas_psd_country_names()},
    )
    return {str(k): str(v) for k, v in cached.payload.get("names", {}).items()}


def _fetch_psd_country(db: Session | None, code: str, year: int, *, dry_run: bool) -> dict:
    """Decoded per-country PSD table — the route's ``_fetch_country`` verbatim.

    One upstream call (country=all) returns every country; the route
    filters by code or name client-side.
    """
    raw_rows = fetch_fas_psd_country(
        commodity_code=code, country_code="all", market_year=year
    )
    attributes = _psd_names(db, "attributes", dry_run=dry_run)
    units = _psd_names(db, "units", dry_run=dry_run)
    countries = _psd_country_names(db, dry_run=dry_run)
    return {
        "rows": parse_fas_psd_rows(
            raw_rows, attribute_names=attributes, unit_names=units, country_names=countries
        )
    }


def _fetch_nass_series(
    commodity: str, year: int, memo: dict[tuple[str, int], dict] | None = None
) -> dict:
    """Parsed NASS series — the route's ``_fetch_series`` verbatim.

    ``memo`` is the per-run cache shared with the acreage fetch
    below: in dry-run mode there is no DB row to derive from, so the
    series target's fetch is reused in-process instead of issuing
    the same ~52 state chunks a second time.
    """
    key = (commodity, year)
    if memo is not None and key in memo:
        return memo[key]
    payload = {
        "records": parse_nass_records(fetch_nass_quick_stats(commodity=commodity, year=year)),
    }
    payload["total_records"] = len(payload["records"])
    if memo is not None:
        memo[key] = payload
    return payload


def _fetch_nass_acreage(
    db: Session | None,
    commodity: str,
    year: int,
    *,
    dry_run: bool,
    memo: dict[tuple[str, int], dict],
) -> dict:
    """Planted / harvested acreage rows for one commodity/year.

    Derived from the series the ``nass_series`` target already
    fetched — never a second upstream call in a normal run. The
    series target runs first, so in a real run its cached row is
    read here (fresh or stale — it was just written); in dry-run
    mode the memoised series fetch is reused. A missing cache row
    falls back to the memoised live fetch, so the target also works
    standalone. ``filter_nass_acreage_records`` drops the
    biotech-% / size-group-% rows that share the AREA PLANTED
    category (see app.services.research).
    """
    records: list[dict] | None = None
    if not dry_run and db is not None:
        cached = get_cached(db, dataset="nass_series", cache_key=f"{commodity}/{year}")
        if cached is not None:
            records = cached.payload.get("records", [])
    if records is None:
        records = _fetch_nass_series(commodity, year, memo)["records"]
    rows = filter_nass_acreage_records(records)
    return {"records": rows, "total_records": len(rows)}


def build_targets(db: Session | None, year: int, *, dry_run: bool = False) -> list[WarmTarget]:
    """All cache rows the research routes serve, in warm order.

    Name tables first: the world-table fetchers resolve their decode
    lookups through them.
    """
    targets: list[WarmTarget] = [
        WarmTarget(
            dataset="fas_psd_attributes", cache_key="all", source="USDA FAS PSD",
            fetcher=lambda: {"names": {str(k): v for k, v in fetch_fas_psd_attribute_names().items()}},
        ),
        WarmTarget(
            dataset="fas_psd_units", cache_key="all", source="USDA FAS PSD",
            fetcher=lambda: {"names": {str(k): v for k, v in fetch_fas_psd_unit_names().items()}},
        ),
        WarmTarget(
            dataset="fas_psd_countries", cache_key="all", source="USDA FAS PSD",
            fetcher=lambda: {"names": fetch_fas_psd_country_names()},
        ),
    ]
    for code, _label in PSD_COMMODITIES:
        targets.append(
            WarmTarget(
                dataset="fas_psd_world", cache_key=f"{code}/{year}", source="USDA FAS PSD",
                fetcher=lambda code=code: _fetch_psd_world(db, code, year, dry_run=dry_run),
            )
        )
    for code, _label in PSD_COMMODITIES:
        targets.append(
            WarmTarget(
                dataset="fas_psd_country", cache_key=f"{code}/{year}/all", source="USDA FAS PSD",
                fetcher=lambda code=code: _fetch_psd_country(db, code, year, dry_run=dry_run),
            )
        )
    for code, _label in PSD_COMMODITIES:
        targets.append(
            WarmTarget(
                dataset="fas_psd_commodities", cache_key=code, source="USDA FAS PSD",
                fetcher=lambda code=code: {"rows": fetch_fas_psd(commodity_code=code)},
            )
        )
    # One memo per run, shared by the series and acreage fetchers
    # (see _fetch_nass_series): in dry-run mode the acreage target
    # reuses the series target's in-process fetch.
    series_memo: dict[tuple[str, int], dict] = {}
    for commodity in NASS_COMMODITIES:
        targets.append(
            WarmTarget(
                dataset="nass_series", cache_key=f"{commodity}/{year}",
                source="USDA NASS Quick Stats",
                fetcher=lambda commodity=commodity: _fetch_nass_series(commodity, year, series_memo),
            )
        )
    # Acreage, derived from the series rows above — immediately
    # after them, so the cached row is in place when the fetcher
    # reads it (real mode) and the memo is warm (dry-run mode).
    for commodity in NASS_COMMODITIES:
        targets.append(
            WarmTarget(
                dataset="nass_acreage", cache_key=f"{commodity}/{year}",
                source="USDA NASS Quick Stats",
                fetcher=lambda commodity=commodity: _fetch_nass_acreage(
                    db, commodity, year, dry_run=dry_run, memo=series_memo
                ),
            )
        )
    # The three weekly publications (no keys — public files / open
    # Socrata mirror). Warmed here so the routes are cache hits on
    # first load; a failure here never fails the run.
    targets.append(
        WarmTarget(
            dataset="fas_export_sales", cache_key="latest",
            source="USDA FAS Export Sales",
            fetcher=lambda: {"rows": fetch_export_sales()},
        )
    )
    targets.append(
        WarmTarget(
            dataset="export_inspections", cache_key="latest",
            source="USDA AMS Export Grain Inspections",
            fetcher=lambda: {"rows": fetch_export_inspections()},
        )
    )
    targets.append(
        WarmTarget(
            dataset="crop_progress", cache_key="latest",
            source="USDA NASS Crop Progress",
            fetcher=lambda: {"rows": fetch_crop_progress()},
        )
    )
    targets.append(
        WarmTarget(
            dataset="wasde_latest", cache_key="latest",
            source="USDA WASDE",
            fetcher=fetch_wasde_latest,
        )
    )
    targets.append(
        WarmTarget(
            dataset="cot_disaggregated", cache_key="latest",
            source="CFTC Commitments of Traders (Disaggregated)",
            fetcher=lambda: {"rows": fetch_commitments_of_traders_disaggregated()},
        )
    )
    # AMS Futures Settlements: the strip's EOD prices, parsed from
    # one state report PDF (same block in every report). Warmed here
    # so the strip is a cache hit on first load, not a live fetch.
    targets.append(
        WarmTarget(
            dataset="ams_futures_settlements", cache_key="latest",
            source="USDA AMS Market News",
            fetcher=fetch_ams_futures_settlements,
        )
    )
    # Slice 3 (2026-12-06): news, drought, barge, river levels.
    # Warmed BEFORE the strip, so the strip stays last (the
    # "scraped last" contract in test_futures_scrape.py) — a slow
    # scrape never delays these either. Ethanol is included only
    # when the free EIA key is configured (Adam's step); without it
    # the fetcher would raise ResearchKeyRequired on every run.
    targets.append(
        WarmTarget(
            dataset="research_news", cache_key="latest",
            source="USDA NASS Newsroom",
            fetcher=lambda: fetch_nass_news(limit=200),
        )
    )
    targets.append(
        WarmTarget(
            dataset="research_drought", cache_key="latest",
            source="U.S. Drought Monitor",
            fetcher=fetch_drought,
        )
    )
    if settings.eia_api_key:
        targets.append(
            WarmTarget(
                dataset="research_ethanol", cache_key="latest",
                source="U.S. Energy Information Administration",
                fetcher=fetch_ethanol,
            )
        )
    targets.append(
        WarmTarget(
            dataset="research_barge", cache_key="latest",
            source="USDA AMS Grain Transportation Report",
            fetcher=fetch_barge,
        )
    )
    targets.append(
        WarmTarget(
            dataset="research_river_levels", cache_key="latest",
            source="USGS NWIS / PEGELONLINE / Panama Canal Authority",
            fetcher=fetch_river_levels,
        )
    )
    # Scraped futures strip: the delayed quotes from the public
    # pages (CME, FMN, AgWeb, the Marketplace classic board, the
    # front-month cross-checks, and Investing.com last) — 16
    # calendar months plus meal/oil.
    # Last, so a slow or blocked scrape never delays the AMS warm above; the route falls back to AMS when the scrape
    # fills nothing. Runs Playwright (the ingestion runner
    # installs the browsers); on a host without Chromium the
    # fetcher fails fast and the warmup records it, it never
    # crashes the run.
    targets.append(
        WarmTarget(
            dataset="scraped_futures_strip", cache_key="latest",
            source="Public quotes pages (scraped)",
            fetcher=fetch_scraped_futures_strip,
        )
    )
    return targets


def run_once(*, year: int | None = None, dry_run: bool = False) -> int:
    """Warm every research-cache row once. Returns an exit code (0/1)."""
    year = year if year is not None else _current_year()
    session = None if dry_run else get_sessionmaker()()
    try:
        targets = build_targets(session, year, dry_run=dry_run)
        warmed = 0
        failed = 0
        for target in targets:
            try:
                if dry_run:
                    payload = target.fetcher()
                    rows = next(
                        (
                            payload[key]
                            for key in ("rows", "records", "items", "gauges", "states", "rates")
                            if isinstance(payload.get(key), list)
                        ),
                        [],
                    )
                    print(
                        f"warm dataset={target.dataset} key={target.cache_key} "
                        f"state=dry-run rows={len(rows)}"
                    )
                else:
                    cached = get_or_fetch(
                        session,
                        dataset=target.dataset,
                        cache_key=target.cache_key,
                        source=target.source,
                        fetcher=target.fetcher,
                    )
                    # Row count, same shape as the dry-run line: rows
                    # / records for data tables, names for the lookup
                    # tables. A cache hit reports the stored row count
                    # too, so the log proves what the routes will serve.
                    rows = cached.payload.get(
                        "rows",
                        cached.payload.get(
                            "records", cached.payload.get("names", [])
                        ),
                    )
                    print(
                        f"warm dataset={target.dataset} key={target.cache_key} "
                        f"state={cached.cache_state} rows={len(rows)}"
                    )
                warmed += 1
            except Exception as exc:  # noqa: BLE001 - per-dataset failure, not a crash
                print(
                    f"warm_failed dataset={target.dataset} key={target.cache_key} "
                    f"error={exc!r}"
                )
                failed += 1
        print(f"warmed={warmed} failed={failed} year={year} dry_run={dry_run}")
        # 0 means "the cycle ran"; 1 means "nothing was cached at all"
        # (keys missing, both upstreams down) or the job crashed below.
        return 0 if warmed > 0 else 1
    except Exception as exc:  # noqa: BLE001 - systemic failure, not a dataset failure
        print(f"warmup_failed error={exc!r}")
        return 1
    finally:
        if session is not None:
            session.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Warm the USDA research cache.")
    parser.add_argument(
        "--year", type=int, default=None,
        help="Marketing / NASS year to warm (default: current year).",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Fetch from USDA and report row counts without writing to the DB.",
    )
    args = parser.parse_args()
    return run_once(year=args.year, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
