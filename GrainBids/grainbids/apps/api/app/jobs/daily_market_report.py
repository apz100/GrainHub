"""Daily market-report job: generate + store + stage, send only with --send.

Builds the daily market report for a date (default: today,
America/Toronto) from live data — futures settlements, regional
prices, best bids, USDA research — stores it in
``daily_market_reports`` and writes the report, the newsletter
draft and the staged social posts to ``--out-dir`` for review.

Sending: ``--send`` delivers the stored day's newsletter draft
to active subscribers via the configured SMTP provider (Resend
free tier, chosen 2026-12-04 — see
``docs/daily-newsletter-reports.md`` §4). It reuses the weekly
delivery dedup (subscriber + issue_key), so a re-run for the
same day skips already-sent subscribers instead of re-sending.
Without ``--send`` nothing is sent. The scheduled workflow
never sends; sending runs only from a manual dispatch with
``send: true``.

Exit codes: 0 when the report was built (and sent, when --send,
with no failed deliveries); 1 when the build, the store, or a
send failed, or when any delivery failed.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import select

from app.db.session import get_sessionmaker
from app.models.organization import Organization
from app.services.daily_email import collect_releases, deliver_daily_email
from app.services.daily_market_report import (
    DailyMarketReportData,
    build_daily_market_report,
    store_daily_market_report,
)
from app.services.daily_newsletter import toronto_now, toronto_today

SEND_GATE_NOTE = (
    "Delivery: nothing was sent in this run. The daily newsletter "
    "sends with --send (manual workflow dispatch, send: true) once "
    "Resend is configured — see docs/daily-newsletter-reports.md §4."
)


def default_report_date(now: datetime | None = None) -> date:
    """Default report date: today in America/Toronto.

    The job runs on Toronto time; a report generated on a Toronto
    evening belongs to that Toronto day even after UTC has rolled
    over to the next day (21:40 EST Dec 4 is 02:40 UTC Dec 5 —
    the report is still a Dec 4 report). ``now`` is an injectable
    instant, for tests only.
    """
    return toronto_today(now)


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
        f"daily-email-releases-{day}.json": __import__("json").dumps(
            [r.__dict__ for r in collect_releases(data, data.report_date)], indent=2),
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
        description="Generate the daily GrainBids market report (send only with --send)."
    )
    parser.add_argument(
        "--date",
        default=None,
        help="Report date as YYYY-MM-DD; defaults to today (America/Toronto).",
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
    parser.add_argument(
        "--send",
        action="store_true",
        help="Deliver the day's newsletter draft to active subscribers "
        "via the configured SMTP provider (Resend). Fails loudly "
        "when the provider is not configured. Reuses the weekly "
        "delivery dedup: a re-run for the same day skips "
        "already-sent subscribers.",
    )
    parser.add_argument(
        "--approved",
        action="store_true",
        help="Explicit approval to send. Required with --send; "
        "scheduled generation never passes it and never sends.",
    )
    parser.add_argument(
        "--retry-failed",
        action="store_true",
        help="With --send, retry deliveries that failed on a previous run. "
        "Sent and pending records remain skipped.",
    )
    args = parser.parse_args(argv)

    try:
        report_date = date.fromisoformat(args.date) if args.date else default_report_date()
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

        data = build_daily_market_report(
            db, report_date, org_id=organization.id, generated_at=toronto_now()
        )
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
        if args.send:
            summary = deliver_daily_email(
                db,
                org_id=organization.id,
                data=data,
                send=True,
                approved=args.approved,
                retry_failed=args.retry_failed,
            )
            print(
                f"[DAILY SEND] issue={summary.issue_key} targeted={summary.targeted} "
                f"sent={summary.sent} skipped={summary.skipped} failed={summary.failed}"
            )
            return 1 if summary.failed else 0
        print(SEND_GATE_NOTE)
        return 0
    except Exception as exc:
        print(f"[DAILY] failed: {exc}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
