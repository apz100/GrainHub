"""GitHub-branch snapshot publish + read-only DB measure (Dec 26).

The snapshot script is exercised against a local bare remote: first
publish creates the orphan branch with only the two latest pointers,
prepare seeds last-good back, a second publish replaces the pair in
one parentless commit, and invalid JSON never pushes. The measure
job is checked to stay SELECT-only (no deletes/writes by accident).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

REPO_ROOT = Path(__file__).resolve().parents[5]
SCRIPT = REPO_ROOT / "scripts" / "publish_snapshot_to_branch.sh"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def _run_script(cwd: Path, mode: str, snap_dir: Path, env: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(SCRIPT), mode, str(snap_dir)],
        cwd=cwd, env=env, capture_output=True, text=True,
    )


def _write_snapshot(snap_dir: Path, marker: str) -> None:
    target = snap_dir / "snapshots"
    target.mkdir(parents=True, exist_ok=True)
    (target / "homepage-latest.json").write_text(
        json.dumps({"kind": "homepage", "marker": marker})
    )
    (target / "facets-latest.json").write_text(
        json.dumps({"kind": "facets", "marker": marker})
    )


def test_snapshot_branch_publish_roundtrip(tmp_path) -> None:
    remote = tmp_path / "remote.git"
    work = tmp_path / "work"
    subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", str(work)], check=True)
    _git(work, "config", "user.email", "test@example.com")
    _git(work, "config", "user.name", "test")
    (work / "README.md").write_text("x")
    _git(work, "add", ".")
    _git(work, "commit", "-qm", "init")
    _git(work, "remote", "add", "origin", str(remote))
    _git(work, "push", "-q", "origin", "HEAD:master")
    env = {**os.environ, "SNAPSHOT_BRANCH": "snapshots"}

    snap_dir = tmp_path / "snapshot-output"
    # First publish: prepare finds no branch, push creates it.
    result = _run_script(work, "prepare", snap_dir, env)
    assert result.returncode == 0, result.stderr
    _write_snapshot(snap_dir, "first")
    result = _run_script(work, "push", snap_dir, env)
    assert result.returncode == 0, result.stderr

    tree = _git(remote, "ls-tree", "-r", "--name-only", "snapshots").splitlines()
    assert tree == [
        "snapshots/facets-latest.json",
        "snapshots/homepage-latest.json",
    ]
    # Parentless single commit: branch never accumulates history.
    assert _git(remote, "rev-list", "--count", "snapshots") == "1"
    body = json.loads(_git(remote, "show", "snapshots:snapshots/homepage-latest.json"))
    assert body["marker"] == "first"

    # Prepare seeds last-good for validation comparison.
    snap_dir2 = tmp_path / "snapshot-output-2"
    result = _run_script(work, "prepare", snap_dir2, env)
    assert result.returncode == 0, result.stderr
    seeded = json.loads((snap_dir2 / "snapshots/homepage-latest.json").read_text())
    assert seeded["marker"] == "first"

    # Second publish replaces the pair, still one parentless commit.
    _write_snapshot(snap_dir2, "second")
    result = _run_script(work, "push", snap_dir2, env)
    assert result.returncode == 0, result.stderr
    assert _git(remote, "rev-list", "--count", "snapshots") == "1"
    body = json.loads(_git(remote, "show", "snapshots:snapshots/homepage-latest.json"))
    assert body["marker"] == "second"

    # Invalid JSON never pushes; last-good untouched.
    (snap_dir2 / "snapshots/homepage-latest.json").write_text("{broken")
    result = _run_script(work, "push", snap_dir2, env)
    assert result.returncode != 0
    body = json.loads(_git(remote, "show", "snapshots:snapshots/homepage-latest.json"))
    assert body["marker"] == "second"


def test_measure_db_size_is_select_only() -> None:
    from app.jobs import measure_db_size

    source = Path(measure_db_size.__file__).read_text()
    # Every SQL string the job can execute: module constants + the
    # age-bucket builder. Docstring prose mentioning deletes is fine;
    # executable SQL must be SELECT-only.
    sql = " ".join([
        measure_db_size.TABLE_SIZES_SQL,
        measure_db_size.INDEX_SIZES_SQL,
        measure_db_size._age_buckets_sql("normalized_prices", "created_at"),
    ]).upper()
    for forbidden in ("DELETE", "UPDATE", "INSERT", "DROP", "VACUUM", "ALTER", "TRUNCATE"):
        assert forbidden not in sql, forbidden
    assert "SET TRANSACTION READ ONLY" in source
    # Age buckets cover the named driver tables with real columns.
    assert ("normalized_prices", "created_at") in measure_db_size.AGE_TABLES
    assert ("price_snapshots", "captured_at") in measure_db_size.AGE_TABLES
