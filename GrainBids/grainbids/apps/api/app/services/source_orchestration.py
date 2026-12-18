from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from multiprocessing import get_context
import os
import queue
from dataclasses import dataclass
from datetime import datetime, timezone
import io
import time
import uuid

import pandas as pd
from sqlalchemy import and_, desc, func, select
from sqlalchemy.orm import Session

from app.models.commodity import Commodity
from app.models.ingestion_run import IngestionRun
from app.models.normalized_price import NormalizedPrice
from app.models.price_snapshot import PriceSnapshot
from app.models.source import Source
from app.services.alert_evaluator import evaluate_alert_rules_for_snapshot
from app.services.source_health import minutes_since, record_source_health_snapshot, update_source_health_state
from app.services.source_registry import fetch_with_adapter, get_adapter, list_adapters, list_pilot_adapter_keys
from app.services.source_toggles import disabled_adapter_keys, is_adapter_enabled
from app.services.upload_csv import process_csv_upload


@dataclass
class SeedSourcesResult:
    created: int
    # Adapter keys in the requested scope whose [sources] toggle is off.
    # They were not seeded; the admin can see them in the seed response.
    skipped_disabled: list[str]


@dataclass
class RefreshExecutionResult:
    source_id: uuid.UUID
    source_name: str
    status: str
    attempts: int
    duration_ms: int | None
    row_count: int | None
    created_alert_count: int
    deduped_alert_count: int
    error_message: str | None


# Bounded fetch parallelism for the scheduled poll. Fetching is the
# slow part (one subprocess per source, up to timeout_seconds each,
# with retries), and 212 sources fetched one at a time cannot finish
# inside the workflow's 60-minute cap. Workers ONLY fetch/parse: they
# never touch the database. All DB writes happen serially on the
# calling thread through the single session it already holds, so the
# poll still uses exactly one pooled connection no matter how many
# fetch workers run (Supabase session pool is the tight constraint).
# 6 is deliberately modest: several adapters launch headless
# Chromium, and the GitHub runner has 4 vCPUs.
DEFAULT_FETCH_WORKERS = 6
MAX_FETCH_WORKERS = 16


@dataclass
class _FetchAttemptOutcome:
    attempt: int
    dataframe: pd.DataFrame | None
    error_message: str | None
    duration_ms: int | None
    row_count: int | None


@dataclass
class _SourceFetchOutcome:
    adapter_key: str
    max_attempts: int
    timeout_seconds: int
    attempts: list[_FetchAttemptOutcome]


def _fetch_source_with_retries(
    *,
    source_name: str,
    adapter_key: str,
    max_attempts: int,
    timeout_seconds: int,
    backoff_seconds: float = 2.0,
) -> _SourceFetchOutcome:
    """Fetch one source with the existing retry/backoff policy.

    No database access: safe to run on a worker thread. Each attempt
    is bounded by _fetch_with_timeout, which terminates the fetch
    subprocess at timeout_seconds, so one slow source occupies one
    worker for at most max_attempts * timeout_seconds + backoff.
    """
    attempts: list[_FetchAttemptOutcome] = []
    backoff = backoff_seconds
    for attempt in range(1, max_attempts + 1):
        print(
            f"[SOURCE] start name={source_name} adapter={adapter_key} "
            f"attempt={attempt}/{max_attempts} timeout={timeout_seconds}s"
        )
        started = time.perf_counter()
        try:
            df = _fetch_with_timeout(adapter_key, timeout_seconds=timeout_seconds)
            duration_ms = int((time.perf_counter() - started) * 1000)
            row_count = int(len(df.index))
            if row_count == 0:
                raise ValueError("source returned no rows")
        except Exception as exc:  # noqa: BLE001 - recorded per attempt below
            duration_ms = int((time.perf_counter() - started) * 1000)
            attempts.append(
                _FetchAttemptOutcome(
                    attempt=attempt,
                    dataframe=None,
                    error_message=str(exc),
                    duration_ms=duration_ms,
                    row_count=None,
                )
            )
            print(
                f"[SOURCE] fail name={source_name} adapter={adapter_key} "
                f"attempt={attempt}/{max_attempts} error={exc}"
            )
            if attempt < max_attempts:
                time.sleep(backoff)
                backoff = min(backoff * 2, 30)
            continue
        attempts.append(
            _FetchAttemptOutcome(
                attempt=attempt,
                dataframe=df,
                error_message=None,
                duration_ms=duration_ms,
                row_count=row_count,
            )
        )
        break
    return _SourceFetchOutcome(
        adapter_key=adapter_key,
        max_attempts=max_attempts,
        timeout_seconds=timeout_seconds,
        attempts=attempts,
    )


