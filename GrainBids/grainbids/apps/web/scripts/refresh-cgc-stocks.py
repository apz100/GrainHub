#!/usr/bin/env python3
"""Refresh public/data/cgc-stocks.json from the CGC Grain Statistics
Weekly open CSV (2026-12-22, research auto-refresh part 1).

Source: Canadian Grain Commission, Grain Statistics Weekly open CSV
per crop year (accumulation of each week), e.g.
  https://grainscanada.gc.ca/en/grain-research/statistics/
      grain-statistics-weekly/2026-27/gsw-shg-en.csv
The CGC updates the report every Thursday (week ending the prior
Sunday); latest published when this was written: week 19, week
ending 2026-12-13, vs the static extract's 2026-12-06.

Fail closed: on fetch/parse/validation failure the existing dataset
is left byte-for-byte untouched (last-good, labelled by its week in
the JSON ``latest`` field) and the script exits non-zero. Never
blank, never partial, never invented or interpolated numbers:
regional totals stay regional, exactly as published, in thousand
tonnes (kt). Idempotent: re-running for the same week changes
nothing.

Usage:
  refresh-cgc-stocks.py [--csv PATH|URL] [--data PATH] [--dry-run]
Defaults: current crop-year CSV URL, public/data/cgc-stocks.json
relative to the web app root.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import io
import json
import os
import sys
import time
import urllib.request

GRAINS = ["Wheat", "Amber Durum", "Canola", "Soybeans", "Corn", "Oats", "Barley"]
REGIONS = ["Thunder Bay", "Bay & Lakes", "St. Lawrence", "Vancouver",
           "Prince Rupert", "Churchill"]
# worksheet/metric -> dataset metric, same mapping as the archive extract
METRIC_MAP = {
    ("Terminal Stocks", None): "stocks",
    ("Terminal Exports", "Exports"): "exports",
    ("Terminal Receipts", None): "receipts",
    ("Terminal Disposition", "Canadian Domestic"): "domestic",
}
EXPECTED_COLUMNS = {"crop_year", "grain_week", "week_ending_date", "worksheet",
                    "metric", "period", "grain", "grade", "region", "ktonnes"}
# Sanity bounds in kt: no region/grain terminal stock in the 679-week
# archive exceeds ~2,000 kt; a silent unit change (tonnes, not kt)
# would blow past this by 1000x and must fail validation.
MAX_KT = 10000.0


class RefreshError(RuntimeError):
    pass


def crop_year_label(today: datetime.date) -> str:
    """CGC crop year starts Aug 1: 2026-12-22 -> '2026-27'."""
    start = today.year if today.month >= 8 else today.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def default_csv_url(today: datetime.date | None = None) -> str:
    label = crop_year_label(today or datetime.date.today())
    return ("https://grainscanada.gc.ca/en/grain-research/statistics/"
            f"grain-statistics-weekly/{label}/gsw-shg-en.csv")


def _norm(row: dict) -> dict:
    return {k.strip().lower().replace(" ", "_"): v for k, v in row.items() if k}


def _parse_date(text: str) -> datetime.date | None:
    text = (text or "").strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%m/%d/%Y", "%d-%b-%y", "%Y/%m/%d"):
        try:
            return datetime.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_cgc_csv(text: str) -> dict:
    """Parse a CGC accumulation CSV into {(week, region, grain, metric): kt}.

    Raises RefreshError on header/unit surprises -- never guesses."""
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise RefreshError("CGC CSV has no header row")
    columns = {c.strip().lower().replace(" ", "_") for c in reader.fieldnames if c}
    if columns != EXPECTED_COLUMNS:
        raise RefreshError(
            f"CGC CSV columns changed: {sorted(columns)} != {sorted(EXPECTED_COLUMNS)}; "
            "refusing to guess (possible unit/format change)")
    values: dict[tuple[str, str, str, str], float] = {}
    weeks: set[datetime.date] = set()
    for raw in reader:
        r = _norm(raw)
        if r.get("grain") not in GRAINS or r.get("region") not in REGIONS:
            continue
        if r.get("period") != "Current Week":
            continue
        metric = None
        for (worksheet, metric_name), mapped in METRIC_MAP.items():
            if r.get("worksheet") == worksheet and (
                    metric_name is None or r.get("metric") == metric_name):
                metric = mapped
                break
        if metric is None:
            continue
        week = _parse_date(r.get("week_ending_date", ""))
        if week is None:
            raise RefreshError(f"unparseable week ending date: {r.get('week_ending_date')!r}")
        try:
            kt = float(r.get("ktonnes") or 0)
        except ValueError:
            raise RefreshError(f"non-numeric ktonnes: {r.get('ktonnes')!r}")
        if kt < 0 or kt > MAX_KT:
            raise RefreshError(
                f"ktonnes out of sanity range ({kt}) for {week} {r['region']} "
                f"{r['grain']} {metric}; possible silent unit change, refusing")
        weeks.add(week)
        key = (week.isoformat(), r["region"], r["grain"], metric)
        values[key] = round(values.get(key, 0.0) + kt, 1)
    if not values or not weeks:
        raise RefreshError("CGC CSV contained no usable terminal rows")
    return {"values": values, "weeks": sorted(weeks)}


def validate_against_archive(parsed: dict, dataset: dict) -> list[str]:
    """Return new week labels to append; raise on continuity/sanity breaks."""
    archive_weeks = dataset["weeks"]
    latest = datetime.date.fromisoformat(dataset["latest"])
    new_weeks = [w for w in parsed["weeks"] if w > latest]
    if not new_weeks:
        return []
    # Week continuity: each new week must follow the previous known
    # week by 7 days (14 over the Christmas/New Year skip the archive
    # itself shows). Anything else means a missed or bogus week.
    previous = latest
    for week in new_weeks:
        gap = (week - previous).days
        if gap not in (7, 14):
            raise RefreshError(
                f"week continuity break: {previous} -> {week} is {gap} days; refusing")
        previous = week
    # Each new week needs a plausible full board of stock rows, not a
    # partial publish: at least half the region x grain stock cells.
    for week in new_weeks:
        cells = [k for k in parsed["values"]
                 if k[0] == week.isoformat() and k[3] == "stocks"]
        if len(cells) < len(REGIONS) * len(GRAINS) // 2:
            raise RefreshError(
                f"week {week} has only {len(cells)} stock cells; partial publish, refusing")
    # Overlap sanity: where the CSV re-publishes the archive's latest
    # week, totals must be in the same ballpark (revisions are small;
    # a unit change is not).
    wi = archive_weeks.index(dataset["latest"])
    for region in dataset["regions"]:
        for grain in dataset["grains"]:
            old = dataset["data"]["stocks"][region][grain][wi]
            new = parsed["values"].get((dataset["latest"], region, grain, "stocks"))
            if old and new is not None and old > 10 and not (0.2 * old <= new <= 5 * old):
                raise RefreshError(
                    f"overlap mismatch {region}/{grain}: archive {old} kt vs "
                    f"CSV {new} kt for {dataset['latest']}; refusing")
    return [w.isoformat() for w in new_weeks]


def merge(dataset: dict, parsed: dict, new_weeks: list[str]) -> dict:
    """Append new weeks (and CGC revisions to overlapping weeks in the
    CSV) to the compact dataset. Pure: returns a new dict."""
    out = json.loads(json.dumps(dataset))
    for week in new_weeks:
        out["weeks"].append(week)
        for metric in out["metrics"]:
            for region in out["regions"]:
                for grain in out["grains"]:
                    out["data"][metric][region][grain].append(None)
    wi = {w: i for i, w in enumerate(out["weeks"])}
    for (week, region, grain, metric), kt in parsed["values"].items():
        if week in wi and region in out["regions"] and grain in out["grains"]:
            out["data"][metric][region][grain][wi[week]] = kt
    if new_weeks:
        out["latest"] = new_weeks[-1]
    return out


def fetch_csv(source: str, *, attempts: int = 3, sleep=time.sleep) -> str:
    """Fetch with retries: grainscanada.gc.ca intermittently closes
    connections without a response (seen 2026-12-23 from the build
    VM); a transient drop must not fail the Thursday run. Still
    fail-closed after the last attempt -- caller keeps last-good."""
    if not (source.startswith("http://") or source.startswith("https://")):
        with open(source, encoding="utf-8-sig") as handle:
            return handle.read()
    last_exc: Exception | None = None
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(
                source,
                headers={
                    "User-Agent": "Mozilla/5.0 (compatible; GrainBids CGC refresh; grainbids.com)",
                    "Accept": "text/csv,*/*",
                })
            with urllib.request.urlopen(request, timeout=120) as response:
                return response.read().decode("utf-8-sig")
        except Exception as exc:  # connection drop / HTTP error: retry
            last_exc = exc
            if attempt + 1 < attempts:
                sleep(5 * (attempt + 1))
    raise RefreshError(f"fetch failed after {attempts} attempts: {last_exc}")


def week_summary(dataset: dict, week: str) -> str:
    """One-line totals for the workflow log / PR, so a reviewer can
    check the appended week against the published report at a glance.
    Regional cells stay regional in the data; this sum is log-only."""
    wi = dataset["weeks"].index(week)
    parts = []
    for metric in dataset["metrics"]:
        total = sum(
            dataset["data"][metric][region][grain][wi] or 0
            for region in dataset["regions"] for grain in dataset["grains"])
        parts.append(f"{metric} {total:,.1f} kt")
    return f"week ending {week}: " + ", ".join(parts)


def refresh(*, source: str, data_path: str, dry_run: bool = False) -> str:
    with open(data_path, encoding="utf-8") as handle:
        dataset = json.load(handle)
    try:
        parsed = parse_cgc_csv(fetch_csv(source))
        new_weeks = validate_against_archive(parsed, dataset)
    except Exception as exc:
        # Fail closed: last-good dataset stays exactly as it was,
        # labelled by its week; never blank or partial.
        raise RefreshError(
            f"refresh failed, keeping last-good week {dataset['latest']}: {exc}") from exc
    if not new_weeks:
        return f"already current at week ending {dataset['latest']}; nothing changed"
    merged = merge(dataset, parsed, new_weeks)
    if dry_run:
        return (f"dry run: would append {', '.join(new_weeks)} "
                f"({len(dataset['weeks'])} -> {len(merged['weeks'])} weeks); "
                + "; ".join(week_summary(merged, w) for w in new_weeks))
    tmp_path = data_path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(merged, handle, separators=(",", ":"))
    os.replace(tmp_path, data_path)  # atomic: readers never see partial
    return (f"appended {', '.join(new_weeks)}; latest week ending "
            f"{merged['latest']} ({len(merged['weeks'])} weeks); "
            + "; ".join(week_summary(merged, w) for w in new_weeks))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", default=None,
                        help="CGC CSV path or URL (default: current crop year)")
    parser.add_argument("--data", default=os.path.join(
        os.path.dirname(__file__), "..", "public", "data", "cgc-stocks.json"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    source = args.csv or default_csv_url()
    try:
        print(refresh(source=source, data_path=args.data, dry_run=args.dry_run))
    except RefreshError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
