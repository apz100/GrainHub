"""DB-backed cache for USDA reference data (Marathon Phase C).

The research routes call USDA FAS PSD / NASS Quick Stats live. Those
upstreams are slow and rate-limited, and the same world table is
requested on every page load — so decoded responses are cached in
``research_cache_entries`` and served until their TTL expires:

- PSD world tables and NASS series: 24 h (USDA revises monthly /
  weekly; a day of staleness is labelled in the response via
  ``fetched_at`` and ``cache_state``). The per-country PSD tables,
  the export-sales / export-inspections / crop-progress weeklies
  share the 24 h TTL.
- PSD attribute / unit lookup tables: 7 days (they change rarely,
  and a stale name table only affects labels, never values). The
  PSD country-name table shares the 7-day TTL.

``get_or_fetch`` is deliberately small: fresh row → return it;
missing/stale → call the fetcher, store, return. A fetcher failure
propagates (the route maps it to 502/503) and never poisons the
cache — a stale row, when one exists, is returned with
``cache_state="stale"`` instead of failing the request outright.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.research_cache import ResearchCacheEntry

TTL_HOURS: dict[str, float] = {
    "fas_psd_world": 24,
    "fas_psd_commodities": 24,
    "fas_psd_attributes": 24 * 7,
    "fas_psd_units": 24 * 7,
    # PSD per-country tables (slice 2): same 24 h as the world table.
    # The country-code → country-name lookup table is a slow-moving
    # name table like attributes / units: 7 days.
    "fas_psd_country": 24,
    "fas_psd_countries": 24 * 7,
    "nass_series": 24,
    # NASS acreage (planted / harvested acres, national + state) is
    # derived from the nass_series rows, so it shares their 24 h TTL.
    # NASS county acreage (``nass_county_acreage``, key
    # ``{COMMODITY}/{year}/{STATE}``) is fetched on demand per state,
    # never warmed — county rows for every county x 7 commodities are
    # far too many to warm — and shares the 24 h TTL. County rows lag
    # the state figures by about a year (2026 county is 0 rows;
    # 2025 is the latest county year, verified live 2026-12-09).
    "nass_acreage": 24,
    "nass_county_acreage": 24,
    # FSA acreage is NOT collected yet: the FSA Crop Acreage Data
    # files are confirmed live on fsa.usda.gov, but fsa.usda.gov
    # serves zero bytes to this VM / its egress (TLS completes, then
    # read timeout on every path, including the homepage), so no live
    # download could be verified and no FSA parser was written — see
    # the fsa-acreage report. No fsa_acreage TTL until that lands.
    # FAS Export Sales, AMS Export Inspections and NASS Crop Progress
    # are weekly publications; 24 h means the cached week is at most
    # a day stale (labelled with its week-ending date).
    "fas_export_sales": 24,
    "export_inspections": 24,
    "crop_progress": 24,
    # WASDE is monthly; 24 h means a new release is picked up within
    # a day by the twice-daily warmup, labelled by report month.
    "wasde_latest": 24,
    # CFTC Disaggregated COT: weekly (Tuesdays' positions, published
    # Fridays), so 7 days — the warmup refreshes it twice daily and
    # a stale row is served labelled stale, as with the other weeklies.
    "cot_disaggregated": 24 * 7,
    # AMS Futures Settlements: the reports publish on weekdays, so a
    # 24 h TTL means the strip is at most one trading day stale
    # (labelled with its as-of date).
    "ams_futures_settlements": 24,
    # Scraped futures strip: the warmup refreshes it twice daily;
    # 24 h TTL, same as AMS. A stale row is served labelled stale.
    "scraped_futures_strip": 24,
    # Slice 3 (2026-12-06): cadence follows each source's own
    # release rhythm. News refreshes intraday (6 h); the drought
    # map, the EIA weekly petroleum report and the GTR weekly files
    # are all weekly (7 days); river gauges move hourly/daily (1 h).
    "research_news": 6,
    "research_drought": 24 * 7,
    "research_ethanol": 24 * 7,
    "research_barge": 24 * 7,
    "research_river_levels": 1,
}
DEFAULT_TTL_HOURS = 24.0


@dataclass(frozen=True)
class CachedPayload:
    payload: dict
    cache_state: str  # "hit" | "fetched" | "stale"
    fetched_at: datetime


def _ttl_for(dataset: str) -> timedelta:
    return timedelta(hours=TTL_HOURS.get(dataset, DEFAULT_TTL_HOURS))


def _is_fresh(entry: ResearchCacheEntry, dataset: str, now: datetime) -> bool:
    fetched_at = entry.fetched_at
    if fetched_at.tzinfo is None:
        fetched_at = fetched_at.replace(tzinfo=timezone.utc)
    return now - fetched_at < _ttl_for(dataset)


def get_cached(
    db: Session, *, dataset: str, cache_key: str
) -> CachedPayload | None:
    """Return the cached payload for (dataset, cache_key), if any.

    Never fetches: a fresh row returns ``cache_state="hit"``, a
    stale row returns ``cache_state="stale"``, and no row returns
    None. For datasets whose fetcher must not run in a request —
    the scraped futures strip launches a browser, which the API
    host does not have and a request must never wait for — the
    route reads the cache this way and the warmup job is the only
    writer (via ``get_or_fetch``).
    """
    now = datetime.now(timezone.utc)
    entry = db.execute(
        select(ResearchCacheEntry).where(
            ResearchCacheEntry.dataset == dataset,
            ResearchCacheEntry.cache_key == cache_key,
        )
    ).scalars().first()
    if entry is None:
        return None
    state = "hit" if _is_fresh(entry, dataset, now) else "stale"
    return CachedPayload(payload=entry.payload, cache_state=state, fetched_at=entry.fetched_at)


def get_or_fetch(
    db: Session,
    *,
    dataset: str,
    cache_key: str,
    source: str,
    fetcher: Callable[[], dict],
) -> CachedPayload:
    """Return the cached payload for (dataset, cache_key) or fetch it.

    ``fetcher`` performs the live upstream call and returns the
    decoded payload dict. Its exceptions propagate unless a stale
    cached row exists, which is then returned as ``cache_state=
    "stale"`` so a USDA outage degrades to old data, not an error.
    """
    now = datetime.now(timezone.utc)
    entry = db.execute(
        select(ResearchCacheEntry).where(
            ResearchCacheEntry.dataset == dataset,
            ResearchCacheEntry.cache_key == cache_key,
        )
    ).scalars().first()
    if entry is not None and _is_fresh(entry, dataset, now):
        return CachedPayload(payload=entry.payload, cache_state="hit", fetched_at=entry.fetched_at)
    try:
        payload = fetcher()
    except Exception:
        if entry is not None:
            return CachedPayload(
                payload=entry.payload, cache_state="stale", fetched_at=entry.fetched_at
            )
        raise
    fetched_at = datetime.now(timezone.utc)
    if entry is None:
        entry = ResearchCacheEntry(
            dataset=dataset, cache_key=cache_key, payload=payload, source=source,
            fetched_at=fetched_at,
        )
        db.add(entry)
    else:
        entry.payload = payload
        entry.source = source
        entry.fetched_at = fetched_at
    db.commit()
    return CachedPayload(payload=payload, cache_state="fetched", fetched_at=fetched_at)