def _failed_fetch_outcome(
    *, adapter_key: str, max_attempts: int, timeout_seconds: int, error_message: str
) -> _SourceFetchOutcome:
    return _SourceFetchOutcome(
        adapter_key=adapter_key,
        max_attempts=max_attempts,
        timeout_seconds=timeout_seconds,
        attempts=[
            _FetchAttemptOutcome(
                attempt=1,
                dataframe=None,
                error_message=error_message,
                duration_ms=None,
                row_count=None,
            )
        ],
    )


def _write_fetch_outcome(
    db: Session,
    *,
    source: Source,
    commodity_id: uuid.UUID,
    trigger_type: str,
    outcome: _SourceFetchOutcome,
) -> RefreshExecutionResult:
    """Persist a fetch outcome: one IngestionRun + health update per
    attempt, exactly as the old interleaved loop recorded them.

    Must only be called from the thread that owns ``db``; the poll
    calls it serially so DB writes never overlap.
    """
    last_error: str | None = None
    duration_ms: int | None = None
    row_count: int | None = None
    created_alert_count = 0
    deduped_alert_count = 0

    for attempt_outcome in outcome.attempts:
        attempt = attempt_outcome.attempt
        duration_ms = attempt_outcome.duration_ms
        row_count = attempt_outcome.row_count
        run = IngestionRun(
            source_name=source.name,
            source_identifier=outcome.adapter_key,
            trigger_type=trigger_type,
            attempt_number=attempt,
            max_attempts=outcome.max_attempts,
            started_at=datetime.now(timezone.utc),
            status="running",
        )
        db.add(run)
        db.commit()
        db.refresh(run)

        status = "failed"
        schema_drift_count = 0
        parse_success_rate: float | None = 0.0
        if attempt_outcome.dataframe is None:
            last_error = attempt_outcome.error_message
            schema_drift_count = 1
        else:
            df = attempt_outcome.dataframe
            try:
                headers = [str(col) for col in df.columns.tolist()]
                rows = df.to_dict(orient="records")
                normalized_headers = {header.strip().lower() for header in headers}
                required = {"location", "commodity"}
                if not required.issubset(normalized_headers):
                    schema_drift_count = 1
                    parse_success_rate = 0.0

                upload = process_csv_upload(
                    db,
                    source_id=source.id,
                    commodity_id=commodity_id,
                    file_name=f"{outcome.adapter_key}_{datetime.now(timezone.utc).date()}.csv",
                    content_type="text/csv",
                    payload=_to_csv_bytes(rows, headers),
                )
                parse_success_rate = upload.parse_success_rate
                alert_eval = evaluate_alert_rules_for_snapshot(db, snapshot_id=upload.snapshot_id)
                created_alert_count = alert_eval.created_alerts
                deduped_alert_count = alert_eval.deduped_alerts
                status = "completed"
                run.raw_row_count = row_count
                run.normalized_row_count = upload.inserted_rows
                run.created_alert_count = created_alert_count
                run.deduped_alert_count = deduped_alert_count
                run.duplicate_key_count = upload.duplicate_key_count
                run.rejected_row_count = upload.rejected_row_count
                run.missing_required_count = upload.missing_required_count
                run.row_reject_reasons_json = upload.row_reject_reasons
                print(
                    f"[SOURCE] done name={source.name} adapter={outcome.adapter_key} status=completed "
                    f"rows={row_count} inserted={upload.inserted_rows} duration_ms={duration_ms}"
                )
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                run = db.execute(select(IngestionRun).where(IngestionRun.id == run.id)).scalar_one()
                last_error = str(exc)
                status = "failed"
                parse_success_rate = 0.0
                schema_drift_count = max(schema_drift_count, 1)
                print(
                    f"[SOURCE] fail name={source.name} adapter={outcome.adapter_key} "
                    f"attempt={attempt}/{outcome.max_attempts} error={last_error}"
                )

        run.status = status
        run.duration_ms = duration_ms
        run.parse_success_rate = parse_success_rate
        run.schema_drift_count = schema_drift_count
        run.error_message = last_error if status == "failed" else None
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(run)

        update_source_health_state(
            db,
            source=source,
            status=status,
            latency_ms=duration_ms,
            error_message=last_error if status == "failed" else None,
        )
        record_source_health_snapshot(
            db,
            source=source,
            status=status,
            latency_ms=duration_ms,
            parse_success_rate=parse_success_rate,
            schema_drift_count=schema_drift_count,
        )

        if status == "completed":
            return RefreshExecutionResult(
                source_id=source.id,
                source_name=source.name,
                status="completed",
                attempts=attempt,
                duration_ms=duration_ms,
                row_count=row_count,
                created_alert_count=created_alert_count,
                deduped_alert_count=deduped_alert_count,
                error_message=None,
            )

    return RefreshExecutionResult(
        source_id=source.id,
        source_name=source.name,
        status="failed",
        attempts=outcome.attempts[-1].attempt if outcome.attempts else outcome.max_attempts,
        duration_ms=duration_ms,
        row_count=row_count,
        created_alert_count=created_alert_count,
        deduped_alert_count=deduped_alert_count,
        error_message=last_error,
    )


