"""Static snapshot publisher (2026-12-23 Supabase egress fix).

Covers: envelope/validation gates (never blank, no capture
regression, no row collapse), versioned-then-latest atomic publish
(a failure never touches last-good), local fallback store, R2
SigV4 signing against a fake transport, spec drift vs the web
homepage-fetch.ts / bid-regions.ts source of truth, and the egress
arithmetic.
"""

from __future__ import annotations

import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import static_snapshot as snap  # noqa: E402

NOW = datetime(2026, 12, 23, 15, 30, tzinfo=timezone.utc)
WEB_COMPONENTS = (
    Path(__file__).resolve().parents[2]
    / "web" / "app" / "_components"
)


def _row(captured_at: str = "2026-12-23T13:05:00+00:00") -> dict:
    return {
        "company_name": "Example Grain",
        "location": "London",
        "commodity_name": "Corn",
        "cash_price_bu": 5.42,
        "basis": -0.35,
        "currency": "CAD",
        "captured_at": captured_at,
    }


def _pools(rows_per_pool: int = 3, captured_at: str = "2026-12-23T13:05:00+00:00"):
    return {
        spec.key: [_row(captured_at) for _ in range(rows_per_pool)]
        for spec in snap.homepage_pool_specs()
    }


def _facets() -> dict:
    return {"commodities": ["Corn", "Soybeans"], "locations": ["London"]}


def test_pool_specs_match_homepage_shape() -> None:
    specs = snap.homepage_pool_specs()
    assert len(specs) == 24
    assert len({s.key for s in specs}) == 24
    by_key = {s.key: s for s in specs}
    assert by_key["usd:Corn"].currency == "USD"
    assert by_key["usd:Corn"].limit == 200
    assert by_key["mover:Wheat"].sort == "basis_change_desc"
    assert by_key["local:london-on-100km:Corn"].locations
    assert by_key["local:lafayette-in-70mi:Corn"].currency == "USD"


def test_spec_mirror_matches_web_source_of_truth() -> None:
    """Drift guard: Python mirror vs homepage-fetch.ts + bid-regions.ts."""
    fetch_ts = (WEB_COMPONENTS / "homepage-fetch.ts").read_text()
    for name, expected in (
        ("PREVIEW_COMMODITIES", snap.PREVIEW_COMMODITIES),
        ("REGIONAL_USD_COMMODITIES", snap.REGIONAL_USD_COMMODITIES),
    ):
        block = re.search(rf"{name} = \[([^\]]*)\]", fetch_ts).group(1)
        assert re.findall(r'"([^"]+)"', block) == expected
    wcb_block = re.search(r"WCB_TARGETED_BOARDS[^=]*= \[(.*?)\];", fetch_ts, re.S).group(1)
    assert [tuple(pair) for pair in re.findall(r'\["([^"]+)", "([^"]+)"\]', wcb_block)] == [
        tuple(pair) for pair in snap.WCB_TARGETED_BOARDS
    ]

    regions_ts = (WEB_COMPONENTS / "bid-regions.ts").read_text()
    block = regions_ts[regions_ts.index("export const LOCAL_AREAS"):]
    block = block[: block.index("\n];")]

    def haversine(lat1, lng1, lat2, lng2):
        rad = math.radians
        h = (
            math.sin(rad(lat2 - lat1) / 2) ** 2
            + math.cos(rad(lat1)) * math.cos(rad(lat2))
            * math.sin(rad(lng2 - lng1) / 2) ** 2
        )
        return 2 * 6371 * math.asin(math.sqrt(h))

    areas = re.split(r'\{\s*\n\s*id: "', block)[1:]
    assert len(areas) == len(snap.LOCAL_AREAS)
    for area_src, (area_id, currency, locations) in zip(areas, snap.LOCAL_AREAS):
        assert area_src.split('"')[0] == area_id
        centre = re.search(r"centre: \{ lat: ([\d.-]+), lng: ([\d.-]+) \}", area_src)
        radius = float(re.search(r"radiusKm: ([\d.]+)", area_src).group(1))
        cur = re.search(r'currency: ("[A-Z]+"|null)', area_src).group(1)
        assert (None if cur == "null" else cur.strip('"')) == currency
        expected_locations: list[str] = []
        for lat, lng, board_locations in re.findall(
            r'\{ town: "[^"]+", lat: ([\d.-]+), lng: ([\d.-]+), '
            r"boardLocations: \[([^\]]*)\] \}",
            area_src,
        ):
            if haversine(
                float(centre.group(1)), float(centre.group(2)),
                float(lat), float(lng),
            ) <= radius:
                expected_locations += re.findall(r'"([^"]+)"', board_locations)
        assert expected_locations == locations


