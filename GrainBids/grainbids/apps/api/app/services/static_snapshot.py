"""Static public snapshot: publish homepage/board JSON to Cloudflare R2.

Why (2026-12-23, Adam's top priority): Supabase egress hit 11.9 GB vs
the 5.5 GB free limit (grace ended 2026-12-16, restriction/402 risk).
The Dec 22 fix caches payloads in the API process until the next
post-ingestion boundary (10:00/17:00 Toronto), but that cache is
per-process memory: every Render restart/sleep/wake starts empty and
the first homepage/board reads re-read every row through the Supabase
pooler. Prices only change at ingestion (~08:05 + ~15:05 Toronto,
twice daily), so the public board is published once per ingestion as
static JSON and served from Cloudflare's CDN in between. Supabase is
then read ~twice a day to build the snapshot, not per cache miss.

Cloudflare choice: R2. Free tier is 10 GB storage with zero egress
fees and S3-compatible PUTs; grainbids.com DNS is already on
Cloudflare, so a custom domain (e.g. snapshots.grainbids.com) puts
the CDN cache in front with no new vendor. KV's free read cap
(100k/day) and Pages' deploy-per-snapshot model fit worse.

Publish is versioned + atomic from the reader's point of view:
immutable versioned objects are written first, the ``*-latest.json``
pointers last (homepage last = commit point). A failed or invalid
snapshot never touches the pointers, so last-good keeps serving,
labelled by the capture dates inside the rows -- never blank, never
silent stale-as-live (the envelope carries generated_at + capture
range, and the web layer falls back to the API when the snapshot is
missing, invalid, or older than its staleness limit).

Homepage data is NOT thinned to save bandwidth (Adam's rule): the
pools below are exactly the 24 preview pools the homepage renders,
built by the same ``_load_preview_payload`` queries as
POST /preview-batch, so Company - Town rows, $/bu, CAD/USD
separation, capture-date labelling and never-blank last-good are
identical to today.

No credentials live here: R2 keys come from env/vault only, and with
none configured the publisher writes to a local directory instead
(local/static fallback) and reports itself unconfigured.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Protocol
from urllib.parse import quote
from zoneinfo import ZoneInfo

SCHEMA_VERSION = 1
HOMEPAGE_LATEST_KEY = "snapshots/homepage-latest.json"
FACETS_LATEST_KEY = "snapshots/facets-latest.json"

# --- Homepage pool spec -------------------------------------------------
# Mirror of apps/web/app/_components/homepage-fetch.ts
# (buildHomepagePreviewRequests) + the LOCAL_AREAS board-location lists
# from bid-regions.ts. The web file stays the display source of truth;
# tests/test_static_snapshot.py parses both TS files and fails if this
# mirror drifts, so the snapshot can never silently serve different
# pools than the homepage asks the API for today.

PREVIEW_COMMODITIES = ["Corn", "Soybeans", "Wheat", "Oats", "Canola"]
REGIONAL_USD_COMMODITIES = ["Corn", "Soybeans", "Wheat"]
WCB_TARGETED_BOARDS: list[tuple[str, str]] = [
    ("Wheat", "alcivia"),
    ("Wheat", "country_visions"),
    ("Corn", "nexus cooperative"),
    ("Corn", "mid iowa coop"),
    ("Corn", "farmers_win_coop"),
    ("Soybeans", "farmers_win_coop"),
    ("Soybeans", "linn coop"),
]
# (area id, currency or None, board locations within radius)
LOCAL_AREAS: list[tuple[str, str | None, list[str]]] = [
    (
        "london-on-100km",
        None,
        [
            "London", "Ingredion London", "Talbotville", "Aylmer",
            "Straffordville", "Dutton", "Glencoe", "Shetland",
            "Highgate", "Muirkirk / Highgate", "Tupperville",
            "Kent Bridge", "Thamesville", "Dresden", "Blenheim",
            "Wyoming", "Wanstead Branch", "Brigden", "Forest",
            "Park Hill", "Kintore", "Rannoch", "Exeter", "Hensall",
            "Hensall HDC", "Varna", "Seaforth", "Mitchell",
            "Mitchell GLG", "Monkton", "Milverton", "Listowel",
            "Tavistock", "Woodstock", "Norwich", "Burgessville",
            "Delhi", "Burford", "Ayr", "Brantford",
            "Snobelen - Brantford", "Hagersville",
        ],
    ),
    (
        "lafayette-in-70mi",
        "USD",
        ["Kokomo Grain - T-L Laf", "Kokomo Grain - Adm Fkt", "Kokomo Grain - Kokomo"],
    ),
]


@dataclass(frozen=True)
class PoolSpec:
    key: str
    commodity: str
    sort: str
    limit: int
    locations: tuple[str, ...] | None = None
    source_name: str | None = None
    currency: str | None = None


def homepage_pool_specs() -> list[PoolSpec]:
    """The 24 homepage pools, in the same order the web requests them."""
    specs: list[PoolSpec] = []
    specs += [
        PoolSpec(f"na:{c}", c, "cash_bu_desc", 60) for c in PREVIEW_COMMODITIES
    ]
    specs += [
        PoolSpec(f"usd:{c}", c, "cash_bu_desc", 200, currency="USD")
        for c in REGIONAL_USD_COMMODITIES
    ]
    specs += [
        PoolSpec(f"wcb:{c}:{s}", c, "cash_bu_desc", 30, source_name=s, currency="USD")
        for c, s in WCB_TARGETED_BOARDS
    ]
    for area_id, currency, locations in LOCAL_AREAS:
        specs += [
            PoolSpec(
                f"local:{area_id}:{c}",
                c,
                "basis_desc",
                30,
                locations=tuple(locations),
                currency=currency,
            )
            for c in REGIONAL_USD_COMMODITIES
        ]
    specs += [
        PoolSpec(f"mover:{c}", c, "basis_change_desc", 60)
        for c in REGIONAL_USD_COMMODITIES
    ]
    return specs


# --- Refresh cadence ----------------------------------------------------

def seconds_until_next_price_refresh(now: datetime | None = None) -> float:
    """Seconds until the next post-ingestion refresh boundary.

    Ingestion runs ~08:05 + ~15:05 Toronto and takes up to ~1h, so
    public price caches expire at 10:00 / 17:00 Toronto -- after new
    bids land. Floor 10 min, cap 12h.
    """
    tz = ZoneInfo("America/Toronto")
    local = (now or datetime.now(timezone.utc)).astimezone(tz)
    boundaries = [
        local.replace(hour=h, minute=0, second=0, microsecond=0) for h in (10, 17)
    ]
    nxt = next((b for b in boundaries if b > local), boundaries[0] + timedelta(days=1))
    return min(43200.0, max(600.0, (nxt - local).total_seconds()))


def latest_cache_control(now: datetime | None = None) -> str:
    """CDN headers for *-latest.json: fresh to the next ingestion
    boundary, then stale-while-revalidate / stale-if-error so a CDN
    or origin hiccup serves last-good (labelled by capture date in
    the payload) instead of an error or a blank board."""
    s_maxage = int(seconds_until_next_price_refresh(now))
    return (
        f"public, max-age=300, s-maxage={s_maxage}, "
        "stale-while-revalidate=3600, stale-if-error=86400"
    )


VERSIONED_CACHE_CONTROL = "public, max-age=31536000, immutable"


# --- Envelope build + validation ---------------------------------------

def _capture_range(pools: dict[str, list[dict]]) -> tuple[str | None, str | None]:
    stamps = [
        str(row["captured_at"])
        for rows in pools.values()
        for row in rows
        if isinstance(row, dict) and row.get("captured_at")
    ]
    return (min(stamps), max(stamps)) if stamps else (None, None)


def build_homepage_envelope(
    pools: dict[str, list[dict]], *, generated_at: datetime
) -> dict:
    captured_min, captured_max = _capture_range(pools)
    return {
        "schema_version": SCHEMA_VERSION,
        "kind": "homepage",
        "generated_at": generated_at.astimezone(timezone.utc).isoformat(),
        "captured_at_min": captured_min,
        "captured_at_max": captured_max,
        "pool_row_counts": {key: len(rows) for key, rows in pools.items()},
        "total_rows": sum(len(rows) for rows in pools.values()),
        "pools": pools,
    }


def build_facets_envelope(facets: dict, *, generated_at: datetime) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "kind": "facets",
        "generated_at": generated_at.astimezone(timezone.utc).isoformat(),
        "facets": facets,
    }


class SnapshotValidationError(ValueError):
    """Raised when a candidate snapshot must not replace last-good."""


def validate_homepage_envelope(
    envelope: dict, *, previous: dict | None = None
) -> None:
    """Gate a candidate snapshot before it may become latest.

    Never-blank rules: every homepage pool present, the three main
    NA pools non-empty, no capture-date regression vs last-good, and
    no sudden >50% row-count collapse (a half-finished ingestion
    must not replace a full board with a thin one).
    """
    if envelope.get("schema_version") != SCHEMA_VERSION:
        raise SnapshotValidationError("unknown schema_version")
    pools = envelope.get("pools")
    if not isinstance(pools, dict):
        raise SnapshotValidationError("missing pools")
    expected = {spec.key for spec in homepage_pool_specs()}
    missing = expected - set(pools)
    if missing:
        raise SnapshotValidationError(f"missing pools: {sorted(missing)}")
    for key in ("na:Corn", "na:Soybeans", "na:Wheat"):
        if not pools.get(key):
            raise SnapshotValidationError(f"core pool empty: {key}")
    total = int(envelope.get("total_rows") or 0)
    if total <= 0 or not envelope.get("captured_at_max"):
        raise SnapshotValidationError("no captured rows")
    if previous:
        prev_max = previous.get("captured_at_max")
        if prev_max and str(envelope["captured_at_max"]) < str(prev_max):
            raise SnapshotValidationError(
                "capture regression: candidate is older than last-good"
            )
        prev_total = int(previous.get("total_rows") or 0)
        if prev_total and total < prev_total * 0.5:
            raise SnapshotValidationError(
                f"row collapse: {total} vs last-good {prev_total}"
            )


def validate_facets_envelope(envelope: dict) -> None:
    facets = envelope.get("facets")
    if not isinstance(facets, dict) or not facets.get("commodities"):
        raise SnapshotValidationError("facets empty")


def serialize_envelope(envelope: dict) -> bytes:
    return json.dumps(envelope, separators=(",", ":"), sort_keys=True).encode()


def versioned_key(kind: str, generated_at: datetime, body: bytes) -> str:
    stamp = generated_at.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    digest = hashlib.sha256(body).hexdigest()[:12]
    return f"snapshots/{kind}-{stamp}-{digest}.json"


# --- Stores --------------------------------------------------------------

class SnapshotStore(Protocol):
    def put(self, key: str, body: bytes, *, cache_control: str) -> None: ...
    def get(self, key: str) -> bytes | None: ...


@dataclass
class LocalDirStore:
    """Local/static fallback: same keys on disk, atomic rename writes.

    Used until Adam creates the R2 bucket + keys, and in tests. A
    reader pointed at this directory (or any static host syncing it)
    sees exactly the R2 layout.
    """

    root: Path

    def _path(self, key: str) -> Path:
        return self.root / key

    def put(self, key: str, body: bytes, *, cache_control: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(body)
            os.replace(tmp, path)  # atomic: readers never see a partial file
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def get(self, key: str) -> bytes | None:
        path = self._path(key)
        return path.read_bytes() if path.exists() else None


# Transport seam so tests never touch the network: (method, url,
# headers, body) -> (status, body bytes).
Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]


def _requests_transport(
    method: str, url: str, headers: dict[str, str], body: bytes | None
) -> tuple[int, bytes]:
    import requests  # already an API dependency; no boto3 needed

    response = requests.request(method, url, headers=headers, data=body, timeout=60)
    return response.status_code, response.content


@dataclass
class R2Store:
    """Cloudflare R2 via its S3-compatible API, SigV4-signed with the
    stdlib only (no new dependency, no SDK). Keys come from env."""

    account_id: str
    bucket: str
    access_key_id: str
    secret_access_key: str
    transport: Transport = field(default=_requests_transport)

    @property
    def configured(self) -> bool:
        return all(
            [self.account_id, self.bucket, self.access_key_id, self.secret_access_key]
        )

    def _signed_headers(
        self, method: str, key: str, body: bytes | None, extra: dict[str, str]
    ) -> tuple[str, dict[str, str]]:
        host = f"{self.account_id}.r2.cloudflarestorage.com"
        path = f"/{self.bucket}/{key}"
        url = f"https://{host}" + quote(path)
        now = datetime.now(timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        payload_hash = hashlib.sha256(body or b"").hexdigest()
        headers = {
            "host": host,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": amz_date,
            **extra,
        }
        signed = ";".join(sorted(headers))
        canonical = "\n".join(
            [
                method,
                quote(path),
                "",
                "".join(f"{k}:{headers[k].strip()}\n" for k in sorted(headers)),
                signed,
                payload_hash,
            ]
        )
        scope = f"{date_stamp}/auto/s3/aws4_request"
        to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                scope,
                hashlib.sha256(canonical.encode()).hexdigest(),
            ]
        )

        def sign(key_bytes: bytes, msg: str) -> bytes:
            return hmac.new(key_bytes, msg.encode(), hashlib.sha256).digest()

        signing_key = sign(
            sign(sign(sign(b"AWS4" + self.secret_access_key.encode(), date_stamp), "auto"), "s3"),
            "aws4_request",
        )
        signature = hmac.new(signing_key, to_sign.encode(), hashlib.sha256).hexdigest()
        headers["Authorization"] = (
            f"AWS4-HMAC-SHA256 Credential={self.access_key_id}/{scope}, "
            f"SignedHeaders={signed}, Signature={signature}"
        )
        return url, headers

    def put(self, key: str, body: bytes, *, cache_control: str) -> None:
        url, headers = self._signed_headers(
            "PUT",
            key,
            body,
            {"cache-control": cache_control, "content-type": "application/json"},
        )
        status, response_body = self.transport("PUT", url, headers, body)
        if status >= 300:
            raise RuntimeError(f"R2 PUT {key} failed: HTTP {status} {response_body[:200]!r}")

    def get(self, key: str) -> bytes | None:
        url, headers = self._signed_headers("GET", key, None, {})
        status, response_body = self.transport("GET", url, headers, None)
        if status == 404:
            return None
        if status >= 300:
            raise RuntimeError(f"R2 GET {key} failed: HTTP {status}")
        return response_body


# --- Publish -------------------------------------------------------------

@dataclass
class PublishResult:
    homepage_key: str
    facets_key: str
    homepage_bytes: int
    facets_bytes: int
    total_rows: int
    captured_at_max: str | None


def _previous_envelope(store: SnapshotStore, key: str) -> dict | None:
    try:
        raw = store.get(key)
    except Exception:
        return None  # unreadable last-good must not block a valid publish
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def publish_snapshot(
    store: SnapshotStore,
    *,
    pools: dict[str, list[dict]],
    facets: dict,
    generated_at: datetime | None = None,
) -> PublishResult:
    """Validate, then publish versioned objects before latest pointers.

    Any failure before the final homepage-latest PUT leaves the
    previous latest untouched (last-good keeps serving).
    """
    generated_at = generated_at or datetime.now(timezone.utc)
    homepage = build_homepage_envelope(pools, generated_at=generated_at)
    facets_env = build_facets_envelope(facets, generated_at=generated_at)
    validate_homepage_envelope(
        homepage, previous=_previous_envelope(store, HOMEPAGE_LATEST_KEY)
    )
    validate_facets_envelope(facets_env)

    homepage_body = serialize_envelope(homepage)
    facets_body = serialize_envelope(facets_env)
    homepage_versioned = versioned_key("homepage", generated_at, homepage_body)
    facets_versioned = versioned_key("facets", generated_at, facets_body)

    store.put(homepage_versioned, homepage_body, cache_control=VERSIONED_CACHE_CONTROL)
    store.put(facets_versioned, facets_body, cache_control=VERSIONED_CACHE_CONTROL)
    latest_cc = latest_cache_control(generated_at)
    store.put(FACETS_LATEST_KEY, facets_body, cache_control=latest_cc)
    # Commit point: homepage latest flips only after everything else landed.
    store.put(HOMEPAGE_LATEST_KEY, homepage_body, cache_control=latest_cc)
    return PublishResult(
        homepage_key=homepage_versioned,
        facets_key=facets_versioned,
        homepage_bytes=len(homepage_body),
        facets_bytes=len(facets_body),
        total_rows=int(homepage["total_rows"]),
        captured_at_max=homepage["captured_at_max"],
    )


# --- Egress arithmetic (labelled estimate) -------------------------------

def egress_estimate(
    *,
    homepage_bytes: int,
    facets_bytes: int,
    reads_per_day_scenarios: tuple[int, ...] = (100, 1_000, 10_000),
    publishes_per_day: int = 2,
    days_per_month: int = 30,
) -> dict:
    """Before/after Supabase egress, arithmetic shown.

    Before (per-process cache only): every API cold start / cache
    expiry re-reads the board rows from Supabase. The honest unit is
    one full board read ~= homepage+facets payload bytes (the rows
    the API pulls through the pooler to build those payloads are at
    least this large; raw_payload_json is deferred, so payload bytes
    are a floor, not an exaggeration). Scenarios vary full board
    re-reads per day -- NOT page views, which the in-process cache
    already absorbs while the process stays warm.

    After (snapshot): Supabase is read only to build the snapshot,
    ``publishes_per_day`` times; reader traffic hits Cloudflare
    (R2 egress is free), so reader volume no longer moves Supabase
    egress at all.
    """
    board_bytes = homepage_bytes + facets_bytes
    gb = 1_000_000_000
    before = {
        reads: board_bytes * reads * days_per_month / gb
        for reads in reads_per_day_scenarios
    }
    after_gb = board_bytes * publishes_per_day * days_per_month / gb
    return {
        "board_bytes": board_bytes,
        "before_gb_per_month_by_full_rereads_per_day": before,
        "after_gb_per_month": after_gb,
        "publishes_per_day": publishes_per_day,
        "days_per_month": days_per_month,
    }