def run_source_refresh(
    db: Session,
    *,
    source: Source,
    commodity_id: uuid.UUID,
    trigger_type: str = "manual",
) -> RefreshExecutionResult:
    adapter = get_adapter(source.adapter_key or source.name.strip().lower())
    outcome = _fetch_source_with_retries(
        source_name=source.name,
        adapter_key=adapter.key,
        max_attempts=max(1, source.max_retries + 1),
        timeout_seconds=max(15, source.timeout_seconds),
    )
    return _write_fetch_outcome(
        db,
        source=source,
        commodity_id=commodity_id,
        trigger_type=trigger_type,
        outcome=outcome,
    )


def list_sources_with_health(
    db: Session,
    *,
    org_id: uuid.UUID | None = None,
    include_logical_file_sources: bool = True,
) -> list[dict]:
    query = select(Source).order_by(Source.name.asc())
    if org_id is not None:
        query = query.where(Source.org_id == org_id)
    rows = db.execute(query).scalars().all()
    now = datetime.now(timezone.utc)
    latest_run_by_source = _load_latest_run_by_source_name(db, org_id=org_id)
    success_run_counts = _load_completed_run_counts(db, org_id=org_id)
    pilot_keys = set(list_pilot_adapter_keys())
    output: list[dict] = []
    for source in rows:
        stale_age_minutes = minutes_since(source.last_success_at, now)
        poll_minutes = source.polling_interval_minutes or 15
        is_stale = stale_age_minutes is None or stale_age_minutes > poll_minutes * 2
        latest_run = latest_run_by_source.get(source.name)
        successful_run_count = int(success_run_counts.get(source.name, 0))
        promotion_status = _promotion_status(
            source=source,
            successful_run_count=successful_run_count,
            pilot_keys=pilot_keys,
        )
        output.append(
            {
                "id": str(source.id),
                "name": source.name,
                "adapter_key": source.adapter_key,
                "source_type": source.source_type,
                "region": source.region,
                "is_active": source.is_active,
                "polling_interval_minutes": source.polling_interval_minutes,
                "timeout_seconds": source.timeout_seconds,
                "max_retries": source.max_retries,
                "last_polled_at": source.last_polled_at.isoformat() if source.last_polled_at else None,
                "last_success_at": source.last_success_at.isoformat() if source.last_success_at else None,
                "last_error_at": source.last_error_at.isoformat() if source.last_error_at else None,
                "consecutive_failures": source.consecutive_failures,
                "latest_error_message": source.latest_error_message,
                "ingestion_latency_ms": source.last_ingestion_latency_ms,
                "stale_age_minutes": stale_age_minutes,
                "is_stale": is_stale,
                "confidence_score": float(source.confidence_score) if source.confidence_score is not None else None,
                "latest_run_status": latest_run.status if latest_run else None,
                "latest_parse_success_rate": float(latest_run.parse_success_rate) if latest_run and latest_run.parse_success_rate is not None else None,
                "latest_schema_drift_count": latest_run.schema_drift_count if latest_run else None,
                "latest_duplicate_key_count": latest_run.duplicate_key_count if latest_run else None,
                "latest_rejected_row_count": latest_run.rejected_row_count if latest_run else None,
                "latest_missing_required_count": latest_run.missing_required_count if latest_run else None,
                "latest_row_reject_reasons": latest_run.row_reject_reasons_json if latest_run else None,
                "successful_run_count": successful_run_count,
                "promotion_status": promotion_status,
                "can_refresh": source.source_type == "automated",
            }
        )
    if include_logical_file_sources:
        output.extend(_build_file_logical_source_rows(db, rows=rows, now=now))
    return output


