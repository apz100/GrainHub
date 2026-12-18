"""Bounded-parallel poll tests (ingestion throughput fix).

Sequential polling fetched ~80 sources/hour, so 212 due sources
could not finish inside the workflow's 60-minute cap and sources at
the end of the list were never reached. poll_due_sources now
overlaps fetches on a bounded worker pool while DB writes stay
serial on the calling thread/session (one pooled connection).

No network/DB: list_due_sources, the fetch worker and the write
step are monkeypatched with instrumented fakes.
"""

from __future__ import annotations

import sys
import threading
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import source_orchestration as orch  # noqa: E402


def _source(name: str):
    return SimpleNamespace(
        id=uuid.uuid4(),
        name=name,
        adapter_key=name,
        max_retries=0,
        timeout_seconds=30,
    )


def _outcome(adapter_key: str, *, error: str | None = None):
    return orch._SourceFetchOutcome(
        adapter_key=adapter_key,
        max_attempts=1,
        timeout_seconds=30,
        attempts=[
            orch._FetchAttemptOutcome(
                attempt=1,
                dataframe=None if error else pd.DataFrame([{"location": "x", "commodity": "corn"}]),
                error_message=error,
                duration_ms=10,
                row_count=None if error else 1,
            )
        ],
    )


class _FakeDb:
    def rollback(self) -> None:
        pass


def _run_poll(monkeypatch, sources, fetch, write, workers=4):
    monkeypatch.setattr(orch, "list_due_sources", lambda db, now=None: sources)
    monkeypatch.setattr(orch, "_fetch_source_with_retries", fetch)
    monkeypatch.setattr(orch, "_write_fetch_outcome", write)
    return orch.poll_due_sources(
        _FakeDb(), commodity_id=uuid.uuid4(), max_fetch_workers=workers
    )


def _result(source, status="completed"):
    return orch.RefreshExecutionResult(
        source_id=source.id,
        source_name=source.name,
        status=status,
        attempts=1,
        duration_ms=10,
        row_count=1,
        created_alert_count=0,
        deduped_alert_count=0,
        error_message=None if status == "completed" else "boom",
    )


def test_fetches_overlap_within_worker_cap_and_writes_are_serialized(monkeypatch) -> None:
    sources = [_source(f"s{i}") for i in range(12)]
    lock = threading.Lock()
    fetch_active = fetch_peak = 0
    write_active = write_peak = 0
    write_threads: set[int] = set()
    main_thread = threading.get_ident()

    def fetch(*, source_name, adapter_key, max_attempts, timeout_seconds):
        nonlocal fetch_active, fetch_peak
        with lock:
            fetch_active += 1
            fetch_peak = max(fetch_peak, fetch_active)
        time.sleep(0.05)
        with lock:
            fetch_active -= 1
        return _outcome(adapter_key)

    def write(db, *, source, commodity_id, trigger_type, outcome):
        nonlocal write_active, write_peak
        with lock:
            write_active += 1
            write_peak = max(write_peak, write_active)
            write_threads.add(threading.get_ident())
        time.sleep(0.01)
        with lock:
            write_active -= 1
        return _result(source)

    results = _run_poll(monkeypatch, sources, fetch, write, workers=4)

    assert [r.source_name for r in results] == [s.name for s in sources]
    assert all(r.status == "completed" for r in results)
    assert 1 < fetch_peak <= 4  # overlapped, cap respected
    assert write_peak == 1  # DB writes never overlap
    assert write_threads == {main_thread}  # writes on owning thread only


def test_all_sources_attempted_despite_fetch_failure_crash_and_write_failure(monkeypatch) -> None:
    sources = [_source(f"s{i}") for i in range(8)]
    fetched: list[str] = []
    lock = threading.Lock()

    def fetch(*, source_name, adapter_key, max_attempts, timeout_seconds):
        with lock:
            fetched.append(source_name)
        if source_name == "s1":
            return _outcome(adapter_key, error="source fetch timed out after 30s")
        if source_name == "s3":
            raise RuntimeError("worker exploded")
        return _outcome(adapter_key)

    def write(db, *, source, commodity_id, trigger_type, outcome):
        if source.name == "s5":
            raise RuntimeError("db write blew up")
        failed = outcome.attempts[0].error_message is not None
        return _result(source, status="failed" if failed else "completed")

    results = _run_poll(monkeypatch, sources, fetch, write, workers=3)

    assert sorted(fetched) == [s.name for s in sources]  # every source attempted
    assert [r.source_name for r in results] == [s.name for s in sources]  # order preserved
    by_name = {r.source_name: r.status for r in results}
    assert by_name["s1"] == "failed"  # timeout outcome
    assert by_name["s3"] == "failed"  # crashed worker isolated
    assert by_name["s5"] == "failed"  # write failure isolated
    assert sum(1 for s in by_name.values() if s == "completed") == 5


def test_all_writes_failing_is_systemic(monkeypatch) -> None:
    sources = [_source("a"), _source("b")]

    def fetch(*, source_name, adapter_key, max_attempts, timeout_seconds):
        return _outcome(adapter_key)

    def write(db, *, source, commodity_id, trigger_type, outcome):
        raise RuntimeError("database is down")

    with pytest.raises(RuntimeError, match="systemic"):
        _run_poll(monkeypatch, sources, fetch, write, workers=2)


def test_fetch_retries_after_timeout_then_succeeds(monkeypatch) -> None:
    calls = {"n": 0}

    def fake_fetch(adapter_key, *, timeout_seconds):
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError(f"source fetch timed out after {timeout_seconds}s")
        return pd.DataFrame([{"location": "x", "commodity": "corn"}])

    monkeypatch.setattr(orch, "_fetch_with_timeout", fake_fetch)
    outcome = orch._fetch_source_with_retries(
        source_name="s",
        adapter_key="s",
        max_attempts=3,
        timeout_seconds=15,
        backoff_seconds=0,
    )
    assert [a.error_message is None for a in outcome.attempts] == [False, True]
    assert outcome.attempts[-1].row_count == 1


def test_fetch_exhausts_attempts_on_repeated_timeout(monkeypatch) -> None:
    def fake_fetch(adapter_key, *, timeout_seconds):
        raise TimeoutError(f"source fetch timed out after {timeout_seconds}s")

    monkeypatch.setattr(orch, "_fetch_with_timeout", fake_fetch)
    outcome = orch._fetch_source_with_retries(
        source_name="s",
        adapter_key="s",
        max_attempts=2,
        timeout_seconds=15,
        backoff_seconds=0,
    )
    assert len(outcome.attempts) == 2
    assert all("timed out" in (a.error_message or "") for a in outcome.attempts)


def test_worker_count_resolution(monkeypatch) -> None:
    monkeypatch.delenv("INGESTION_FETCH_WORKERS", raising=False)
    assert orch._resolve_fetch_workers(None) == orch.DEFAULT_FETCH_WORKERS
    monkeypatch.setenv("INGESTION_FETCH_WORKERS", "999")
    assert orch._resolve_fetch_workers(None) == orch.MAX_FETCH_WORKERS
    monkeypatch.setenv("INGESTION_FETCH_WORKERS", "not-a-number")
    assert orch._resolve_fetch_workers(None) == orch.DEFAULT_FETCH_WORKERS
    assert orch._resolve_fetch_workers(0) == 1
