"""Aggregated homepage preview batch (speed pass).

The homepage used to fire 24 parallel preview requests per load.
POST /preview-batch computes the named pools in one request and
serves repeats from the 5-minute single-flight payload cache.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.api.routes.normalized_prices as np_route  # noqa: E402


def _body() -> np_route.PreviewBatchBody:
    return np_route.PreviewBatchBody(
        requests=[
            np_route.PreviewBatchRequest(key="na:Corn", commodity="Corn", limit=60),
            np_route.PreviewBatchRequest(
                key="usd:Corn", commodity="Corn", currency="usd", limit=200
            ),
        ]
    )


def test_preview_batch_computes_once_then_serves_cache(monkeypatch) -> None:
    np_route._payload_cache.clear()
    calls: list[dict] = []

    def fake_load(**kwargs):
        calls.append(kwargs)
        return [{"commodity": kwargs["commodity"], "currency": kwargs["currency"]}]

    monkeypatch.setattr(np_route, "_load_preview_payload", fake_load)
    context = SimpleNamespace(org_id=uuid.uuid4())

    first = np_route.preview_batch(_body(), context=context, db=object())
    second = np_route.preview_batch(_body(), context=context, db=object())

    assert first == second
    assert set(first["pools"]) == {"na:Corn", "usd:Corn"}
    # Currency normalized to upper case before hitting the loader.
    assert first["pools"]["usd:Corn"][0]["currency"] == "USD"
    # Two pools computed on the first call, zero on the cached second.
    assert len(calls) == 2


def test_preview_batch_rejects_duplicate_keys() -> None:
    body = np_route.PreviewBatchBody(
        requests=[
            np_route.PreviewBatchRequest(key="na:Corn", commodity="Corn"),
            np_route.PreviewBatchRequest(key="na:Corn", commodity="Corn"),
        ]
    )
    context = SimpleNamespace(org_id=uuid.uuid4())
    with pytest.raises(HTTPException) as excinfo:
        np_route.preview_batch(body, context=context, db=object())
    assert excinfo.value.status_code == 422


def test_price_refresh_ttl_runs_to_post_ingestion_boundary():
    from datetime import datetime, timezone

    from app.api.routes.normalized_prices import _seconds_until_next_price_refresh

    # 08:00 Toronto (13:00 UTC, EST) -> expires 10:00 Toronto.
    assert _seconds_until_next_price_refresh(datetime(2026, 12, 23, 13, tzinfo=timezone.utc)) == 7200
    # 16:00 Toronto -> expires 17:00 Toronto.
    assert _seconds_until_next_price_refresh(datetime(2026, 12, 23, 21, tzinfo=timezone.utc)) == 3600
    # Overnight is capped at 12h, never the old 30 minutes.
    assert _seconds_until_next_price_refresh(datetime(2026, 12, 23, 0, tzinfo=timezone.utc)) == 43200


def test_cache_serves_saved_until_ingestion_lands_new_captures(monkeypatch):
    from datetime import datetime, timezone

    from app.api.routes import normalized_prices as np

    calls = []
    monkeypatch.setattr(np, "_ingestion_finished_since", lambda db, built: False)
    np._payload_cache.clear()
    first = np._cached_payload(("t",), lambda: calls.append(1) or {"rows": [1]}, db=object())
    # Expire it; no new captures -> saved copy, producer not re-run.
    expiry, payload, built = np._payload_cache[("t",)]
    np._payload_cache[("t",)] = (0.0, payload, built)
    assert np._cached_payload(("t",), lambda: calls.append(2) or {"rows": [2]}, db=object()) == first
    assert calls == [1]
    # New captures landed -> refresh.
    monkeypatch.setattr(np, "_ingestion_finished_since", lambda db, built: True)
    np._payload_cache[("t",)] = (0.0, payload, built)
    assert np._cached_payload(("t",), lambda: {"rows": [2]}, db=object()) == {"rows": [2]}
    np._payload_cache.clear()