def build_sla_summary(db: Session, *, org_id: uuid.UUID | None = None) -> dict:
    now = datetime.now(timezone.utc)
    source_query = select(Source).where(Source.is_active.is_(True))
    if org_id is not None:
        source_query = source_query.where(Source.org_id == org_id)
    sources = db.execute(source_query).scalars().all()
    source_rows = list_sources_with_health(db, org_id=org_id, include_logical_file_sources=False)
    fresh = sum(1 for row in source_rows if row["is_active"] and not row["is_stale"])
    stale = sum(1 for row in source_rows if row["is_active"] and row["is_stale"])
    failing = sum(1 for row in source_rows if row["is_active"] and int(row["consecutive_failures"] or 0) > 0)
    failing_sources = [
        {
            "id": row["id"],
            "name": row["name"],
            "consecutive_failures": row["consecutive_failures"],
            "latest_error_message": row["latest_error_message"],
        }
        for row in source_rows
        if row["is_active"] and int(row["consecutive_failures"] or 0) > 0
    ]

    run_query = select(IngestionRun).order_by(desc(IngestionRun.started_at)).limit(1)
    if org_id is not None:
        run_query = (
            select(IngestionRun)
            .join(Source, Source.name == IngestionRun.source_name)
            .where(Source.org_id == org_id)
            .order_by(desc(IngestionRun.started_at))
            .limit(1)
        )
    last_run = db.execute(run_query).scalar_one_or_none()
    success_query = (
        select(IngestionRun)
        .where(IngestionRun.status == "completed")
        .order_by(desc(IngestionRun.started_at))
        .limit(1)
    )
    if org_id is not None:
        source_names = db.execute(select(Source.name).where(Source.org_id == org_id)).scalars().all()
        if source_names:
            success_query = success_query.where(IngestionRun.source_name.in_(source_names))
        else:
            success_query = success_query.where(IngestionRun.id.is_(None))
    last_successful_run = db.execute(success_query).scalar_one_or_none()

    return {
        "generated_at": now.isoformat(),
        "active_sources": len(sources),
        "fresh_sources": fresh,
        "stale_sources": stale,
        "failing_sources": failing,
        "last_ingestion_run": {
            "id": str(last_run.id),
            "status": last_run.status,
            "started_at": last_run.started_at.isoformat() if last_run.started_at else None,
            "completed_at": last_run.completed_at.isoformat() if last_run.completed_at else None,
        } if last_run else None,
        "last_successful_ingestion_run": {
            "id": str(last_successful_run.id),
            "status": last_successful_run.status,
            "started_at": last_successful_run.started_at.isoformat() if last_successful_run.started_at else None,
            "completed_at": last_successful_run.completed_at.isoformat() if last_successful_run.completed_at else None,
        } if last_successful_run else None,
        "failing_source_rows": failing_sources,
    }


