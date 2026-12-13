"""Homepage Live Price Preview load fix (2026-12-12).

Live evidence: one warm preview query took ~29s, facets 502'd after
~69s, and the homepage fired 12 preview variants in parallel — every
request timed out and the table rendered 0 rows. Root cause: the
freshness rule was per-row correlated subqueries plus a JSONB
extraction over the whole price history, repeated per request.

These tests pin:
* the eligible-snapshot set computed once (cached, single-flight)
  matches the old correlated freshness semantics exactly;
* the multi-location filter parsing used to replace the 12-request
  fan-out with one request;
* the payload cache used for facets.
"""

from __future__ import annotations

import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import JSON, create_engine  # noqa: E402
from sqlalchemy.dialects.postgresql import JSONB  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

import app.api.routes.normalized_prices as np_route  # noqa: E402
from app.models.commodity import Commodity  # noqa: E402
from app.models.ingestion_run import IngestionRun  # noqa: E402
from app.models.organization import Organization  # noqa: E402
from app.models.price_snapshot import PriceSnapshot  # noqa: E402
from app.models.source import Source  # noqa: E402

ORG_ID = uuid.uuid4()
NOW = datetime(2026, 12, 12, 19, 0, tzinfo=timezone.utc)


def _make_engine(models):
    engine = create_engine("sqlite://")
    for model in models:
        table = model.__table__
        for column in table.c:
            if isinstance(column.type, JSONB):
                column.type = JSON()
        table.create(bind=engine)
    return engine


def _seed(session: Session) -> dict[str, uuid.UUID]:
    """Three sources covering the freshness branches.

    * ``auto``: no run ids — only its latest snapshot is eligible.
    * ``file``: two completed runs, two chunk snapshots each — both
      chunks of the latest run are eligible, older run is not.
    * ``orphan``: latest snapshot stamped with a run that never
      completed — nothing is eligible (matches correlated semantics).
    """
    commodity_id = uuid.uuid4()
    session.add(Organization(id=ORG_ID, name="Load Org"))
    session.add(Commodity(id=commodity_id, name="Corn"))
    ids: dict[str, uuid.UUID] = {}
    sources: dict[str, uuid.UUID] = {}
    for name, source_type in (("auto", "automated"), ("file", "file"), ("orphan", "file")):
        source_id = uuid.uuid4()
        sources[name] = source_id
        session.add(
            Source(id=source_id, org_id=ORG_ID, name=name, source_type=source_type)
        )

    def snapshot(key: str, source: str, hours_ago: int, run_id: uuid.UUID | None) -> None:
        snapshot_id = uuid.uuid4()
        ids[key] = snapshot_id
        payload = {"ingestion_run_id": str(run_id)} if run_id else {"rows": []}
        session.add(
            PriceSnapshot(
                id=snapshot_id,
                source_id=sources[source],
                commodity_id=commodity_id,
                captured_at=NOW - timedelta(hours=hours_ago),
                raw_payload_json=payload,
            )
        )

    def run(key: str, source: str, hours_ago: int, status: str) -> uuid.UUID:
        run_id = uuid.uuid4()
        ids[key] = run_id
        session.add(
            IngestionRun(
                id=run_id,
                source_name=source,
                source_identifier=f"{source}-file",
                started_at=NOW - timedelta(hours=hours_ago),
                completed_at=NOW - timedelta(hours=hours_ago - 1) if status == "completed" else None,
                status=status,
            )
        )
        return run_id

    snapshot("auto_old", "auto", 30, None)
    snapshot("auto_latest", "auto", 2, None)

    run1 = run("file_run1", "file", 50, "completed")
    run2 = run("file_run2", "file", 5, "completed")
    snapshot("file_run1_a", "file", 49, run1)
    snapshot("file_run1_b", "file", 49, run1)
    snapshot("file_run2_a", "file", 4, run2)
    snapshot("file_run2_b", "file", 4, run2)

    orphan_run = run("orphan_run", "orphan", 3, "running")
    snapshot("orphan_old", "orphan", 40, None)
    snapshot("orphan_latest", "orphan", 2, orphan_run)

    session.commit()
    return ids


def test_fresh_snapshot_ids_match_correlated_semantics() -> None:
    engine = _make_engine([Organization, Source, Commodity, PriceSnapshot, IngestionRun])
    session = Session(bind=engine)
    try:
        ids = _seed(session)
        eligible = set(np_route._compute_fresh_snapshot_ids(session, ORG_ID))
        assert eligible == {
            ids["auto_latest"],
            ids["file_run2_a"],
            ids["file_run2_b"],
        }
    finally:
        session.close()


def test_fresh_snapshot_ids_cached_per_org(monkeypatch) -> None:
    np_route._fresh_snapshot_cache.clear()
    calls = {"count": 0}

    def fake_compute(db, org_id):
        calls["count"] += 1
        return (uuid.UUID(int=1),)

    monkeypatch.setattr(np_route, "_compute_fresh_snapshot_ids", fake_compute)
    try:
        first = np_route._fresh_snapshot_ids(object(), ORG_ID)  # type: ignore[arg-type]
        second = np_route._fresh_snapshot_ids(object(), ORG_ID)  # type: ignore[arg-type]
        assert first == second == (uuid.UUID(int=1),)
        assert calls["count"] == 1
    finally:
        np_route._fresh_snapshot_cache.clear()


def test_parse_locations() -> None:
    assert np_route._parse_locations(None) is None
    assert np_route._parse_locations("") is None
    assert np_route._parse_locations("Winchester, Kars ,, Prescott") == [
        "Winchester",
        "Kars",
        "Prescott",
    ]


def test_build_filters_locations_or() -> None:
    filters = np_route._build_filters(
        commodity=None,
        location=None,
        source_name=None,
        region=None,
        captured_date=None,
        locations=["Winchester", "Kars"],
    )
    assert len(filters) == 1
    compiled = str(filters[0].compile(compile_kwargs={"literal_binds": True}))
    assert "Winchester" in compiled
    assert "Kars" in compiled
    assert " OR " in compiled.upper()


def test_cached_payload_single_flight_and_copy() -> None:
    np_route._payload_cache.clear()
    calls = {"count": 0}

    def producer() -> dict:
        calls["count"] += 1
        return {"rows": [1, 2, 3]}

    try:
        first = np_route._cached_payload(("facets", ORG_ID), producer)
        first["rows"].append(99)
        second = np_route._cached_payload(("facets", ORG_ID), producer)
        assert calls["count"] == 1
        assert second == {"rows": [1, 2, 3]}
    finally:
        np_route._payload_cache.clear()
