"""Daily market-report job: generate + store + stage, never send.

Builds the daily market report for a date (default: today, UTC)
from live data — futures settlements, regional prices, best bids,
USDA research — stores it in ``daily_market_reports`` and writes
the report, the newsletter draft and the staged social posts to
``--out-dir`` for review.

There is deliberately NO --send flag on this job: the daily track
has no send path. Email delivery needs a provider + sender
address + list, and social posting needs accounts — both are
gates for Adam (see ``docs/daily-newsletter-reports.md``). Until
they exist, the output of this job is a stored record + files,
nothing more.

Exit codes: 0 when the report was built (and stored, unless
--no-store); 1 when the build or the store failed.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import select

from app.db.session import get_sessionmaker
from app.models.organization import Organization
from app.services.daily_market_report import (
    DailyMarketReportData,
    build_daily_market_report,
    store_daily_market_report,
)

SEND_GATE_NOTE = (
    "Delivery gate: nothing was sent and nothing was posted. "
    "Email needs a provider + sender address + subscriber list; "
    "social posting needs GrainBids accounts. "
    "See docs/daily-newsletter-reports.md."
)


def write_output_files(
    out_dir: str | Path, data: DailyMarketReportData
) -> dict[str, str]:
    """Write the day's report / newsletter / social drafts to files."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    day = data.report_date.isoformat()
    written = {}
    files = {
        f"report-{day}.txt": data.text,
        f"report-{day}.html": data.html,
        f"newsletter-{day}.txt": str((data.newsletter or {}).get("text") or ""),
        f"newsletter-{day}.html": str((data.newsletter or {}).get("html") or ""),
        f"social-{day}.txt": _render_social_text(data),
    }
    for name, content in files.items():
        path = directory / name
        path.write_text(content, encoding="utf-8")
        written[name] = str(path)
    return written


def _render_social_text(data: DailyMarketReportData) -> str:
    lines = [
        f"Staged social posts — {data.report_date.isoformat()} (review only, nothing posted)",
        "",
    ]
    for post in data.social_posts:
        lines.append(f"[{post.get('platform')}] {post.get('chars')} chars (limit {post.get('limit')}) — postable: {post.get('postable')}")
        lines.append(str(post.get("text") or ""))
        lines.append("")
    lines.append(SEND_GATE_NOTE)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate the daily GrainBids market report (never sends)."
    )
    parser.add_argument(
        "--date",
        default=None,
        help="Report date as YYYY-MM-DD; defaults to today (UTC).",
    )
    parser.add_argument(
        "--out-dir",
        default=None,
        help="Directory to write report/newsletter/social files into. "
        "Omitted: no files are written.",
    )
    parser.add_argument(
        "--no-store",
        action="store_true",
        help="Do not write the report to the database (files/summary only).",
    )
    args = parser.parse_args(argv)

    try:
        report_date = date.fromisoformat(args.date) if args.date else datetime.now(timezone.utc).date()
    except ValueError:
        print(f"--date must be YYYY-MM-DD, got {args.date!r}")
        return 1

    db = get_sessionmaker()()
    try:
        organization = db.execute(
            select(Organization).order_by(Organization.created_at.asc()).limit(1)
        ).scalar_one_or_none()
        if organization is None:
            raise RuntimeError("No organization exists. Create one before generating a market report.")

        data = build_daily_market_report(db, report_date, org_id=organization.id)
        stored = None
        if not args.no_store:
            stored = store_daily_market_report(db, org_id=organization.id, data=data)
        written: dict[str, str] = {}
        if args.out_dir:
            written = write_output_files(args.out_dir, data)

        print(f"[DAILY] {data.subject}")
        print(f"issue={data.issue_key} futures_empty={bool(data.futures.get('empty'))} "
              f"regional_rows={len(data.regional.get('items') or [])} "
              f"social_postable={sum(1 for post in data.social_posts if post.get('postable'))}/{len(data.social_posts)}")
        if stored is not None:
            print(f"stored id={stored.id} issue={stored.issue_key}")
        for name, path in written.items():
            print(f"wrote {name} -> {path}")
        print(SEND_GATE_NOTE)
        return 0
    except Exception as exc:
        print(f"[DAILY] failed: {exc}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