def list_due_sources(db: Session, *, now: datetime | None = None) -> list[Source]:
    # Cycle 19: scheduled polling covers every active automated source
    # that is due — not just the pilot allowlist. The pilot set still
    # gates promotion status (see _promotion_status) and remains the
    # default seed scope (POST /api/sources/seed defaults to pilot),
    # so existing deployments are unaffected until an admin explicitly
    # seeds scope=all. Before this change, poll_due_sources could only
    # ever reach the 5 pilot adapters while the registry held 93.
    current = now or datetime.now(timezone.utc)
    rows = db.execute(
        select(Source).where(
            and_(
                Source.is_active.is_(True),
                Source.source_type == "automated",
                (Source.next_poll_at.is_(None) | (Source.next_poll_at <= current)),
            )
        )
    ).scalars().all()
    # Cycle 20: defence in depth — a Source row seeded before its
    # [sources] toggle was turned off must not keep polling. The toggle
    # check lives here (where the due list is built), not inside the
    # per-source fetch subprocess, so a disabled adapter never reaches
    # run_source_refresh at all. Missing toggle = enabled.
    return [
        row
        for row in rows
        if is_adapter_enabled(row.adapter_key or row.name.strip().lower())
    ]


def _resolve_fetch_workers(max_fetch_workers: int | None) -> int:
    if max_fetch_workers is None:
        raw = os.environ.get("INGESTION_FETCH_WORKERS", "").strip()
        try:
            max_fetch_workers = int(raw) if raw else DEFAULT_FETCH_WORKERS
        except ValueError:
            max_fetch_workers = DEFAULT_FETCH_WORKERS
    return max(1, min(MAX_FETCH_WORKERS, int(max_fetch_workers)))