def test_publish_writes_versioned_then_latest(tmp_path) -> None:
    store = snap.LocalDirStore(root=tmp_path)
    result = snap.publish_snapshot(
        store, pools=_pools(), facets=_facets(), generated_at=NOW
    )
    assert result.total_rows == 24 * 3
    latest = json.loads(store.get(snap.HOMEPAGE_LATEST_KEY))
    assert latest["kind"] == "homepage"
    assert latest["captured_at_max"] == "2026-12-23T13:05:00+00:00"
    assert latest["pools"]["na:Corn"][0]["company_name"] == "Example Grain"
    assert store.get(result.homepage_key) == store.get(snap.HOMEPAGE_LATEST_KEY)
    facets = json.loads(store.get(snap.FACETS_LATEST_KEY))
    assert facets["facets"]["commodities"] == ["Corn", "Soybeans"]


def test_empty_core_pool_never_replaces_last_good(tmp_path) -> None:
    store = snap.LocalDirStore(root=tmp_path)
    snap.publish_snapshot(store, pools=_pools(), facets=_facets(), generated_at=NOW)
    before = store.get(snap.HOMEPAGE_LATEST_KEY)
    bad = _pools()
    bad["na:Corn"] = []
    with pytest.raises(snap.SnapshotValidationError):
        snap.publish_snapshot(store, pools=bad, facets=_facets(), generated_at=NOW)
    assert store.get(snap.HOMEPAGE_LATEST_KEY) == before


def test_capture_regression_and_row_collapse_rejected(tmp_path) -> None:
    store = snap.LocalDirStore(root=tmp_path)
    snap.publish_snapshot(store, pools=_pools(10), facets=_facets(), generated_at=NOW)
    with pytest.raises(snap.SnapshotValidationError, match="regression"):
        snap.publish_snapshot(
            store,
            pools=_pools(10, captured_at="2026-12-22T13:05:00+00:00"),
            facets=_facets(),
            generated_at=NOW,
        )
    with pytest.raises(snap.SnapshotValidationError, match="collapse"):
        snap.publish_snapshot(
            store, pools=_pools(1), facets=_facets(), generated_at=NOW
        )


def test_failed_upload_leaves_latest_untouched(tmp_path) -> None:
    store = snap.LocalDirStore(root=tmp_path)
    snap.publish_snapshot(store, pools=_pools(), facets=_facets(), generated_at=NOW)
    before = store.get(snap.HOMEPAGE_LATEST_KEY)

    class FailingStore:
        def __init__(self, inner):
            self.inner = inner
            self.puts = 0

        def get(self, key):
            return self.inner.get(key)

        def put(self, key, body, *, cache_control):
            self.puts += 1
            if key == snap.HOMEPAGE_LATEST_KEY:
                raise RuntimeError("simulated R2 outage")
            self.inner.put(key, body, cache_control=cache_control)

    with pytest.raises(RuntimeError):
        snap.publish_snapshot(
            FailingStore(store), pools=_pools(4), facets=_facets(), generated_at=NOW
        )
    assert store.get(snap.HOMEPAGE_LATEST_KEY) == before


def test_r2_store_signs_and_puts_via_transport() -> None:
    calls = []

    def fake_transport(method, url, headers, body):
        calls.append((method, url, headers, body))
        return 200, b""

    store = snap.R2Store(
        account_id="acct123",
        bucket="grainbids-snapshots",
        access_key_id="AKIDEXAMPLE",
        secret_access_key="test-secret-not-real",
        transport=fake_transport,
    )
    assert store.configured
    store.put("snapshots/x.json", b"{}", cache_control="public")
    method, url, headers, body = calls[0]
    assert method == "PUT"
    assert url == (
        "https://acct123.r2.cloudflarestorage.com"
        "/grainbids-snapshots/snapshots/x.json"
    )
    assert headers["Authorization"].startswith(
        "AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/"
    )
    assert "/auto/s3/aws4_request" in headers["Authorization"]
    assert "test-secret-not-real" not in json.dumps(headers)


def test_cache_headers_align_to_ingestion_boundaries() -> None:
    # 08:00 Toronto (13:00 UTC EST) -> s-maxage to 10:00 Toronto = 7200.
    header = snap.latest_cache_control(datetime(2026, 12, 23, 13, tzinfo=timezone.utc))
    assert "s-maxage=7200" in header
    assert "stale-if-error=86400" in header


def test_egress_estimate_arithmetic() -> None:
    est = snap.egress_estimate(
        homepage_bytes=800_000, facets_bytes=200_000,
        reads_per_day_scenarios=(100,),
    )
    assert est["board_bytes"] == 1_000_000
    # Before: 1 MB x 100 full re-reads/day x 30 days = 3 GB/month.
    assert est["before_gb_per_month_by_full_rereads_per_day"][100] == pytest.approx(3.0)
    # After: 1 MB x 2 publishes/day x 30 days = 0.06 GB/month.
    assert est["after_gb_per_month"] == pytest.approx(0.06)
