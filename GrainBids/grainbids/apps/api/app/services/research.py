"""USDA / official-report research collectors (Research silo v1).

Design, from the super plan:
- NASS Quick Stats and FAS PSD are key-gated free APIs. With no key
  configured they raise ``ResearchKeyRequired`` and never call the API.
- WASDE / Crop Progress / Grain Stocks are public downloads, not an
  API. ``ingest_public_file`` downloads a caller-supplied official
  URL (or accepts supplied text) and parses only what it can find,
  recording source + vintage on every row. It never invents a number:
  a value that is not in the file is simply absent.
- Grain Stocks is a quarterly NASS txt release on ESMIS. Each release
  has its own txt URL (see ``GRAIN_STOCKS_TXT_URL`` — the Sep 30 2026
  release, verified 2026-11-19); pass the current release's txt URL
  from the ESMIS Grain Stocks page. Only the "Domestic Units" summary
  table is parsed (on-farm / off-farm / total, latest year in the file).
- Crop Production is a monthly NASS txt release on ESMIS. Each release
  has its own txt URL (see ``CROP_PRODUCTION_TXT_URL`` — the Nov 10
  2026 release, verified 2026-11-19); pass the current release's txt
  URL from the ESMIS Crop Production page. Only the per-crop "Area
  Harvested, Yield, and Production - States and United States" tables
  are parsed (Corn for Grain, Sorghum for Grain, Soybeans for Beans,
  Rice — the four whose units were verified in the Nov 10 2026 file),
  and only their "United States" rows. A row with fewer than the
  expected 7 numbers (blank cells) is skipped, never positionally
  guessed.
  Environment (Socrata JSON, no key): the Legacy futures-only dataset
  ``6dca-aqww``. The historical zip (``deacotYYYY.zip``) returned HTTP
  403 to a plain GET on 2026-11-19, so the API is the supported route.
  The parser keeps only the latest report date present in the payload
  and only grain markets.
  The Disaggregated futures+options combined dataset is ``kh3c-gbw2``
  (verified live 2026-12-08: Socrata view "Disaggregated - Combined",
  latest week 2026-12-01, 295 markets). Its rows carry the four
  trader categories — Producer/Merchant, Swap Dealers, Managed Money,
  Other Reportables — long/short/spread on the combined
  (futures+options) ``_all`` fields, plus the same grain markets as
  Legacy except spring wheat is ``WHEAT-HRSPRING`` (MIAX, not the
  Legacy ``WHEAT-HRS`` key) and it also carries ``CANOLA`` (ICE
  Futures U.S., OI 345,510 on 2026-12-01). The parser keeps only the
  latest report date and only grain markets, same as Legacy.
- Export Sales is read from the USDA AgTransport open-data mirror of
  FAS Export Sales Reporting (Socrata JSON, no key). The dataset is
  per-country rows with no TOTAL row (verified 2026-11-19), so the
  parser keeps one row per (commodity, type, country, metric) for the
  latest week-ending date and adds a summed national-total row per
  (commodity, type, metric) with country "TOTAL" — the headline
  number is preserved and the destination breakdown is kept. The
  canonical weekly report itself is a PDF, and the FAS ESR API is
  key-gated (data.gov key, same as FAS PSD) — neither is parsed here.
- Export Inspections is the AMS / FGIS weekly wa_gr101.txt (public,
  no key). Five tables: summary by grain, soybeans by port area +
  country, wheat by class / region / port area, grains by region +
  port area, grains by region + country of destination. The file's
  CORRECTIONS section (amendments to earlier weeks) is skipped, never
  parsed as current-week values.
- All network calls use a contact User-Agent, a timeout, and honour
  HTTP 429 by raising ``ResearchUpstreamError`` (the caller backs off).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import email.utils
import json
import re
import time

import requests

from app.core.config import settings

NASS_BASE_URL = "https://quickstats.nass.usda.gov/api"
FAS_PSD_BASE_URL = "https://api.fas.usda.gov/api/psd"

# NASS Quick Stats gets its own longer read timeout plus a bounded
# retry — the shared 30 s timeout (settings.research_http_timeout_seconds)
# does NOT apply to it. Why: the warmup's three consecutive runs
# (00:33, 12:28, 15:51 EST, 2026-11-28) all hit the 30 s read timeout
# on all three NASS series while every FAS dataset warmed fine. The
# NASS queries are wide (the CORN 2026 query returns ~20,778 records,
# verified 2026-11-19) and the upstream takes >30 s to assemble them,
# so a retry at 30 s would just fail three times the same way — the
# per-attempt timeout has to be longer, not just the attempt count.
# Worst case per series: 120 + 10 + 120 + 30 + 120 = 400 s; all three
# series failing on every attempt adds ~20 min to a warmup run, inside
# the ingestion workflow's 60 min timeout. The FAS fetchers below keep
# the shared 30 s timeout and no retry — deliberately untouched.
#
# 2026-11-29: the 120 s timeout did NOT fix it either — three more
# runs (manual 23:07 EST 2026-11-28, scheduled 16:15 EST 2026-11-29)
# still failed all three NASS series at read timeout=120, and
# standalone probes outside the app timed out the same way (90–300 s,
# one USDA 504, and on 2026-11-29 even a get_counts call timed out),
# so the upstream is slow assembling wide responses, not our client
# timing out early. The fix is smaller asks: fetch_nass_quick_stats
# now splits each series into 52 state chunks (NASS_CHUNK_STATES
# below) instead of one ~20,778-record request. A chunk is 1–2 orders
# of magnitude smaller, so each request assembles in seconds when the
# upstream is healthy. The 120 s timeout and 3-attempt retry still
# apply per chunk — unchanged.
#
# 2026-12-04: the split exposed the next failure mode — Quick Stats
# returns HTTP 400 {"error": ["bad request - invalid query"]} for any
# query matching ZERO records, so the warmup died on the third chunk
# (ALASKA) of every run. A 400 on a chunk is therefore verified with a
# cheap get_counts call using the same filters: count 0 means the
# chunk is genuinely empty and is skipped; count > 0 means the 400 is
# a real problem and the fetch fails. The empty-state list is NOT
# hardcoded — emptiness varies by commodity and year. See the
# diagnosis (nass-400-diagnosis-2026-12-04.md): full 153-request sweep
# verified live — CORN 49/51 OK (bad: ALASKA, HAWAII), SOYBEANS and
# WHEAT 44/51 each (bad: ALASKA, CONNECTICUT, HAWAII, MAINE,
# MASSACHUSETTS, RHODE ISLAND, VERMONT); every failing chunk had
# get_counts = 0 and every non-empty chunk returned 200.
#
# 2026-12-05: the 400 fix proved itself in scheduled run 47593502526
# (warmed=11 failed=1 — CORN and SOYBEANS warm cleanly now), but the
# run exposed the NEXT failure mode: WHEAT/2026 failed on its last
# chunk, state_name=OTHER STATES, with HTTP 403. The same chunk
# fetched fine standalone earlier that week, so this is not a
# consistently-invalid query — it is the upstream throttling at the
# tail of a long run (~150+ requests across the three series, OTHER
# STATES being the last chunk of the last series). So 403 (and 429,
# if it ever appears) is now retried with backoff in _get_json,
# honouring a Retry-After header when the API sends one. A chunk
# that still 403s after all attempts fails loudly with the chunk
# named — throttling is never an empty chunk, so it is never skipped.
NASS_READ_TIMEOUT_SECONDS = 120
NASS_MAX_ATTEMPTS = 3  # 1 initial attempt + 2 retries
NASS_RETRY_BACKOFF_SECONDS = (10, 30)  # wait before retry 1 / retry 2 (read timeouts)
# Backoff after a 403/429 (throttling): shorter than the timeout
# backoff, because a throttle is "ask again soon", not "the upstream
# is slow assembling a wide response". Worst case added per chunk:
# 5 + 15 = 20 s, and only the failing chunk pays it (a chunk that
# fails after retries aborts the series, all-or-nothing).
NASS_THROTTLE_BACKOFF_SECONDS = (5, 15)  # wait before retry 1 / retry 2 (403/429)
# A Retry-After header is honoured up to this cap: a single throttle
# wait never exceeds the read timeout, so one slow chunk cannot stall
# the warmup run on its own.
NASS_MAX_RETRY_AFTER_SECONDS = 120

# Quick Stats state geography for the chunked NASS fetch: the national
# aggregate plus the 50 states, in the API's own `state_name` values,
# plus "OTHER STATES" (records the API attributes to no single state —
# 32 CORN / 11 SOYBEANS / 32 WHEAT records in 2026, verified live
# 2026-12-04). Quick Stats has no distinct-values endpoint, so the
# enumeration lives here — it is a fixed public list, not data. Chunks
# are disjoint by construction (every record carries exactly one
# state_name), so merging is a plain concatenation in chunk order.
# "US TOTAL" is fetched first so the national rows — the most useful
# slice under the route's `limit` — lead the cached series.
# Coverage check for the first healthy-NASS run: the merged CORN 2026
# count should be ~21,098 (verified 2026-12-04: 21,066 in the 49
# non-empty state chunks + 32 OTHER STATES; the unfiltered get_counts
# total is 21,110, the ~12-record residual is records with no listed
# state_name). A shortfall means a geography is missing from this list
# (e.g. a territory) and must be added here; the check is also
# recorded in the split report.
NASS_CHUNK_STATES: tuple[str, ...] = (
    "US TOTAL",
    "ALABAMA",
    "ALASKA",
    "ARIZONA",
    "ARKANSAS",
    "CALIFORNIA",
    "COLORADO",
    "CONNECTICUT",
    "DELAWARE",
    "FLORIDA",
    "GEORGIA",
    "HAWAII",
    "IDAHO",
    "ILLINOIS",
    "INDIANA",
    "IOWA",
    "KANSAS",
    "KENTUCKY",
    "LOUISIANA",
    "MAINE",
    "MARYLAND",
    "MASSACHUSETTS",
    "MICHIGAN",
    "MINNESOTA",
    "MISSISSIPPI",
    "MISSOURI",
    "MONTANA",
    "NEBRASKA",
    "NEVADA",
    "NEW HAMPSHIRE",
    "NEW JERSEY",
    "NEW MEXICO",
    "NEW YORK",
    "NORTH CAROLINA",
    "NORTH DAKOTA",
    "OHIO",
    "OKLAHOMA",
    "OREGON",
    "OTHER STATES",
    "PENNSYLVANIA",
    "RHODE ISLAND",
    "SOUTH CAROLINA",
    "SOUTH DAKOTA",
    "TENNESSEE",
    "TEXAS",
    "UTAH",
    "VERMONT",
    "VIRGINIA",
    "WASHINGTON",
    "WEST VIRGINIA",
    "WISCONSIN",
    "WYOMING",
)

# Sleep seam for the retry backoff: tests replace this so a
# timeout-then-retry test does not really wait.
_sleep = time.sleep

# Official USDA download locations, configurable per call. These are
# the public ESMIS / usda.gov release files; if USDA moves a file the
# ingest records the failure honestly instead of guessing.
# WASDE is monthly; the current release's txt link is discovered from
# the ESMIS publication page (first wasdeMMYY.txt href) so the
# collector never goes stale on a hard-coded release file. The old
# usda.gov wasde.txt URL is Akamai access-denied from this VM
# (verified 2026-12-15) and no collector ever called it, which is why
# zero WASDE rows were ever ingested.
WASDE_PUBLICATION_URL = (
    "https://esmis.nal.usda.gov/publication/"
    "world-agricultural-supply-and-demand-estimates"
)
WASDE_TXT_URL = WASDE_PUBLICATION_URL
# Crop Progress txt URL is release-specific: this is the Nov 30 2026
# release, verified live 2026-12-06 (HTTP 200, 35,028 bytes — the same
# file the parser was verified against). The canonical
# downloads.usda.gov/esmis/nass-crop-progress/crop-progress.txt does
# NOT resolve from the GitHub runner (DNS failure, verified in branch
# run 47679458271) or from this VM, so it cannot be the warmup source.
# For a new release, take the current release's "- txt" link from
# https://esmis.nal.usda.gov/publication/crop-progress — the 2026
# season's last weekly report is Nov 30, 2026; the first 2027 report
# is due in early April 2027.
CROP_PROGRESS_URL = "https://esmis.nal.usda.gov/sites/default/release-files/796172/prog4826.txt"
# Grain Stocks txt URL is release-specific: this is the Sep 30 2026
# release, verified live 2026-11-19 (HTTP 200, 104,567 bytes).
# For a new quarter, take the current release's "- txt" link from
# https://esmis.nal.usda.gov/publication/grain-stocks
GRAIN_STOCKS_TXT_URL = "https://esmis.nal.usda.gov/sites/default/release-files/796087/grst0926_0.txt"
# Crop Production txt URL is release-specific: this is the Nov 10 2026
# release, verified live 2026-11-19 (HTTP 200, 161,866 bytes).
# For a new month, take the current release's "- txt" link from
# https://esmis.nal.usda.gov/publication/crop-production
CROP_PRODUCTION_TXT_URL = "https://esmis.nal.usda.gov/sites/default/release-files/796144/crop1126.txt"
# CFTC Public Reporting Environment (Socrata, no key): Legacy COT,
# futures only. Callers should request the latest week(s), e.g.
# ?$order=report_date_as_yyyy_mm_dd DESC&$limit=200
COT_LEGACY_API_URL = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"
# Disaggregated COT, futures+options combined (dataset ``kh3c-gbw2``,
# Socrata view "Disaggregated - Combined" — verified live 2026-12-08).
# Same query shape as Legacy; $limit=500 covers the latest week
# (295 markets on 2026-12-01) with spill into the prior week, which
# the parser discards by report date.
COT_DISAGGREGATED_API_URL = "https://publicreporting.cftc.gov/resource/kh3c-gbw2.json"
# USDA AgTransport open-data mirror of FAS Export Sales Reporting
# (Socrata, no key). Per-country rows; callers should request the
# latest week, e.g. ?$order=date DESC&$limit=5000
EXPORT_SALES_API_URL = "https://agtransport.usda.gov/resource/wnn7-29tu.json"
# AMS / FGIS Export Grain Inspection report (wa_gr101, weekly,
# Mondays). Public txt file, no key. Verified live 2026-12-06
# (HTTP 200, 15,877 bytes, week ending Nov 26, 2026): five tables —
# summary by grain, soybeans by port area + country, wheat by class /
# region / port area, grains by region + port area, grains by region
# + country of destination — plus a CORRECTIONS section at the tail
# that must never be parsed as current-week values.
EXPORT_INSPECTIONS_TXT_URL = "https://www.ams.usda.gov/mnreports/wa_gr101.txt"

REPORT_TYPES = ("wasde", "crop_progress", "grain_stocks", "export_sales", "crop_production", "commitments_of_traders", "export_inspections")


class ResearchKeyRequired(RuntimeError):
    """A key-gated collector was called without its API key configured."""


class ResearchUpstreamError(RuntimeError):
    """The upstream source failed, rate-limited, or returned bad data."""


@dataclass(frozen=True)
class ResearchStatus:
    nass_configured: bool
    fas_configured: bool
    wasde_file_url: str
    crop_progress_file_url: str


def research_status() -> ResearchStatus:
    return ResearchStatus(
        nass_configured=bool(settings.nass_api_key.strip()),
        fas_configured=bool(settings.fas_data_gov_api_key.strip()),
        wasde_file_url=WASDE_TXT_URL,
        crop_progress_file_url=CROP_PROGRESS_URL,
    )


def _headers() -> dict[str, str]:
    return {"User-Agent": settings.research_user_agent, "Accept": "application/json, text/plain"}


def _retry_after_seconds(response: object) -> float | None:
    """Parse a response's Retry-After header into seconds, or None.

    Accepts the delay-seconds form ("5") and the HTTP-date form
    ("Wed, 21 Oct 2026 07:28:00 GMT"). Unparseable, negative, or
    absent headers return None (the caller falls back to the
    scheduled throttle backoff). Capped at
    ``NASS_MAX_RETRY_AFTER_SECONDS`` so one header cannot stall a
    warmup run on its own. Tolerant of response objects without a
    ``headers`` attribute (test fakes).
    """
    headers = getattr(response, "headers", None) or {}
    raw = headers.get("Retry-After")
    if raw is None:
        return None
    raw = str(raw).strip()
    try:
        seconds = float(raw)
    except ValueError:
        try:
            when = email.utils.parsedate_to_datetime(raw)
        except (TypeError, ValueError):
            return None
        if when is None:
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        seconds = (when - datetime.now(timezone.utc)).total_seconds()
    if seconds < 0:
        return None
    return min(seconds, NASS_MAX_RETRY_AFTER_SECONDS)


def _get_json(url: str, *, params: dict[str, str]) -> dict:
    """GET a NASS Quick Stats URL and return the decoded JSON payload.

    Only used by :func:`fetch_nass_quick_stats` — the FAS fetchers
    below use their own ``requests.get`` calls and the shared 30 s
    timeout, so this retry behaviour is NASS-scoped by construction.
    Retries ``requests.Timeout`` (connect/read) up to
    ``NASS_MAX_ATTEMPTS`` with ``NASS_RETRY_BACKOFF_SECONDS`` between
    attempts, and retries HTTP 403 / 429 (throttling) up to the same
    attempt budget with ``NASS_THROTTLE_BACKOFF_SECONDS`` between
    attempts, honouring a Retry-After header when the API sends one
    (see :func:`_retry_after_seconds`). Any other transport error, or
    a >=400 response that is not 403/429 (notably HTTP 400, which
    :func:`fetch_nass_quick_stats` arbitrates with get_counts),
    fails immediately, exactly as before. A 403/429 that persists
    through all attempts raises with the attempt count, so the caller
    can name the chunk — throttling is never an empty chunk, so it is
    never silently skipped. Callers are the warmup job and the
    on-demand research routes (both cached via ``get_or_fetch``, so a
    warmed row never reaches the upstream at all).
    """
    last_timeout: requests.Timeout | None = None
    for attempt in range(1, NASS_MAX_ATTEMPTS + 1):
        try:
            response = requests.get(
                url,
                params=params,
                headers=_headers(),
                timeout=NASS_READ_TIMEOUT_SECONDS,
            )
        except requests.Timeout as exc:
            # Timeout subclasses RequestException, so this handler
            # must come first; anything else is not retried.
            last_timeout = exc
            if attempt < NASS_MAX_ATTEMPTS:
                _sleep(NASS_RETRY_BACKOFF_SECONDS[attempt - 1])
                continue
            raise ResearchUpstreamError(f"Request to {url} failed: {exc}") from exc
        except requests.RequestException as exc:
            raise ResearchUpstreamError(f"Request to {url} failed: {exc}") from exc
        if response.status_code in (403, 429):
            # Throttled, not rejected: Quick Stats 403s the tail of a
            # long run (verified live 2026-12-05 — WHEAT OTHER STATES,
            # the ~156th request of the warmup, 403'd, then the same
            # chunk fetched fine standalone). Retry with backoff;
            # Retry-After wins over the scheduled wait when present.
            if attempt < NASS_MAX_ATTEMPTS:
                wait = _retry_after_seconds(response)
                if wait is None:
                    wait = NASS_THROTTLE_BACKOFF_SECONDS[attempt - 1]
                _sleep(wait)
                continue
            raise ResearchUpstreamError(
                f"Upstream {url} returned HTTP {response.status_code} "
                f"after {NASS_MAX_ATTEMPTS} attempts."
            )
        if response.status_code >= 400:
            raise ResearchUpstreamError(f"Upstream {url} returned HTTP {response.status_code}.")
        try:
            return response.json()
        except ValueError as exc:
            raise ResearchUpstreamError(f"Upstream {url} did not return JSON.") from exc
    # Unreachable: the loop either returns or raises on its last pass.
    raise ResearchUpstreamError(
        f"Request to {url} failed: {last_timeout}"
    )  # pragma: no cover


def _nass_chunk_count(
    *,
    commodity: str,
    year: int,
    state_name: str,
    key: str,
    agg_level_desc: str | None = None,
) -> int:
    """Return the Quick Stats record count for one chunk's filters.

    Uses the ``/get_counts/`` endpoint with exactly the filters the
    chunk fetch uses (commodity_desc, year, state_name, plus
    agg_level_desc when the chunk is level-scoped, e.g. the county
    fetch). Unlike ``/api_GET/``, it answers 200 with ``{"count": 0}``
    for a query matching zero records, so it is the cheap arbiter of
    whether a chunk's HTTP 400 means "empty" or "real problem". Same
    timeout and retry behaviour as the chunk fetch (via
    :func:`_get_json`).

    Do NOT add a statisticcat_desc filter here: get_counts answers 0
    for statisticcat_desc=AREA PLANTED even when api_GET returns
    those rows (verified live 2026-12-09 — CORN 2025 AREA PLANTED
    counts 0 at every level while api_GET returns 37 IOWA state rows
    alone), so a statistic filter would mis-arbitrate every chunk as
    empty. Only commodity / year / state / agg_level filters are
    trusted here.
    """
    params: dict[str, str] = {
        "key": key,
        "format": "JSON",
        "commodity_desc": commodity,
        "year": str(year),
        "state_name": state_name,
    }
    if agg_level_desc is not None:
        params["agg_level_desc"] = agg_level_desc
    payload = _get_json(
        f"{NASS_BASE_URL}/get_counts/",
        params=params,
    )
    count = payload.get("count")
    if isinstance(count, str):
        try:
            count = int(count)
        except ValueError:
            count = None
    if not isinstance(count, int) or isinstance(count, bool):
        raise ResearchUpstreamError(
            "NASS Quick Stats get_counts returned an unexpected payload."
        )
    return count


def fetch_nass_quick_stats(
    *,
    commodity: str,
    year: int,
    api_key: str | None = None,
) -> list[dict[str, object]]:
    """Fetch NASS Quick Stats records for one commodity/year.

    Raises ResearchKeyRequired when no key is configured. Returns the
    raw ``data`` records from Quick Stats (up to 50,000 per request).

    Chunked by state: 52 requests (the national aggregate + the 50
    states + "OTHER STATES", ``NASS_CHUNK_STATES``), merged in chunk
    order. Why: the single commodity/year request is ~20,778 records
    for CORN 2026 and the upstream takes >120 s to assemble it — the
    warmup failed all three NASS series on read timeout in every run
    from 2026-11-28 through 2026-11-29 even at 120 s with retries, and
    standalone probes outside the app timed out the same way
    (including a USDA 504), so the fix is smaller asks, not a longer
    timeout. A chunk is 1–2 orders of magnitude smaller than the whole
    series, so each request assembles in seconds when the upstream is
    healthy. The 120 s timeout and 3-attempt retry still apply per
    chunk. A chunk failing after retries fails the whole fetch
    (all-or-nothing, as before) — a partial series must never be
    cached as complete. The one exception is a chunk Quick Stats
    rejects with HTTP 400 because it matches zero records (verified
    live 2026-12-04: ALASKA CORN 2026 400s while get_counts says 0):
    the chunk is verified with get_counts using the same filters and,
    only when the count is 0, skipped as empty. A 400 with count > 0
    still fails the fetch — that 400 is a real problem, not an empty
    state. The empty-state list is deliberately NOT hardcoded:
    emptiness varies by commodity and year.
    Signature and return type are unchanged, so the warmup job, the
    research routes and the ``{COMMODITY}/{year}`` cache keys are
    untouched: the split is internal to this fetcher.
    """
    key = (api_key if api_key is not None else settings.nass_api_key).strip()
    if not key:
        raise ResearchKeyRequired(
            "NASS Quick Stats needs a free API key (NASS_API_KEY). "
            "Get one at https://quickstats.nass.usda.gov/api — no key is stored in git."
        )
    records: list[dict[str, object]] = []
    for state_name in NASS_CHUNK_STATES:
        try:
            payload = _get_json(
                f"{NASS_BASE_URL}/api_GET/",
                params={
                    "key": key,
                    "format": "JSON",
                    "commodity_desc": commodity,
                    "year": str(year),
                    "state_name": state_name,
                },
            )
        except ResearchUpstreamError as exc:
            if "HTTP 400" not in str(exc):
                # Every non-400 failure names the chunk it came from
                # (the request itself carries no query string), so the
                # next failure is diagnosable from the warmup log.
                raise ResearchUpstreamError(
                    f"NASS Quick Stats chunk state_name={state_name} failed: {exc}"
                ) from exc
            # Quick Stats 400s any query matching zero records. Verify
            # cheaply with get_counts on the same filters: count 0
            # means the chunk is genuinely empty and is skipped; count
            # > 0 means the 400 is a real problem and fails the fetch.
            # A get_counts failure of its own (e.g. a 403 that
            # survives its retries) is named with the chunk too — the
            # probe carries no query string, so without this the next
            # failure would be undiagnosable from the warmup log.
            try:
                count = _nass_chunk_count(
                    commodity=commodity, year=year, state_name=state_name, key=key
                )
            except ResearchUpstreamError as count_exc:
                raise ResearchUpstreamError(
                    f"NASS Quick Stats chunk state_name={state_name} failed: {count_exc}"
                ) from count_exc
            if count > 0:
                raise ResearchUpstreamError(
                    f"NASS Quick Stats returned HTTP 400 for {commodity} {year} "
                    f"state_name={state_name} but get_counts reports {count} "
                    "records — the 400 is not an empty chunk."
                ) from exc
            continue
        chunk = payload.get("data")
        if not isinstance(chunk, list):
            raise ResearchUpstreamError("NASS Quick Stats returned an unexpected payload.")
        records.extend(chunk)
    return records


def fetch_nass_county_quick_stats(
    *,
    commodity: str,
    year: int,
    state_name: str,
    api_key: str | None = None,
) -> list[dict[str, object]]:
    """Fetch NASS Quick Stats county rows for one commodity/year/state.

    Raises ResearchKeyRequired when no key is configured. Returns the
    raw ``data`` records from Quick Stats. Exactly one request
    (``agg_level_desc=COUNTY`` + ``state_name``), so this is the
    on-demand path the county pages use: county rows for every county
    x 7 commodities are far too many to warm, but one state x one
    commodity is a few hundred rows (CORN IOWA 2025: 410) and
    assembles in seconds.

    County rows lag the state figures by about a year — verified live
    2026-12-09: CORN 2026 county is 0 rows (api_GET 400s, get_counts
    0; SOYBEANS / WHEAT 2026 county likewise 0), while 2025 county
    rows exist for all 7 commodities (CORN 5,520 / SOYBEANS 4,416 /
    WHEAT 3,524 / BARLEY 312 / OATS 980 / SORGHUM 336 / RICE 188).
    A year with no county rows yet is therefore an empty result, not
    an error: an HTTP 400 is arbitrated with get_counts on the same
    filters (agg_level_desc=COUNTY, no statistic filter — see
    :func:`_nass_chunk_count`) and returns ``[]`` only when the count
    is 0; a 400 with count > 0 still fails the fetch.
    """
    key = (api_key if api_key is not None else settings.nass_api_key).strip()
    if not key:
        raise ResearchKeyRequired(
            "NASS Quick Stats needs a free API key (NASS_API_KEY). "
            "Get one at https://quickstats.nass.usda.gov/api — no key is stored in git."
        )
    try:
        payload = _get_json(
            f"{NASS_BASE_URL}/api_GET/",
            params={
                "key": key,
                "format": "JSON",
                "commodity_desc": commodity,
                "year": str(year),
                "state_name": state_name,
                "agg_level_desc": "COUNTY",
            },
        )
    except ResearchUpstreamError as exc:
        if "HTTP 400" not in str(exc):
            raise ResearchUpstreamError(
                f"NASS Quick Stats county state_name={state_name} failed: {exc}"
            ) from exc
        count = _nass_chunk_count(
            commodity=commodity,
            year=year,
            state_name=state_name,
            key=key,
            agg_level_desc="COUNTY",
        )
        if count > 0:
            raise ResearchUpstreamError(
                f"NASS Quick Stats returned HTTP 400 for {commodity} {year} "
                f"county state_name={state_name} but get_counts reports {count} "
                "records — the 400 is not an empty chunk."
            ) from exc
        return []
    chunk = payload.get("data")
    if not isinstance(chunk, list):
        raise ResearchUpstreamError("NASS Quick Stats returned an unexpected payload.")
    return chunk


def parse_nass_records(records: list[dict[str, object]]) -> list[dict[str, object]]:
    """Normalise Quick Stats records to the fields the dashboard needs.

    ``short_desc`` is carried (not just the statistic category) so
    downstream filters can tell wheat / rice classes apart
    ("WHEAT, WINTER - ACRES PLANTED" vs "WHEAT - ACRES PLANTED")
    and can separate true acreage rows from same-category percent
    rows — see :func:`filter_nass_acreage_records`.
    """
    output: list[dict[str, object]] = []
    for record in records:
        output.append(
            {
                "commodity": record.get("commodity_desc"),
                "statistic": record.get("statisticcat_desc"),
                "short_desc": record.get("short_desc"),
                "year": record.get("year"),
                "state": record.get("state_name"),
                "county": record.get("county_name"),
                "value": record.get("Value"),
                "unit": record.get("unit_desc"),
                "source": "USDA NASS Quick Stats",
            }
        )
    return output


# The seven grains the research pages serve (warmup's NASS_COMMODITIES
# is the same list; keep them in sync).
NASS_COMMODITIES: tuple[str, ...] = ("CORN", "SOYBEANS", "WHEAT", "BARLEY", "OATS", "SORGHUM", "RICE")

# NASS acreage records (verified live 2026-12-08/09 against Quick
# Stats, year 2026): statisticcat_desc AREA PLANTED / AREA HARVESTED
# also covers biotech-% and size-group-% rows, so the acreage filter
# keys on short_desc — every true acreage row is
# "{...} - ACRES PLANTED" / "{...} - ACRES HARVESTED" with unit
# ACRES (CORN 246 planted + 237 harvested, SOYBEANS 156 + 180,
# WHEAT 301 + 348 incl. winter / spring / durum classes, BARLEY
# 96 + 83, OATS 80 + 80, SORGHUM 36 + 42, RICE 115 + 138 incl.
# long / medium / short grain classes — 2,138 rows in all). No
# county-level acreage rows exist for 2026: STATE + NATIONAL counts
# sum to the unfiltered total for every commodity, so the dataset is
# national + state rows. County acreage lives on its own path instead
# (see fetch_nass_county_quick_stats / filter_nass_county_acreage_records):
# county rows lag the state figures by about a year — 2026 county is
# 0 rows for every commodity, 2025 county rows exist for all 7
# (CORN 2,670 acreage rows across 1,259 counties, SOYBEANS 2,208 /
# 1,101, WHEAT 1,762 / 829, BARLEY 156 / 78, OATS 490 / 245,
# SORGHUM 168 / 84, RICE 94 / 47 — 7,548 in all, verified live
# 2026-12-09). A row whose short_desc ends in one of these
# suffixes is planted / harvested acres, whatever its class.
NASS_ACREAGE_PLANTED_SUFFIX = "ACRES PLANTED"
NASS_ACREAGE_HARVESTED_SUFFIX = "ACRES HARVESTED"


def filter_nass_acreage_records(records: list[dict[str, object]]) -> list[dict[str, object]]:
    """Keep only planted / harvested acreage rows from parsed NASS records.

    Takes the output of :func:`parse_nass_records` (the same rows the
    ``nass_series`` warmup caches) and returns the acreage subset,
    each row with a ``measure`` of ``"planted"`` or ``"harvested"``.
    The ``short_desc`` match is what excludes the biotech-% /
    size-group-% rows that share statisticcat_desc AREA PLANTED with
    the true acres rows. Records from a ``nass_series`` row cached
    before ``short_desc`` was carried fall back to the statistic +
    unit check, which selects the same rows (verified live: every
    "ACRES PLANTED / HARVESTED" short_desc carries unit ACRES, and
    every AREA PLANTED / HARVESTED row with unit ACRES carries such
    a short_desc).
    """
    output: list[dict[str, object]] = []
    for record in records:
        short_desc = str(record.get("short_desc") or "")
        measure: str | None = None
        if short_desc.endswith(NASS_ACREAGE_PLANTED_SUFFIX):
            measure = "planted"
        elif short_desc.endswith(NASS_ACREAGE_HARVESTED_SUFFIX):
            measure = "harvested"
        elif not short_desc:
            # Pre-short_desc cache rows: statistic + unit is the
            # equivalent selector (see the module note above).
            statistic = str(record.get("statistic") or "")
            if statistic == "AREA PLANTED" and record.get("unit") == "ACRES":
                measure = "planted"
            elif statistic == "AREA HARVESTED" and record.get("unit") == "ACRES":
                measure = "harvested"
        if measure is None:
            continue
        output.append({**record, "measure": measure})
    return output


def filter_nass_county_acreage_records(
    records: list[dict[str, object]], state: str
) -> list[dict[str, object]]:
    """Keep only county-level planted / harvested acreage rows.

    Takes the output of :func:`parse_nass_records` and returns the
    acreage subset (via :func:`filter_nass_acreage_records`) whose
    ``county`` is set — state rows carry ``county_name: ""`` and
    national rows likewise, so an empty / blank county means "not a
    county row" — and whose ``state`` matches the requested state
    (case-insensitive). Rows are sorted by county, then planted
    before harvested, so the county table reads top to bottom.

    The filter does not dedup: values are shown as published, never
    summed across classes (harvested includes grain + silage splits,
    e.g. 180 CORN silage rows in 2025, which must not be added to
    the grain figure). In the verified 2025 data each (county, class)
    appears exactly once — unlike the state rows, which carry several
    survey vintages per state — but the filter makes no assumption
    about that.
    """
    wanted = state.strip().lower()
    rows = [
        record
        for record in filter_nass_acreage_records(records)
        if str(record.get("county") or "").strip()
        and str(record.get("state") or "").strip().lower() == wanted
    ]
    return sorted(
        rows,
        key=lambda row: (
            str(row.get("county") or ""),
            0 if row.get("measure") == "planted" else 1,
            str(row.get("short_desc") or ""),
        ),
    )


def fetch_fas_psd(
    *,
    commodity_code: str,
    api_key: str | None = None,
) -> list[dict[str, object]]:
    """Fetch the FAS PSD commodity catalogue (metadata, not PSD data).

    Key-gated via a free data.gov key (FAS_DATA_GOV_API_KEY, header
    ``X-Api-Key``). Raises ResearchKeyRequired when unconfigured.

    Despite the historical name, this returns the 63-row commodity
    list from ``/api/psd/commodities/`` — the server ignores the
    ``commodityCode`` query param and returns every commodity
    (verified live 2026-11-19/20), so the requested code is filtered
    client-side below. For actual Production, Supply & Distribution
    numbers use :func:`fetch_fas_psd_world`.
    """
    key = (api_key if api_key is not None else settings.fas_data_gov_api_key).strip()
    if not key:
        raise ResearchKeyRequired(
            "FAS PSD needs a free data.gov API key (FAS_DATA_GOV_API_KEY). "
            "Get one at https://api.data.gov/signup/ — no key is stored in git."
        )
    try:
        # Trailing slash is required: without it the FAS server returns
        # HTTP 500 (verified live 2026-11-19 with a real key, while the
        # slashed URL returns 200). Do not "clean up" the slash.
        response = requests.get(
            f"{FAS_PSD_BASE_URL}/commodities/",
            params={"commodityCode": commodity_code},
            headers={**_headers(), "X-Api-Key": key},
            timeout=settings.research_http_timeout_seconds,
        )
    except requests.RequestException as exc:
        raise ResearchUpstreamError(f"Request to FAS PSD failed: {exc}") from exc
    if response.status_code == 429:
        raise ResearchUpstreamError("Rate limited (429) by FAS PSD; back off and retry later.")
    if response.status_code >= 400:
        raise ResearchUpstreamError(f"FAS PSD returned HTTP {response.status_code}.")
    try:
        payload = response.json()
    except ValueError as exc:
        raise ResearchUpstreamError("FAS PSD did not return JSON.") from exc
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        rows = [payload]
    else:
        raise ResearchUpstreamError("FAS PSD returned an unexpected payload.")
    # The server ignores the commodityCode param (see docstring), so
    # honour the caller's filter here. Rows without a commodityCode
    # are kept — dropping them would hide an upstream shape change.
    return [
        row
        for row in rows
        if not isinstance(row, dict)
        or row.get("commodityCode") in (None, commodity_code)
    ]


def _fas_psd_get_json(path: str, *, api_key: str | None) -> object:
    """GET one FAS PSD path and return the decoded JSON payload.

    Shared by the world-data and metadata fetchers below. Same key
    handling and error behaviour as :func:`fetch_fas_psd`.
    """
    key = (api_key if api_key is not None else settings.fas_data_gov_api_key).strip()
    if not key:
        raise ResearchKeyRequired(
            "FAS PSD needs a free data.gov API key (FAS_DATA_GOV_API_KEY). "
            "Get one at https://api.data.gov/signup/ — no key is stored in git."
        )
    try:
        response = requests.get(
            f"{FAS_PSD_BASE_URL}{path}",
            headers={**_headers(), "X-Api-Key": key},
            timeout=settings.research_http_timeout_seconds,
        )
    except requests.RequestException as exc:
        raise ResearchUpstreamError(f"Request to FAS PSD failed: {exc}") from exc
    if response.status_code == 429:
        raise ResearchUpstreamError("Rate limited (429) by FAS PSD; back off and retry later.")
    if response.status_code >= 400:
        raise ResearchUpstreamError(f"FAS PSD returned HTTP {response.status_code}.")
    try:
        return response.json()
    except ValueError as exc:
        raise ResearchUpstreamError("FAS PSD did not return JSON.") from exc


def _fas_psd_rows(payload: object, *, what: str) -> list[dict[str, object]]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        return [payload]
    raise ResearchUpstreamError(f"FAS PSD {what} returned an unexpected payload.")


def fetch_fas_psd_world(
    *,
    commodity_code: str,
    market_year: int,
    api_key: str | None = None,
) -> list[dict[str, object]]:
    """Fetch world PSD rows for one commodity + marketing year.

    Verified live 2026-11-20: the live shape is path segments —
    ``GET /api/psd/commodity/{code}/world/year/{marketYear}`` (corn
    0440000, year 2026 → 200, 15 rows). The legacy
    ``/api/psd/worldData`` route is dead (404 in every form tried).
    Rows are coded: ``attributeId`` / ``unitId`` need the lookups from
    :func:`fetch_fas_psd_attribute_names` / :func:`fetch_fas_psd_unit_names`;
    decode with :func:`parse_fas_psd_rows`. World rows carry
    ``countryCode == "00"``.
    """
    payload = _fas_psd_get_json(
        f"/commodity/{commodity_code}/world/year/{market_year}", api_key=api_key
    )
    return _fas_psd_rows(payload, what="world data")


def fetch_fas_psd_country(
    *,
    commodity_code: str,
    country_code: str = "all",
    market_year: int,
    api_key: str | None = None,
) -> list[dict[str, object]]:
    """Fetch per-country PSD rows for one commodity + marketing year.

    Verified live 2026-12-06: ``GET /api/psd/commodity/{code}/
    country/{CC|all}/year/{marketYear}`` — corn 0440000, year 2026,
    country=all → 200, 1,875 rows across 125 country codes; country=BR
    → 200, 15 rows (the same attribute set as the world table, one
    row per attribute, with ``countryCode`` set). This is the
    GrainStats-depth fill for WASDE: the FAS PSD balance sheet is the
    same underlying data as the WASDE country tables, and this
    endpoint is cleaner than parsing the WASDE txt, so the WASDE txt
    parser stays US-ending-stocks-only. Rows are coded the same way
    as world rows; decode with :func:`parse_fas_psd_rows` and pass
    ``country_names`` from :func:`fetch_fas_psd_country_names` to
    label the country codes.
    """
    # Country codes are uppercase two-letter codes (BR); the "all"
    # sentinel is lowercase, as verified live (country=ALL is
    # untested against the upstream — do not uppercase it).
    path_code = "all" if country_code.lower() == "all" else country_code.upper()
    payload = _fas_psd_get_json(
        f"/commodity/{commodity_code}/country/{path_code}/year/{market_year}",
        api_key=api_key,
    )
    return _fas_psd_rows(payload, what="country data")


def fetch_fas_psd_country_names(*, api_key: str | None = None) -> dict[str, str]:
    """Map PSD ``countryCode`` → country name (251 rows, live-verified 2026-12-06).

    Codes are two-letter FIPS-style codes (``BR`` = Brazil); the
    world aggregate code ``00`` is not in this table.
    """
    rows = _fas_psd_rows(
        _fas_psd_get_json("/countries/", api_key=api_key),
        what="countries",
    )
    return {
        str(row["countryCode"]): str(row["countryName"])
        for row in rows
        if isinstance(row, dict)
        and row.get("countryCode") is not None
        and row.get("countryName") is not None
    }


def fetch_fas_psd_attribute_names(*, api_key: str | None = None) -> dict[int, str]:
    """Map PSD ``attributeId`` → attribute name (85 rows, live-verified).

    Never hardcode attribute ids from third-party docs — they do not
    match the live API (live: 20 = Beginning Stocks, 28 = Production,
    176 = Ending Stocks). Fetch this table and join at runtime.
    """
    rows = _fas_psd_rows(
        _fas_psd_get_json("/commodityAttributes/", api_key=api_key),
        what="commodity attributes",
    )
    return {
        int(row["attributeId"]): str(row["attributeName"])
        for row in rows
        if isinstance(row, dict) and row.get("attributeId") is not None
    }


def fetch_fas_psd_unit_names(*, api_key: str | None = None) -> dict[int, str]:
    """Map PSD ``unitId`` → unit description (42 rows, live-verified)."""
    rows = _fas_psd_rows(
        _fas_psd_get_json("/unitsOfMeasure/", api_key=api_key),
        what="units of measure",
    )
    return {
        int(row["unitId"]): str(row["unitDescription"])
        for row in rows
        if isinstance(row, dict) and row.get("unitId") is not None
    }


def parse_fas_psd_rows(
    rows: list[dict[str, object]],
    *,
    attribute_names: dict[int, str],
    unit_names: dict[int, str],
    country_names: dict[str, str] | None = None,
) -> list[dict[str, object]]:
    """Decode coded PSD rows into labelled rows (cf. parse_nass_records).

    Unknown ids fall back to ``attribute <id>`` / ``unit <id>`` rather
    than dropping the row, so an upstream table change stays visible.
    When ``country_names`` is given (per-country rows), each row also
    gains a human-readable ``country`` label; unknown codes fall back
    to the code itself.
    """
    output: list[dict[str, object]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        attribute_id = row.get("attributeId")
        unit_id = row.get("unitId")
        country_code = row.get("countryCode")
        decoded: dict[str, object] = {
            "commodity": row.get("commodityCode"),
            "metric": attribute_names.get(attribute_id, f"attribute {attribute_id}"),
            "value": row.get("value"),
            "unit": unit_names.get(unit_id, f"unit {unit_id}"),
            "market_year": row.get("marketYear"),
            "month": row.get("month"),
            "country_code": country_code,
            "source": "USDA FAS PSD",
        }
        if country_names is not None:
            code = str(country_code) if country_code is not None else ""
            decoded["country"] = country_names.get(code, code)
        output.append(decoded)
    return output


def fetch_public_file_text(url: str) -> str:
    """Download a public official report file (WASDE / Crop Progress / Grain Stocks)."""
    try:
        response = requests.get(
            url, headers=_headers(), timeout=settings.research_http_timeout_seconds
        )
    except requests.RequestException as exc:
        raise ResearchUpstreamError(f"Download of {url} failed: {exc}") from exc
    if response.status_code == 429:
        raise ResearchUpstreamError(f"Rate limited (429) by {url}; back off and retry later.")
    if response.status_code >= 400:
        raise ResearchUpstreamError(f"Download of {url} returned HTTP {response.status_code}.")
    return response.text


# U.S. WASDE balance-sheet sections (verified against the Dec 10 2026
# release, ESMIS wasde1226.txt). Each section prints four columns —
# two prior marketing years, then previous-month and current-month
# projections — so the current ending-stocks value is the LAST number
# on the "Ending Stocks" line and the previous month's is second-last.
# The old parser expected a bare "U.S. Corn Supply and Use" heading
# and a single-value "Ending stocks N" line; neither exists in the
# real file, so it returned zero rows on every real release.
_WASDE_SECTIONS: tuple[tuple[str, str | None, str], ...] = (
    (r"U\.S\. Wheat Supply and Use", "Wheat", "million bushels"),
    # Feed-grain aggregate (million metric tons) prints first; only
    # the CORN subsection below it is corn in million bushels.
    (r"U\.S\. Feed Grain and Corn Supply and Use", None, "million bushels"),
    (r"U\.S\. Corn Supply and Use", "Corn", "million bushels"),
    (r"U\.S\. Soybeans(?: and Products)? Supply and Use", "Soybeans", "million bushels"),
    (r"U\.S\. Rice Supply and Use", "Rice", "million hundredweight"),
    (r"U\.S\. Cotton Supply and Use", "Cotton", "million 480-lb bales"),
)
# All-caps subsection lines inside a section: these set (or clear)
# which commodity the next "Ending Stocks" line belongs to, so the
# feed-grain aggregate, soybean meal/oil and rice-by-grain tables are
# never mislabelled as the headline commodity.
_WASDE_SUBSECTIONS: dict[str, str | None] = {
    "CORN": "Corn",
    "SOYBEANS": "Soybeans",
    "TOTAL RICE": "Rice",
    "FEED GRAINS": None,
    "SOYBEAN MEAL": None,
    "SOYBEAN OIL": None,
    "LONG GRAIN RICE": None,
    "MEDIUM & SHORT GRAIN RICE": None,
}
_WASDE_UNITS = {
    "Wheat": "million bushels",
    "Corn": "million bushels",
    "Soybeans": "million bushels",
    "Rice": "million hundredweight",
    "Cotton": "million 480-lb bales",
}


def parse_wasde_text(text: str) -> list[dict[str, object]]:
    """Extract current-month U.S. ending stocks per commodity.

    Only values actually present in the text are returned: the last
    column of each headline commodity's "Ending Stocks" line (the
    current month's projection), with the previous month's projection
    kept alongside when the four-column layout provides it. First
    occurrence per commodity wins; later tables (by class, by grain,
    world) never overwrite the headline figure.
    """
    output: list[dict[str, object]] = []
    seen: set[str] = set()
    current: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        section = next(
            (name for pattern, name, _unit in _WASDE_SECTIONS if re.match(pattern, line)),
            ...,
        )
        if section is not ...:
            current = section  # type: ignore[assignment]
            continue
        if re.match(r"(U\.S\.|World)\b.*Supply and Use", line):
            current = None
            continue
        if line in _WASDE_SUBSECTIONS:
            current = _WASDE_SUBSECTIONS[line]
            continue
        if current is None or current in seen:
            continue
        match = re.match(r"Ending [Ss]tocks\s+([\d,]+\.?\d*(?:\s+[\d,]+\.?\d*)*)\s*$", line)
        if not match:
            continue
        values = [v.replace(",", "") for v in match.group(1).split()]
        row: dict[str, object] = {
            "commodity": current,
            "metric": "ending_stocks",
            "value": values[-1],
            "unit": _WASDE_UNITS[current],
            "source": "USDA WASDE",
        }
        if len(values) == 4:
            row["value_previous_month"] = values[-2]
        output.append(row)
        seen.add(current)
    return output


def wasde_report_month(text: str) -> str | None:
    """The release month printed in the page headers, e.g. 'December 2026'."""
    match = re.search(
        r"WASDE\s*-\s*\d+\s*-\s*\d+\s+"
        r"(January|February|March|April|May|June|July|August|September|"
        r"October|November|December)\s+(\d{4})",
        text,
    )
    return f"{match.group(1)} {match.group(2)}" if match else None


def fetch_wasde_latest() -> dict[str, object]:
    """Fetch + parse the latest WASDE release (public file, no key).

    Discovers the current release's txt file from the ESMIS
    publication page instead of hard-coding a release URL, so the
    monthly rollover needs no code change. Raises rather than
    returning empty rows: an empty parse means the format moved and
    must never be cached or shown as data.
    """
    page = fetch_public_file_text(WASDE_PUBLICATION_URL)
    link = re.search(r'href="(/sites/default/release-files/\d+/wasde\d{4}\.txt)"', page)
    if not link:
        raise ResearchUpstreamError(
            "No WASDE txt release link found on the ESMIS publication page."
        )
    url = f"https://esmis.nal.usda.gov{link.group(1)}"
    text = fetch_public_file_text(url)
    rows = parse_wasde_text(text)
    if not rows:
        raise ResearchUpstreamError(
            f"WASDE file {url} parsed to zero ending-stocks rows; format may have moved."
        )
    return {"rows": rows, "report_month": wasde_report_month(text), "source_url": url}


# Crop Progress tables (verified against the Nov 30 2026 release,
# ESMIS prog4826.txt — the last weekly report of the 2026 season).
# The file is a set of fixed-width tables, not the "Corn harvested 88"
# national lines the old parser looked for (that format appears
# nowhere in the real file — the old parser returned 0 rows on it).
# Table shapes, all with a state label ending in dots + ":" and a
# published aggregate row ("18 States", "48 States"):
# - Progress: "{Commodity} {Stage} - Selected States", 4 columns
#   (same week last year, previous week, current week, 5-year
#   average), unit percent. Stage is the last word of the heading,
#   except the multi-word stages below.
# - Condition: "{Commodity} Condition - Selected States: Week Ending
#   {Month D, YYYY}", 5 columns (Very poor / Poor / Fair / Good /
#   Excellent), unit percent, plus "Previous week" / "Previous year"
#   comparison rows. "-" means zero, per the file's own footnote.
# - Moisture: "Topsoil/Subsoil Moisture Condition - Selected States:
#   Week Ending" with the date on the NEXT line, 4 columns (Very
#   short / Short / Adequate / Surplus), 48 states + aggregate +
#   comparison rows.
# - Days Suitable for Fieldwork: 3 columns (same week last year,
#   previous week, current week), unit days; "(NA)" means the value
#   is not available and is omitted, never zero-filled.
_CROP_PROGRESS_MULTIWORD_STAGES = ("setting pods", "dropping leaves")
_CROP_PROGRESS_CONDITION_FIELDS = ("very_poor", "poor", "fair", "good", "excellent")
_CROP_PROGRESS_MOISTURE_FIELDS = ("very_short", "short", "adequate", "surplus")


def _crop_progress_date(text: str) -> str | None:
    """Parse "Month D, YYYY" into an ISO date, or None."""
    try:
        return datetime.strptime(text.strip(), "%B %d, %Y").date().isoformat()
    except ValueError:
        return None


def _crop_progress_cells(rest: str) -> list[str | None]:
    """Split a table row's value area into cells.

    "-" is zero (the file's own footnote); "(NA)" is genuinely
    unavailable and comes back as None so callers never zero-fill it.
    Anything else is kept as-is for the caller to validate.
    """
    cells: list[str | None] = []
    for token in rest.split():
        if token == "-":
            cells.append("0")
        elif token == "(NA)":
            cells.append(None)
        else:
            cells.append(token)
    return cells


def parse_crop_progress_text(text: str) -> list[dict[str, object]]:
    """Parse the NASS Crop Progress weekly tables, state by state.

    Returns one row per (commodity, stage/metric, state) with the
    current-week value plus the comparison columns the file prints
    (previous week, same week last year, 5-year average for progress;
    the five condition ratings for conditions; the four moisture
    ratings for moisture). The week-ending date comes from each
    table's own header — the date columns of the progress / days
    headers, or the "Week Ending ..." heading of the condition /
    moisture tables. Only values actually in the file are returned;
    a row with the wrong number of cells is skipped, never
    positionally guessed.
    """
    lines = text.splitlines()
    output: list[dict[str, object]] = []

    # The active table, set by its heading line and cleared by the
    # next heading (or the end of the file).
    table: dict[str, object] | None = None

    def emit(state: str, cells: list[str | None], week_ending: str | None) -> None:
        if table is None:
            return
        kind = table["kind"]
        base: dict[str, object] = {
            "commodity": table["commodity"],
            "metric": table["metric"],
            "state": state,
            "unit": table["unit"],
            "source": "USDA NASS Crop Progress",
        }
        if week_ending is not None:
            base["week_ending"] = week_ending
        if kind == "progress":
            if len(cells) != 4:
                return
            last_year, previous_week, current, average = cells
            if current is not None:
                base["value"] = current
            if previous_week is not None:
                base["value_previous_week"] = previous_week
            if last_year is not None:
                base["value_last_year"] = last_year
            if average is not None:
                base["value_average_5yr"] = average
            if "value" not in base:
                return
        elif kind == "days":
            if len(cells) != 3:
                return
            last_year, previous_week, current = cells
            if current is not None:
                base["value"] = current
            if previous_week is not None:
                base["value_previous_week"] = previous_week
            if last_year is not None:
                base["value_last_year"] = last_year
            if "value" not in base:
                return
        elif kind in ("condition", "moisture"):
            fields: tuple[str, ...] = (
                _CROP_PROGRESS_CONDITION_FIELDS
                if kind == "condition"
                else _CROP_PROGRESS_MOISTURE_FIELDS
            )
            if len(cells) != len(fields):
                return
            for field, cell in zip(fields, cells):
                if cell is not None:
                    base[field] = cell
            if not any(field in base for field in fields):
                return
        output.append(base)

    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        index += 1

        # A heading for a condition / moisture table. The date is on
        # the same line ("... Week Ending November 29, 2026") or, for
        # the moisture tables, on the next line.
        condition_heading = re.match(
            r"^(.+?) Condition - Selected States: Week Ending\s*(.*)$", stripped
        )
        if condition_heading:
            commodity = condition_heading.group(1).strip()
            date_text = condition_heading.group(2).strip()
            if not date_text and index < len(lines):
                date_text = lines[index].strip()
                index += 1
            week_ending = _crop_progress_date(date_text)
            is_moisture = commodity.lower().endswith("moisture")
            table = {
                "kind": "moisture" if is_moisture else "condition",
                "commodity": commodity,
                "metric": "condition",
                "unit": "percent",
                "week_ending": week_ending,
            }
            continue

        # Days Suitable for Fieldwork — checked before the generic
        # progress heading (its last word is not a stage).
        if stripped == "Days Suitable for Fieldwork - Selected States":
            table = {
                "kind": "days",
                "commodity": "Fieldwork",
                "metric": "days_suitable",
                "unit": "days",
                "week_ending": None,
            }
            continue

        # A progress table: "{Commodity} {Stage} - Selected States".
        progress_heading = re.match(r"^(.+?)\s+-\s+Selected States\s*$", stripped)
        if progress_heading:
            heading = progress_heading.group(1).strip()
            lowered = heading.lower()
            stage: str | None = None
            commodity: str | None = None
            for multi in _CROP_PROGRESS_MULTIWORD_STAGES:
                if lowered.endswith(" " + multi):
                    stage = multi
                    commodity = heading[: -len(multi)].strip()
                    break
            if stage is None:
                parts = heading.rsplit(" ", 1)
                if len(parts) == 2:
                    commodity, stage = parts[0].strip(), parts[1].strip()
            if commodity and stage:
                table = {
                    "kind": "progress",
                    "commodity": commodity,
                    "metric": stage.lower(),
                    "unit": "percent",
                    "week_ending": None,
                }
            continue

        if table is None:
            continue

        # The week-ending header of a progress / days table: the
        # "State :November 29, :November 22, :November 29, ..." line
        # followed by the year line. The current week is the LAST
        # column that parses as a full date (the average column does
        # not parse).
        if table["kind"] in ("progress", "days") and re.match(
            r"^\s*State\s*:", line
        ):
            date_parts = [part.strip() for part in line.split(":")]
            year_parts: list[str] = []
            if index < len(lines):
                year_parts = [part.strip() for part in lines[index].split(":")]
                index += 1
            week_ending: str | None = None
            for column in range(1, min(len(date_parts), len(year_parts))):
                candidate = _crop_progress_date(
                    f"{date_parts[column]} {year_parts[column]}"
                )
                if candidate is not None:
                    week_ending = candidate
            table["week_ending"] = week_ending
            continue

        # A data row: a label ending in dots (or, for a few labels,
        # a bare space) + ":" then the cells. Header / separator /
        # footnote lines fail the cell check below and are skipped.
        row_match = re.match(
            r"^\s*([A-Za-z0-9][A-Za-z0-9 .]*?)\s*\.?\s*:\s*(.+?)\s*$", line
        )
        if not row_match:
            continue
        label = row_match.group(1).strip().rstrip(".").strip()
        if not label or label.lower() == "state":
            continue
        cells = _crop_progress_cells(row_match.group(2))
        if not cells or not all(
            cell is None or re.match(r"^-?\d+(?:\.\d+)?$", cell) for cell in cells
        ):
            continue
        emit(label, cells, str(table["week_ending"]) if table.get("week_ending") else None)

    return output


_GRAIN_STOCKS_COMMODITIES = ("Corn", "Sorghum", "Oats", "Barley", "All wheat", "Durum wheat", "Soybeans")
_GRAIN_STOCKS_DATES = ("March 1", "June 1", "September 1", "December 1")
# State-table headings use the singular commodity names ("Oat",
# "Soybean"); map them to the summary table's labels so a state row
# and its national total share one commodity label. Note the summary
# parser title-cases its headings, so "All wheat" / "Durum wheat"
# become "All Wheat" / "Durum Wheat" there — the map matches that.
_GRAIN_STOCKS_STATE_COMMODITIES = {
    "Corn": "Corn",
    "Sorghum": "Sorghum",
    "Oat": "Oats",
    "Barley": "Barley",
    "All Wheat": "All Wheat",
    "Durum Wheat": "Durum Wheat",
    "Soybean": "Soybeans",
}


def parse_grain_stocks_text(text: str) -> list[dict[str, object]]:
    """Extract US total stocks from a Grain Stocks txt release.

    Parses the "Grain Stocks by Position and Month in Domestic
    Units" summary table (1,000 bushels), for the latest year shown in
    that table's header, one row per commodity / position date / metric
    (total / on-farm / off-farm), plus the "{Commodity} Stocks by
    Position - States and United States" tables — one row per state /
    metric for the latest year in each table, numeric cells only
    ((D) / (NA) cells are never zero-filled). The "United States" row
    in each state table duplicates the summary table and is skipped;
    "Unallocated" and regional rows are kept, labelled as printed.
    Every row carries a ``state`` field ("United States" for the
    summary rows). A position date with no value for the latest year
    (blank cell — the estimation period has not begun) is simply
    absent. The metric-units table in the same file is ignored. Only
    values actually in the file are returned.
    """
    lines = text.splitlines()
    start: int | None = None
    end: int | None = None
    # Anchor on the table heading itself, not the table-of-contents entry
    # for the same table (which carries trailing dots + a page number).
    heading_pattern = re.compile(
        r"^Grain Stocks by Position and Month in Domestic Units - United States: \d{4} and \d{4}\s*$"
    )
    metric_pattern = re.compile(
        r"^Grain Stocks by Position and Month in Metric Units - United States: \d{4} and \d{4}\s*$"
    )
    for index, line in enumerate(lines):
        if start is None and heading_pattern.match(line.strip()):
            start = index
        elif start is not None and metric_pattern.match(line.strip()):
            end = index
            break
    # A file without the summary table still yields its state tables
    # below, so there is no early return here.
    output: list[dict[str, object]] = []
    years: list[int] = []
    latest_year = 0
    latest_index = 0
    if start is not None:
        section = lines[start:end]
        for line in section:
            found = re.findall(r"\b(?:19|20)\d{2}\b", line)
            if len(found) >= 2:
                years = [int(year) for year in found]
                break
        if len(years) >= 2:
            latest_year = max(years)
            latest_index = years.index(latest_year)
        else:
            section = []
    else:
        section = []

    commodity_pattern = re.compile(
        r"^(Corn|Sorghum|Oats|Barley|All wheat|Durum wheat|Soybeans)(?:\s+\d/)?\s*:\s*$"
    )
    row_pattern = re.compile(
        r"^(March 1|June 1|September 1|December 1)\s*\.+:\s*(.*?)\s*$"
    )
    number_pattern = re.compile(r"^[\d,]+$")

    current_commodity: str | None = None
    for line in section:
        heading = commodity_pattern.match(line.strip())
        if heading:
            current_commodity = heading.group(1).title()
            continue
        if current_commodity is None:
            continue
        row = row_pattern.match(line.strip())
        if not row:
            continue
        tokens = [token for token in row.group(2).split() if number_pattern.match(token)]
        # 6 numbers = both years (on, off, total per year); 3 = first year only.
        if len(tokens) == 6:
            triple = tokens[latest_index * 3 : latest_index * 3 + 3]
        elif len(tokens) == 3 and latest_index == 0:
            triple = tokens
        else:
            continue
        on_farm, off_farm, total = (value.replace(",", "") for value in triple)
        position_date = f"{row.group(1)}, {latest_year}"
        for metric, value in (
            ("total_stocks", total),
            ("on_farm_stocks", on_farm),
            ("off_farm_stocks", off_farm),
        ):
            output.append(
                {
                    "commodity": current_commodity,
                    "metric": metric,
                    "value": value,
                    "unit": "thousand bushels",
                    "position_date": position_date,
                    "state": "United States",
                    "source": "USDA NASS Grain Stocks",
                }
            )

    # State tables, second pass over the whole file: "{Commodity}
    # Stocks by Position - States and United States: {Month} {day},
    # {year1} and {year2}" (verified against the Sep 30 2026 release,
    # grst0926_0.txt). One row per state / metric for the latest year
    # only. Cells can be (D) withheld or (NA) not available — only
    # numeric cells are emitted, never zero-filled. The "United
    # States" row in each state table duplicates the summary table
    # above and is skipped, so a state never double-counts against
    # the national total; "Unallocated" (the residual) and regional
    # rows such as "New England" are kept, labelled as printed.
    # Skipped by construction: the table-of-contents entries for the
    # same tables (trailing dots + page number), the Sunflower
    # by-type tables (different shape), the combined-crop tables
    # ("Corn and Sorghum", ...), and the "Annual Crops" US-only
    # table — none of them match the heading pattern below.
    state_heading_pattern = re.compile(
        r"^(.+?) Stocks by Position - States and United States: "
        r"(\w+ \d+, \d{4}(?: and \d{4})?)\s*$"
    )
    state_row_pattern = re.compile(
        r"^\s*([A-Za-z0-9][A-Za-z0-9 ./]*?)\s*\.?\s*:\s*(.+?)\s*$"
    )
    state_cell_pattern = re.compile(r"^[\d,]+$|^\(D\)$|^\(NA\)$")
    heading_indexes = [
        index
        for index, line in enumerate(lines)
        if state_heading_pattern.match(line.strip())
    ]
    for position, heading_index in enumerate(heading_indexes):
        heading_match = state_heading_pattern.match(lines[heading_index].strip())
        if heading_match is None:  # pragma: no cover - guarded by the list above
            continue
        commodity = _GRAIN_STOCKS_STATE_COMMODITIES.get(heading_match.group(1).strip())
        if commodity is None:
            continue
        date_part = heading_match.group(2)
        state_years = [int(year) for year in re.findall(r"\b(?:19|20)\d{2}\b", date_part)]
        if not state_years:
            continue
        state_latest_year = max(state_years)
        state_latest_index = state_years.index(state_latest_year)
        month_day = date_part.split(",", 1)[0].strip()
        state_position_date = f"{month_day}, {state_latest_year}"
        table_end = (
            heading_indexes[position + 1] if position + 1 < len(heading_indexes) else len(lines)
        )
        for line in lines[heading_index + 1 : table_end]:
            row_match = state_row_pattern.match(line)
            if not row_match:
                continue
            label = row_match.group(1).strip().rstrip(".").strip()
            # Footnote marker on the residual row ("Unallocated 2/").
            label = re.sub(r"\s+\d/$", "", label)
            if not label or label == "United States":
                continue
            tokens = row_match.group(2).split()
            if not tokens or not all(state_cell_pattern.match(token) for token in tokens):
                continue
            if len(tokens) == 6:
                state_triple = tokens[state_latest_index * 3 : state_latest_index * 3 + 3]
            elif len(tokens) == 3 and state_latest_index == 0:
                state_triple = tokens
            else:
                continue
            for metric, raw_value in zip(
                ("on_farm_stocks", "off_farm_stocks", "total_stocks"), state_triple
            ):
                if not number_pattern.match(raw_value):
                    continue
                output.append(
                    {
                        "commodity": commodity,
                        "metric": metric,
                        "value": raw_value.replace(",", ""),
                        "unit": "thousand bushels",
                        "position_date": state_position_date,
                        "state": label,
                        "source": "USDA NASS Grain Stocks",
                    }
                )
    return output


# Crop Production per-crop tables with the 7-column United States row
# (area harvested prior/forecast year, yield prior/Oct 1/Nov 1,
# production prior/forecast year). Only these four tables were verified
# against the Nov 10 2026 release; other tables in the file (Peanut,
# Cotton by type, Sugarbeet, Potato, ...) have different column shapes
# and are deliberately not parsed.
_CROP_PRODUCTION_TABLES = {
    "Corn for Grain": "Corn",
    "Sorghum for Grain": "Sorghum",
    "Soybeans for Beans": "Soybeans",
    "Rice": "Rice",
}
_CROP_PRODUCTION_HEADING = re.compile(
    r"^(Corn for Grain|Sorghum for Grain|Soybeans for Beans|Rice)"
    r" Area Harvested, Yield, and Production - States and United States: (\d{4})"
)
_CROP_PRODUCTION_FORECAST = re.compile(
    r"Forecasted (\w+ 1, \d{4})"
)
_CROP_PRODUCTION_UNITS = re.compile(
    r"1,000 acres\s+-+\s*(\w+)\s+-+\s+.*?(1,000 [a-z]+)"
)
_CROP_PRODUCTION_US_ROW = re.compile(r"^United States\s*(?:\.+\s*)?:\s*(.*?)\s*$")
_CROP_PRODUCTION_NUMBER = re.compile(r"^[\d,]+(?:\.\d+)?$")


def parse_crop_production_text(text: str) -> list[dict[str, object]]:
    """Extract US area / yield / production from a Crop Production txt release.

    Parses only the per-crop "Area Harvested, Yield, and Production -
    States and United States" tables, and only their "United States"
    rows (7 numbers: area harvested prior year / forecast year, yield
    prior year / October 1 / November 1, production prior year /
    forecast year). The yield and production units are read from the
    table's own units line (bushels for corn/sorghum/soybeans, pounds
    and 1,000 cwt for rice). A United States row with fewer than 7
    numbers (blank cells — the estimation period has not begun) is
    skipped, never positionally guessed. State rows and the summary
    tables in the same file are ignored. Only values actually in the
    file are returned.
    """
    lines = text.splitlines()
    output: list[dict[str, object]] = []
    index = 0
    while index < len(lines):
        heading = _CROP_PRODUCTION_HEADING.match(lines[index].strip())
        if heading is None:
            index += 1
            continue
        crop_label, prior_year_text = heading.group(1), heading.group(2)
        commodity = _CROP_PRODUCTION_TABLES[crop_label]
        prior_year = int(prior_year_text)
        # The heading wraps across lines ("2025 and\nForecasted
        # November 1, 2026", or "2025 and Forecasted\nNovember 1,
        # 2026"), so search the heading plus the next two lines joined.
        forecast_date: str | None = None
        heading_window = " ".join(
            line.strip() for line in lines[index : index + 3]
        )
        match = _CROP_PRODUCTION_FORECAST.search(heading_window)
        if match:
            forecast_date = match.group(1)
        if forecast_date is None:
            index += 1
            continue
        forecast_year = int(forecast_date.rsplit(", ", 1)[1])
        # Scan the table body (bounded; stop at the next table heading).
        yield_unit: str | None = None
        production_unit: str | None = None
        us_numbers: list[str] | None = None
        scan = index + 1
        while scan < len(lines) and scan < index + 120:
            stripped = lines[scan].strip()
            if (
                scan > index + 1
                and " Area Harvested, Yield, and Production - States and United States:" in stripped
            ):
                break  # next table — never attribute its rows to this crop
            if yield_unit is None:
                units = _CROP_PRODUCTION_UNITS.search(stripped)
                if units:
                    yield_unit = f"{units.group(1)} per acre"
                    production_unit = units.group(2).replace("1,000", "thousand")
            us_row = _CROP_PRODUCTION_US_ROW.match(stripped)
            if us_row is not None:
                tokens = [
                    token
                    for token in us_row.group(1).split()
                    if _CROP_PRODUCTION_NUMBER.match(token)
                ]
                if len(tokens) == 7:
                    us_numbers = tokens
                break
            scan += 1
        index = scan + 1 if us_numbers is not None else scan
        if us_numbers is None or yield_unit is None or production_unit is None:
            continue
        area_prior, area_forecast, yield_prior, yield_oct1, yield_nov1, prod_prior, prod_forecast = (
            value.replace(",", "") for value in us_numbers
        )
        for metric, value, unit, year, forecast in (
            ("area_harvested", area_prior, "thousand acres", prior_year, None),
            ("area_harvested", area_forecast, "thousand acres", forecast_year, None),
            ("yield", yield_prior, yield_unit, prior_year, None),
            ("yield", yield_oct1, yield_unit, forecast_year, "October 1, " + str(forecast_year)),
            ("yield", yield_nov1, yield_unit, forecast_year, forecast_date),
            ("production", prod_prior, production_unit, prior_year, None),
            ("production", prod_forecast, production_unit, forecast_year, None),
        ):
            row: dict[str, object] = {
                "commodity": commodity,
                "metric": metric,
                "value": value,
                "unit": unit,
                "year": year,
                "forecast_date": forecast_date,
                "source": "USDA NASS Crop Production",
            }
            if forecast is not None:
                row["forecast"] = forecast
            output.append(row)
    return output


# Legacy COT futures-only markets that are grains. Keys are the# ``contract_market_name`` values in the CFTC Public Reporting
# Environment dataset; values are the display names used downstream.
_COT_GRAIN_MARKETS = {
    "CORN": "Corn",
    "SOYBEANS": "Soybeans",
    "SOYBEAN OIL": "Soybean Oil",
    "SOYBEAN MEAL": "Soybean Meal",
    "WHEAT-SRW": "Wheat (SRW)",
    "WHEAT-HRW": "Wheat (HRW)",
    "WHEAT-HRS": "Wheat (HRS)",
    "OATS": "Oats",
    "ROUGH RICE": "Rice",
}

_COT_METRICS = (
    ("open_interest", "open_interest_all"),
    ("noncommercial_long", "noncomm_positions_long_all"),
    ("noncommercial_short", "noncomm_positions_short_all"),
    ("noncommercial_spread", "noncomm_postions_spread_all"),
    ("commercial_long", "comm_positions_long_all"),
    ("commercial_short", "comm_positions_short_all"),
)


def parse_commitments_of_traders_text(text: str) -> list[dict[str, object]]:
    """Extract grain positioning from CFTC Legacy COT futures-only JSON.

    Input is the JSON text of the CFTC Public Reporting Environment
    Legacy futures-only dataset (``6dca-aqww``) — a list of records.
    Only grain markets are kept, and only rows from the latest report
    date present in the payload. Only fields actually present in a
    record are emitted (a missing field is skipped, never filled in).
    Note the upstream field name ``noncomm_postions_spread_all`` is
    misspelled in the source data; it is read as-is.
    """
    try:
        payload = json.loads(text)
    except (ValueError, TypeError):
        return []
    if not isinstance(payload, list):
        return []

    rows: list[dict[str, object]] = []
    latest_date: str | None = None
    for record in payload:
        if not isinstance(record, dict):
            continue
        market = str(record.get("contract_market_name") or "").strip().upper()
        if market not in _COT_GRAIN_MARKETS:
            continue
        report_date = str(record.get("report_date_as_yyyy_mm_dd") or "")[:10]
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", report_date):
            continue
        if latest_date is None or report_date > latest_date:
            latest_date = report_date
        rows.append(record)
    if latest_date is None:
        return []

    output: list[dict[str, object]] = []
    for record in rows:
        if str(record.get("report_date_as_yyyy_mm_dd") or "")[:10] != latest_date:
            continue
        market = str(record.get("contract_market_name") or "").strip().upper()
        commodity = _COT_GRAIN_MARKETS[market]
        for metric, field in _COT_METRICS:
            raw = record.get(field)
            if raw is None or str(raw).strip() == "":
                continue
            output.append(
                {
                    "commodity": commodity,
                    "metric": metric,
                    "value": str(raw).strip().replace(",", ""),
                    "unit": "contracts",
                    "report_date": latest_date,
                    "market": str(record.get("market_and_exchange_names") or "").strip(),
                    "source": "CFTC Commitments of Traders",
                }
            )
    return output


# Disaggregated COT (futures+options combined) grain markets. Same
# display names as Legacy, plus two differences verified live
# 2026-12-08 on the 2026-12-01 week: spring wheat is
# ``WHEAT-HRSPRING`` (MIAX Futures Exchange — there is no
# ``WHEAT-HRS`` row in the Disaggregated dataset), and ``CANOLA``
# (ICE Futures U.S.) is present — the CFTC already covers canola, so
# no second canola feed is needed. Oats stays in the map even though
# neither COT dataset carried an OATS row on 2026-12-01: the parser
# only emits markets actually present, so an absent market is simply
# absent, never invented.
_COT_DISAGGREGATED_GRAIN_MARKETS = {
    **_COT_GRAIN_MARKETS,
    "WHEAT-HRSPRING": "Wheat (HRS)",
    "CANOLA": "Canola",
}

# Disaggregated combined (``_all``) fields, per trader category.
# Only the combined fields are read — the ``_old`` (futures-only)
# and ``_other`` (options-only) splits are the same positions broken
# out, not additional positions. Note the upstream spellings, read
# as-is: ``swap__positions_short_all`` / ``swap__positions_spread_all``
# (double underscore) and ``m_money_positions_spread`` /
# ``other_rept_positions_spread`` (no ``_all`` suffix).
_COT_DISAGGREGATED_METRICS = (
    ("open_interest", "open_interest_all"),
    ("producer_long", "prod_merc_positions_long"),
    ("producer_short", "prod_merc_positions_short"),
    ("swap_long", "swap_positions_long_all"),
    ("swap_short", "swap__positions_short_all"),
    ("swap_spread", "swap__positions_spread_all"),
    ("managed_money_long", "m_money_positions_long_all"),
    ("managed_money_short", "m_money_positions_short_all"),
    ("managed_money_spread", "m_money_positions_spread"),
    ("other_long", "other_rept_positions_long"),
    ("other_short", "other_rept_positions_short"),
    ("other_spread", "other_rept_positions_spread"),
)


def parse_commitments_of_traders_disaggregated_text(text: str) -> list[dict[str, object]]:
    """Extract grain positioning from CFTC Disaggregated COT JSON.

    Input is the JSON text of the CFTC Public Reporting Environment
    Disaggregated futures+options combined dataset (``kh3c-gbw2``) —
    a list of records. Same contract as the Legacy parser: only grain
    markets are kept, and only rows from the latest report date
    present in the payload. Only fields actually present in a record
    are emitted (a missing field is skipped, never filled in).
    """
    try:
        payload = json.loads(text)
    except (ValueError, TypeError):
        return []
    if not isinstance(payload, list):
        return []

    rows: list[dict[str, object]] = []
    latest_date: str | None = None
    for record in payload:
        if not isinstance(record, dict):
            continue
        market = str(record.get("contract_market_name") or "").strip().upper()
        if market not in _COT_DISAGGREGATED_GRAIN_MARKETS:
            continue
        report_date = str(record.get("report_date_as_yyyy_mm_dd") or "")[:10]
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", report_date):
            continue
        if latest_date is None or report_date > latest_date:
            latest_date = report_date
        rows.append(record)
    if latest_date is None:
        return []

    output: list[dict[str, object]] = []
    for record in rows:
        if str(record.get("report_date_as_yyyy_mm_dd") or "")[:10] != latest_date:
            continue
        market = str(record.get("contract_market_name") or "").strip().upper()
        commodity = _COT_DISAGGREGATED_GRAIN_MARKETS[market]
        for metric, field in _COT_DISAGGREGATED_METRICS:
            raw = record.get(field)
            if raw is None or str(raw).strip() == "":
                continue
            output.append(
                {
                    "commodity": commodity,
                    "metric": metric,
                    "value": str(raw).strip().replace(",", ""),
                    "unit": "contracts",
                    "report_date": latest_date,
                    "market": str(record.get("market_and_exchange_names") or "").strip(),
                    "source": "CFTC Commitments of Traders (Disaggregated)",
                }
            )
    return output


def fetch_commitments_of_traders_disaggregated() -> list[dict[str, object]]:
    """Fetch + parse the latest Disaggregated COT week (Socrata, no key).

    Requests the most recent rows first (``$order=
    report_date_as_yyyy_mm_dd DESC``, ``$limit=500`` — the latest
    week is 295 markets, verified 2026-12-08) and keeps the latest
    report date present in the payload. CFTC publishes Tuesdays'
    positions on Fridays at 3:30 pm ET.
    """
    try:
        response = requests.get(
            COT_DISAGGREGATED_API_URL,
            params={"$order": "report_date_as_yyyy_mm_dd DESC", "$limit": "500"},
            headers=_headers(),
            timeout=settings.research_http_timeout_seconds,
        )
    except requests.RequestException as exc:
        raise ResearchUpstreamError(
            f"Download of {COT_DISAGGREGATED_API_URL} failed: {exc}"
        ) from exc
    if response.status_code == 429:
        raise ResearchUpstreamError(
            f"Rate limited (429) by {COT_DISAGGREGATED_API_URL}; back off and retry later."
        )
    if response.status_code >= 400:
        raise ResearchUpstreamError(
            f"Download of {COT_DISAGGREGATED_API_URL} returned HTTP {response.status_code}."
        )
    return parse_commitments_of_traders_disaggregated_text(response.text)


# FAS Export Sales fields, current marketing year, summed across the
# per-country rows of the latest week in the payload. The dataset has
# no TOTAL row (verified 2026-11-19), so the sums are the national
# totals only when the caller supplies the full week's rows.
_EXPORT_SALES_METRICS = (
    ("net_sales", "netsalescmy"),
    ("weekly_exports", "wkexportscmy"),
    ("outstanding_sales", "outsalescmy"),
    ("total_commitments", "totcommcmy"),
)


def _parse_export_sales_number(raw: object) -> int | None:
    if raw is None:
        return None
    cleaned = str(raw).strip().replace(",", "")
    if not re.match(r"^-?\d+(\.\d+)?$", cleaned):
        return None
    try:
        return int(float(cleaned))
    except ValueError:
        return None


def parse_export_sales_text(text: str) -> list[dict[str, object]]:
    """Extract weekly export-sales rows from FAS Export Sales JSON.

    Input is the JSON text of the USDA AgTransport open-data mirror of
    FAS Export Sales Reporting — a list of per-country rows. Only rows
    from the latest week-ending date present in the payload are used.
    One row is emitted per (commodity, type, country, metric) — the
    destination breakdown GrainStats shows — plus a summed
    national-total row per (commodity, type, metric) with country
    "TOTAL", so the headline number the old parser produced is still
    there. ``type`` is the FAS class (e.g. HRW, SRW for wheat); rows
    without one get ``type`` None and their totals are per commodity
    alone. A metric with no numeric value in any row is absent. Only
    values present in the payload are returned.
    """
    try:
        payload = json.loads(text)
    except (ValueError, TypeError):
        return []
    if not isinstance(payload, list):
        return []

    dated_rows: list[tuple[str, dict[str, object]]] = []
    latest_date: str | None = None
    for record in payload:
        if not isinstance(record, dict):
            continue
        week_ending = str(record.get("date") or "")[:10]
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", week_ending):
            continue
        if not str(record.get("commodity") or "").strip():
            continue
        if latest_date is None or week_ending > latest_date:
            latest_date = week_ending
        dated_rows.append((week_ending, record))
    if latest_date is None:
        return []

    output: list[dict[str, object]] = []
    totals: dict[tuple[str, str | None], dict[str, int]] = {}
    meta: dict[tuple[str, str | None], dict[str, str]] = {}
    for week_ending, record in dated_rows:
        if week_ending != latest_date:
            continue
        commodity = str(record.get("commodity") or "").strip().title()
        grain_type = str(record.get("type") or "").strip() or None
        country = str(record.get("country") or "").strip().title() or None
        key = (commodity, grain_type)
        meta.setdefault(
            key,
            {
                "unit": str(record.get("unit") or "Metric Tons"),
                "marketing_year": str(record.get("myear") or ""),
            },
        )
        for metric, field in _EXPORT_SALES_METRICS:
            value = _parse_export_sales_number(record.get(field))
            if value is None:
                continue
            totals.setdefault(key, {}).setdefault(metric, 0)
            totals[key][metric] += value
            if country is None:
                continue
            output.append(
                {
                    "commodity": commodity,
                    "type": grain_type,
                    "country": country,
                    "metric": metric,
                    "value": str(value),
                    "unit": meta[key]["unit"],
                    "week_ending": latest_date,
                    "marketing_year": meta[key]["marketing_year"],
                    "source": "USDA FAS Export Sales",
                }
            )
    for (commodity, grain_type), metrics in sorted(
        totals.items(), key=lambda item: (item[0][0], item[0][1] or "")
    ):
        for metric, _field in _EXPORT_SALES_METRICS:
            if metric not in metrics:
                continue
            output.append(
                {
                    "commodity": commodity,
                    "type": grain_type,
                    "country": "TOTAL",
                    "metric": metric,
                    "value": str(metrics[metric]),
                    "unit": meta[(commodity, grain_type)]["unit"],
                    "week_ending": latest_date,
                    "marketing_year": meta[(commodity, grain_type)]["marketing_year"],
                    "source": "USDA FAS Export Sales",
                }
            )
    output.sort(
        key=lambda row: (
            str(row["commodity"]),
            str(row.get("type") or ""),
            str(row["country"]) != "TOTAL",
            str(row["country"]),
            [metric for metric, _field in _EXPORT_SALES_METRICS].index(str(row["metric"])),
        )
    )
    return output

# AMS / FGIS Export Grain Inspection report (wa_gr101.txt), verified
# against the Nov 30 2026 release (week ending Nov 26, 2026). Five
# tables, in file order:
# - summary: one line per grain, 5 columns (week current / week
#   previous / same week last year / current MYTD / previous MYTD).
# - soybeans_by_port_country: a bare port-area line, then indented
#   lines of (country, tons) pairs, one or two per line; a bare
#   "TOTAL" line whose number is on the next line.
# - wheat_by_class: region + port area + 6 columns (Hard Red Spring
#   / Hard Red Winter / Soft Red Winter / Hard White / Soft White /
#   Totals), with SUBTOTAL rows per region and a TOTAL row.
# - grains_by_region_port / grains_by_region_country: region + port
#   area (or country) + 5 columns (Wheat / Corn Yellow / Corn White /
#   Soybeans / Totals), with SUBTOTAL and TOTAL rows.
# The file ends with "TOTAL / SHIPMENTS TO CANADA*" + a numbers line
# (wheat shipped for storage in Canada — explicitly NOT included in
# the totals, so those rows carry excluded_from_total=True), then a
# CORRECTIONS section amending earlier weeks. Corrections are never
# parsed as current-week values: parsing stops at that heading.
_EXPORT_INSPECTIONS_SUMMARY_METRICS = (
    "week_current",
    "week_previous",
    "week_same_last_year",
    "mytd_current",
    "mytd_previous",
)
_EXPORT_INSPECTIONS_WHEAT_CLASSES = (
    "hard_red_spring",
    "hard_red_winter",
    "soft_red_winter",
    "hard_white",
    "soft_white",
    "total",
)
_EXPORT_INSPECTIONS_GRAIN_COLUMNS = (
    "Wheat",
    "Corn Yellow",
    "Corn White",
    "Soybeans",
    "Total",
)
_EXPORT_INSPECTIONS_REGIONS = (
    "ST LAWR SWY",
    "LAKES",
    "ATLANTIC",
    "GULF",
    "PACIFIC",
    "INTERIOR",
)


def parse_export_inspections_text(text: str) -> list[dict[str, object]]:
    """Parse the AMS / FGIS weekly export-inspection report (wa_gr101.txt).

    One row per (grain, metric) for the summary table and per
    (grain, port area / country) for the breakdown tables, all in
    metric tons for the week ending printed in the file. Only values
    actually in the file are returned.
    """
    lines = text.splitlines()
    week_ending: str | None = None
    for line in lines:
        match = re.search(r"REPORTED IN WEEK ENDING ([A-Z]{3} \d{1,2}, \d{4})", line)
        if match:
            try:
                week_ending = datetime.strptime(match.group(1), "%b %d, %Y").date().isoformat()
            except ValueError:
                week_ending = None
            break

    output: list[dict[str, object]] = []

    def emit(row: dict[str, object]) -> None:
        row["unit"] = "metric tons"
        if week_ending is not None:
            row["week_ending"] = week_ending
        row["source"] = "USDA AMS Export Grain Inspections"
        output.append(row)

    section: str | None = None
    region: str | None = None
    pending_canada = False
    expect_soy_total = False
    soy_port: str | None = None

    summary_pattern = re.compile(
        r"^([A-Za-z]+)\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)\s*$"
    )
    number_pattern = re.compile(r"^[\d,]+$")
    soy_pair_pattern = re.compile(r"^(?:[A-Z][A-Z .']*?\s+\d[\d,]*\s*)+$")

    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        stripped = line.strip()

        # The corrections block amends earlier weeks — never parse it
        # as current-week values.
        if stripped.startswith("CORRECTIONS TO"):
            break

        # Section headings, most specific first (the summary heading
        # is a prefix of the region headings). The soybeans heading
        # spans two lines, so it is matched on its first line alone.
        if stripped == "SOYBEANS INSPECTED AND/OR WEIGHED FOR EXPORT":
            section, region, soy_port = "soybeans", None, None
            continue
        if "WHEAT INSPECTED" in stripped and "BY CLASS" in stripped:
            section, region = "wheat_class", None
            continue
        if "GRAINS INSPECTED" in stripped and "BY REGION AND PORT AREA" in stripped:
            section, region = "grains_port", None
            continue
        if "GRAINS INSPECTED" in stripped and "BY REGION AND COUNTRY" in stripped:
            section, region = "grains_country", None
            continue
        if stripped == "GRAINS INSPECTED AND/OR WEIGHED FOR EXPORT":
            section, region = "summary", None
            continue
        if section is None:
            continue

        if section == "summary":
            match = summary_pattern.match(stripped)
            if not match:
                continue
            grain = match.group(1).title()
            for metric, raw_value in zip(
                _EXPORT_INSPECTIONS_SUMMARY_METRICS, match.groups()[1:]
            ):
                emit(
                    {
                        "commodity": grain,
                        "metric": metric,
                        "value": raw_value.replace(",", ""),
                        "section": "summary",
                    }
                )
            continue

        if section == "soybeans":
            if expect_soy_total:
                total_match = re.match(r"^([\d,]+)\s*$", stripped)
                if total_match:
                    emit(
                        {
                            "commodity": "Soybeans",
                            "metric": "inspected_tons",
                            "value": total_match.group(1).replace(",", ""),
                            "section": "soybeans_by_port_country",
                            "port_area": "TOTAL",
                        }
                    )
                expect_soy_total = False
                continue
            if stripped == "TOTAL":
                expect_soy_total = True
                continue
            if not any(char.isdigit() for char in stripped):
                # A bare port-area line (e.g. "N. TEXAS", "INTERIOR").
                if re.match(r"^[A-Z][A-Z .']{1,18}$", stripped):
                    soy_port = stripped
                continue
            if soy_pair_pattern.match(stripped):
                for country, raw_value in re.findall(
                    r"([A-Z][A-Z .']*?)\s+(\d[\d,]*)", stripped
                ):
                    emit(
                        {
                            "commodity": "Soybeans",
                            "metric": "inspected_tons",
                            "value": raw_value.replace(",", ""),
                            "section": "soybeans_by_port_country",
                            "port_area": soy_port,
                            "country": country.strip().title(),
                        }
                    )
            continue

        # Wheat-by-class and grains-by-region tables share the row
        # shape: an optional region + a port area / country label,
        # then a fixed run of numbers at the end of the line.
        ncols = 6 if section == "wheat_class" else 5
        if stripped == "TOTAL":
            # The bare TOTAL line starts the "SHIPMENTS TO CANADA"
            # construct (the next line is the label, then the numbers).
            if index < len(lines) and lines[index].strip() == "SHIPMENTS TO CANADA*":
                pending_canada = True
                index += 1
            continue
        if pending_canada:
            tokens = stripped.split()
            if len(tokens) == ncols and all(number_pattern.match(token) for token in tokens):
                dimension = "port_area" if section != "grains_country" else "country"
                # No region: the Canada shipment is a standalone
                # construct (reported from St Lawr Swy ports per the
                # footnote), not part of the region block above it.
                _emit_inspection_columns(
                    emit, section, tokens, None, dimension, "SHIPMENTS TO CANADA",
                    excluded=True,
                )
            pending_canada = False
            continue
        tokens = stripped.split()
        trailing = 0
        while trailing < len(tokens) and number_pattern.match(tokens[-1 - trailing]):
            trailing += 1
        if trailing != ncols:
            continue
        label = " ".join(tokens[: len(tokens) - ncols])
        if not label:
            continue
        dimension = "port_area" if section != "grains_country" else "country"
        if label == "TOTAL":
            _emit_inspection_columns(
                emit, section, tokens[-ncols:], None, dimension, "TOTAL"
            )
            continue
        label_region: str | None = None
        label_value = label
        for known_region in _EXPORT_INSPECTIONS_REGIONS:
            if label == known_region or label.startswith(known_region + " "):
                label_region = known_region
                label_value = label[len(known_region) :].strip()
                break
        if label_region is not None:
            region = label_region
        if not label_value:
            continue
        _emit_inspection_columns(
            emit, section, tokens[-ncols:], region, dimension, label_value
        )

    return output


def _emit_inspection_columns(
    emit, section: str, values: list[str], region: str | None,
    dimension: str, dimension_value: str, *, excluded: bool = False,
) -> None:
    """Emit one row per column of a wheat-class / grains table row.

    Country names are title-cased (matching the export-sales parser);
    region / port-area labels and the special TOTAL / SUBTOTAL /
    SHIPMENTS TO CANADA values stay as printed in the file.
    """
    if dimension == "country" and dimension_value not in (
        "TOTAL",
        "SUBTOTAL",
        "SHIPMENTS TO CANADA",
    ):
        dimension_value = dimension_value.title()
    if section == "wheat_class":
        for metric, raw_value in zip(_EXPORT_INSPECTIONS_WHEAT_CLASSES, values):
            row: dict[str, object] = {
                "commodity": "Wheat",
                "metric": metric,
                "value": raw_value.replace(",", ""),
                "section": "wheat_by_class",
                "region": region,
                dimension: dimension_value,
            }
            if excluded:
                row["excluded_from_total"] = True
            emit(row)
        return
    for commodity, raw_value in zip(_EXPORT_INSPECTIONS_GRAIN_COLUMNS, values):
        row = {
            "commodity": commodity,
            "metric": "inspected_tons",
            "value": raw_value.replace(",", ""),
            "section": (
                "grains_by_region_port"
                if section == "grains_port"
                else "grains_by_region_country"
            ),
            "region": region,
            dimension: dimension_value,
        }
        if excluded:
            row["excluded_from_total"] = True
        emit(row)


def fetch_export_sales() -> list[dict[str, object]]:
    """Fetch + parse the latest FAS Export Sales week (Socrata mirror, no key).

    Requests the most recent rows first (``$order=date DESC``,
    ``$limit=5000`` — a full week is ~hundreds of per-country rows)
    and keeps the latest week-ending date present in the payload.
    """
    try:
        response = requests.get(
            EXPORT_SALES_API_URL,
            params={"$order": "date DESC", "$limit": "5000"},
            headers=_headers(),
            timeout=settings.research_http_timeout_seconds,
        )
    except requests.RequestException as exc:
        raise ResearchUpstreamError(f"Download of {EXPORT_SALES_API_URL} failed: {exc}") from exc
    if response.status_code == 429:
        raise ResearchUpstreamError(
            f"Rate limited (429) by {EXPORT_SALES_API_URL}; back off and retry later."
        )
    if response.status_code >= 400:
        raise ResearchUpstreamError(
            f"Download of {EXPORT_SALES_API_URL} returned HTTP {response.status_code}."
        )
    return parse_export_sales_text(response.text)


def fetch_export_inspections() -> list[dict[str, object]]:
    """Fetch + parse the latest AMS / FGIS export-inspection report (public file, no key)."""
    return parse_export_inspections_text(fetch_public_file_text(EXPORT_INSPECTIONS_TXT_URL))


def fetch_crop_progress() -> list[dict[str, object]]:
    """Fetch + parse the latest NASS Crop Progress weekly file (public file, no key)."""
    return parse_crop_progress_text(fetch_public_file_text(CROP_PROGRESS_URL))