def poll_due_sources(
    db: Session,
    *,
    commodity_id: uuid.UUID,
    now: datetime | None = None,
    max_fetch_workers: int | None = None,
) -> list[RefreshExecutionResult]:
    """Poll every due source: fetches overlap on a bounded worker
    pool, DB writes stay serial on this thread/session.

    A bounded in-flight window (one fetch per worker) also bounds
    how many fetched DataFrames are held in memory at once. Results
    are returned in due-source order regardless of completion order.
    One source failing, timing out, or even crashing its worker
    never stops the remaining sources from being attempted; only a
    systemic failure (every write failing) raises, preserving the
    poll job's exit-code contract.
    """
    due_sources = list_due_sources(db, now=now)
    workers = _resolve_fetch_workers(max_fetch_workers)
    print(f"[POLL] due_sources={len(due_sources)} fetch_workers={workers}")
    results: list[RefreshExecutionResult | None] = [None] * len(due_sources)
    if not due_sources:
        print("[POLL] complete sources=0 failures=0")
        return []

    write_failures = 0
    pending = iter(enumerate(due_sources))
    in_flight: dict = {}

    def submit_next(executor: ThreadPoolExecutor) -> bool:
        try:
            index, source = next(pending)
        except StopIteration:
            return False
        adapter_key = source.adapter_key or source.name.strip().lower()
        max_attempts = max(1, source.max_retries + 1)
        timeout_seconds = max(15, source.timeout_seconds)
        print(
            f"[POLL] source={index + 1}/{len(due_sources)} "
            f"name={source.name} adapter={adapter_key}"
        )
        future = executor.submit(
            _fetch_source_with_retries,
            source_name=source.name,
            adapter_key=adapter_key,
            max_attempts=max_attempts,
            timeout_seconds=timeout_seconds,
        )
        # Generous hard deadline on top of the per-attempt subprocess
        # timeout: a worker that somehow outlives it is abandoned
        # (its fetch subprocess is already timeout-terminated) and
        # the source is recorded as failed instead of stalling the
        # whole poll.
        deadline = time.monotonic() + max_attempts * (timeout_seconds + 15) + 90
        in_flight[future] = (index, source, adapter_key, max_attempts, timeout_seconds, deadline)
        return True

    def record(index: int, source: Source, outcome: _SourceFetchOutcome) -> None:
        nonlocal write_failures
        try:
            result = _write_fetch_outcome(
                db,
                source=source,
                commodity_id=commodity_id,
                trigger_type="scheduled",
                outcome=outcome,
            )
        except Exception as exc:  # noqa: BLE001 - isolate per source
            db.rollback()
            write_failures += 1
            print(f"[POLL] write_failed name={source.name} error={exc!r}")
            result = RefreshExecutionResult(
                source_id=source.id,
                source_name=source.name,
                status="failed",
                attempts=outcome.attempts[-1].attempt if outcome.attempts else outcome.max_attempts,
                duration_ms=None,
                row_count=None,
                created_alert_count=0,
                deduped_alert_count=0,
                error_message=f"write failed: {exc}",
            )
        results[index] = result
        print(
            f"[POLL] source_done name={result.source_name} status={result.status} "
            f"attempts={result.attempts} duration_ms={result.duration_ms} rows={result.row_count}"
        )

    executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="source-fetch")
    try:
        for _ in range(min(workers, len(due_sources))):
            submit_next(executor)
        while in_flight:
            done, _ = wait(in_flight, timeout=5, return_when=FIRST_COMPLETED)
            now_mono = time.monotonic()
            for future in list(in_flight):
                index, source, adapter_key, max_attempts, timeout_seconds, deadline = in_flight[future]
                if future in done:
                    del in_flight[future]
                    try:
                        outcome = future.result()
                    except Exception as exc:  # noqa: BLE001 - worker crashed
                        outcome = _failed_fetch_outcome(
                            adapter_key=adapter_key,
                            max_attempts=max_attempts,
                            timeout_seconds=timeout_seconds,
                            error_message=f"fetch worker failed: {exc!r}",
                        )
                    record(index, source, outcome)
                    submit_next(executor)
                elif now_mono > deadline:
                    del in_flight[future]
                    future.cancel()
                    print(f"[POLL] source_deadline_exceeded name={source.name} adapter={adapter_key}")
                    record(
                        index,
                        source,
                        _failed_fetch_outcome(
                            adapter_key=adapter_key,
                            max_attempts=max_attempts,
                            timeout_seconds=timeout_seconds,
                            error_message="source fetch exceeded overall deadline",
                        ),
                    )
                    submit_next(executor)
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

    if write_failures == len(due_sources):
        raise RuntimeError(
            f"all {write_failures} source writes failed; treating as systemic poll failure"
        )
    final = [result for result in results if result is not None]
    print(f"[POLL] complete sources={len(final)} failures={sum(1 for r in final if r.status != 'completed')}")
    return final


def _fetch_with_timeout(adapter_key: str, *, timeout_seconds: int) -> pd.DataFrame:
    adapter = get_adapter(adapter_key)
    ctx = get_context("spawn")
    result_queue = ctx.Queue(maxsize=1)
    process = ctx.Process(target=_fetch_with_timeout_worker, args=(result_queue, adapter), daemon=True)
    process.start()
    try:
        try:
            status, payload = result_queue.get(timeout=timeout_seconds)
        except queue.Empty as exc:
            process.terminate()
            process.join(timeout=5)
            raise TimeoutError(f"source fetch timed out after {timeout_seconds}s") from exc

        process.join(timeout=5)
        if status == "ok":
            if isinstance(payload, pd.DataFrame):
                return payload
            raise TypeError(f"Unexpected payload type from source worker for {adapter.key}: {type(payload)!r}")
        raise RuntimeError(str(payload))
    finally:
        if process.is_alive():
            process.terminate()
        process.join(timeout=5)


def _fetch_with_timeout_worker(result_queue, adapter) -> None:
    try:
        df = fetch_with_adapter(adapter)
        result_queue.put(("ok", df))
    except Exception as exc:  # noqa: BLE001
        result_queue.put(("error", repr(exc)))


def _to_csv_bytes(rows: list[dict], headers: list[str]) -> bytes:
    buffer = io.StringIO()
    if not headers:
        return b""
    import csv

    writer = csv.DictWriter(buffer, fieldnames=headers)
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buffer.getvalue().encode("utf-8")


def seed_sources_from_registry(
    db: Session,
    *,
    org_id: uuid.UUID,
    adapter_keys: list[str] | None = None,
    dry_run: bool = False,
) -> SeedSourcesResult:
    existing_names = {
        (source.adapter_key or source.name.strip().lower())
        for source in db.execute(select(Source).where(Source.org_id == org_id)).scalars().all()
    }
    allowed = set(adapter_keys or [adapter.key for adapter in list_adapters()])
    # Cycle 20: seeding honours the config.toml [sources] toggles. A
    # toggled-off adapter is not seeded and is reported in
    # skipped_disabled so the admin can see it. Missing toggle =
    # enabled, so adapters without a config entry keep working.
    skipped_disabled = disabled_adapter_keys(sorted(allowed))
    created = 0
    for adapter in list_adapters():
        if adapter.key not in allowed:
            continue
        if adapter.key in skipped_disabled:
            continue
        if adapter.key in existing_names:
            continue
        source = Source(
            org_id=org_id,
            name=adapter.key,
            adapter_key=adapter.key,
            source_type="automated",
            polling_interval_minutes=adapter.default_poll_minutes,
            timeout_seconds=adapter.default_timeout_seconds,
            max_retries=2,
            is_active=True,
        )
        db.add(source)
        created += 1
    if created:
        # dry_run reports what would be created without persisting it
        # (used by the seed CLI's --dry-run preview). Existing callers
        # never pass dry_run, so their behaviour is unchanged.
        if dry_run:
            db.rollback()
        else:
            db.commit()
    return SeedSourcesResult(created=created, skipped_disabled=skipped_disabled)


def _load_latest_run_by_source_name(db: Session, *, org_id: uuid.UUID | None = None) -> dict[str, IngestionRun]:
    query = select(IngestionRun).order_by(desc(IngestionRun.started_at))
    if org_id is not None:
        source_names = db.execute(select(Source.name).where(Source.org_id == org_id)).scalars().all()
        if not source_names:
            return {}
        query = query.where(IngestionRun.source_name.in_(source_names))
    rows = db.execute(query.limit(2000)).scalars().all()
    latest: dict[str, IngestionRun] = {}
    for row in rows:
        latest.setdefault(row.source_name, row)
    return latest


def _load_completed_run_counts(db: Session, *, org_id: uuid.UUID | None = None) -> dict[str, int]:
    query = (
        select(IngestionRun.source_name, func.count(IngestionRun.id))
        .where(IngestionRun.status == "completed")
        .group_by(IngestionRun.source_name)
    )
    if org_id is not None:
        source_names = db.execute(select(Source.name).where(Source.org_id == org_id)).scalars().all()
        if not source_names:
            return {}
        query = query.where(IngestionRun.source_name.in_(source_names))
    return {name: int(count) for name, count in db.execute(query).all()}


def _promotion_status(*, source: Source, successful_run_count: int, pilot_keys: set[str]) -> str:
    adapter = (source.adapter_key or "").strip().lower()
    if source.source_type != "automated":
        return "n/a"
    if adapter not in pilot_keys:
        return "not_pilot"
    confidence = float(source.confidence_score) if source.confidence_score is not None else 0.0
    if successful_run_count >= 3 and confidence >= 0.8 and int(source.consecutive_failures or 0) == 0:
        return "promoted"
    if successful_run_count >= 1:
        return "pilot"
    return "pilot_pending"


def _build_file_logical_source_rows(
    db: Session,
    *,
    rows: list[Source],
    now: datetime,
) -> list[dict]:
    output: list[dict] = []
    for source in rows:
        if source.source_type != "file":
            continue
        latest_snapshot = db.execute(
            select(PriceSnapshot)
            .where(PriceSnapshot.source_id == source.id)
            .order_by(desc(PriceSnapshot.captured_at))
            .limit(1)
        ).scalar_one_or_none()
        if latest_snapshot is None:
            continue
        logical_groups = _logical_groups_for_snapshot(db, snapshot_id=latest_snapshot.id)
        for logical_name, group in logical_groups.items():
            stale_age_minutes = minutes_since(latest_snapshot.captured_at, now)
            poll_minutes = source.polling_interval_minutes or 15
            is_stale = stale_age_minutes is None or stale_age_minutes > poll_minutes * 2
            output.append(
                {
                    "id": f"{source.id}:{logical_name}",
                    "name": logical_name,
                    "adapter_key": source.adapter_key,
                    "source_type": "file_logical",
                    "region": source.region,
                    "is_active": source.is_active,
                    "polling_interval_minutes": source.polling_interval_minutes,
                    "timeout_seconds": source.timeout_seconds,
                    "max_retries": source.max_retries,
                    "last_polled_at": source.last_polled_at.isoformat() if source.last_polled_at else None,
                    "last_success_at": latest_snapshot.captured_at.isoformat() if latest_snapshot.captured_at else None,
                    "last_error_at": source.last_error_at.isoformat() if source.last_error_at else None,
                    "consecutive_failures": source.consecutive_failures,
                    "latest_error_message": source.latest_error_message,
                    "ingestion_latency_ms": source.last_ingestion_latency_ms,
                    "stale_age_minutes": stale_age_minutes,
                    "is_stale": is_stale,
                    "confidence_score": float(source.confidence_score) if source.confidence_score is not None else None,
                    "latest_run_status": "completed",
                    "latest_parse_success_rate": group["parse_success_rate"],
                    "latest_schema_drift_count": 0,
                    "latest_duplicate_key_count": group["duplicate_key_count"],
                    "latest_rejected_row_count": group["rejected_row_count"],
                    "latest_missing_required_count": group["missing_required_count"],
                    "latest_row_reject_reasons": group["row_reject_reasons"],
                    "successful_run_count": 1,
                    "promotion_status": "n/a",
                    "can_refresh": False,
                    "logical_parent_source_name": source.name,
                    "logical_row_count": group["row_count"],
                }
            )
    return output


def _logical_groups_for_snapshot(db: Session, *, snapshot_id: uuid.UUID) -> dict[str, dict]:
    rows = db.execute(
        select(NormalizedPrice).where(NormalizedPrice.snapshot_id == snapshot_id)
    ).scalars().all()
    grouped: dict[str, list[NormalizedPrice]] = {}
    for row in rows:
        key = (row.source_name or "").strip() or "Unknown"
        grouped.setdefault(key, []).append(row)

    output: dict[str, dict] = {}
    for key, group_rows in grouped.items():
        row_count = len(group_rows)
        duplicate_key_count = row_count - len({(row.composite_key or "").strip() for row in group_rows if row.composite_key})
        reject_reasons: dict[str, int] = {}
        missing_required_count = 0
        rejected_row_count = 0
        for row in group_rows:
            reasons = _logical_missing_reasons(row)
            if reasons:
                rejected_row_count += 1
                for reason in reasons:
                    reject_reasons[reason] = int(reject_reasons.get(reason, 0)) + 1
                    if reason.startswith("missing_"):
                        missing_required_count += 1
        parse_success_rate = float((row_count - rejected_row_count) / row_count) if row_count else 0.0
        output[key] = {
            "row_count": row_count,
            "duplicate_key_count": duplicate_key_count,
            "rejected_row_count": rejected_row_count,
            "missing_required_count": missing_required_count,
            "row_reject_reasons": reject_reasons,
            "parse_success_rate": parse_success_rate,
        }
    return output


def _logical_missing_reasons(row: NormalizedPrice) -> list[str]:
    reasons: list[str] = []
    if not (row.delivery_end or row.delivery_label):
        reasons.append("missing_delivery_window")
    if row.futures_month is None or str(row.futures_month).strip() == "":
        reasons.append("missing_futures_month")
    if row.basis is None:
        reasons.append("missing_basis")
    if row.cash_price_bu is None:
        reasons.append("missing_cash_price_bu")
    if row.cash_price_mt is None:
        reasons.append("missing_cash_price_mt")
    if row.composite_key is None or str(row.composite_key).strip() == "":
        reasons.append("missing_composite_key")
    return reasons
