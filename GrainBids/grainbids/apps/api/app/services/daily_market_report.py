"""Daily market report (content engine for the daily track).

Builds one daily report from live data already in the database /
cache — no new vendor, no new key:

- Futures: front-month settlements from the USDA AMS Futures
  Settlements block (``app.api.routes.futures``), via the research
  cache. End-of-day only; canola is NOT in the block and stays
  honestly blank.
- Best bids: the weekly report's ``compile_market_report`` top
  bids (reused unchanged) + the latest USDA research rows.
- Regional prices: a labelled sample of the latest
  regional-average / trade rows (full list stays on
  ``/regional-prices``).
- Newsletter: the same content rendered as the daily newsletter
  draft (``app.services.daily_newsletter``) — HTML + plain text,
  send-ready but NOT sent.
- Social posts: staged drafts (``app.services.social_posts``) —
  review-only, never posted by this app.

Honesty rules (same as the weekly report and the daily draft):
every section with no data renders an explicit empty state; no
number is ever invented; no day-over-day move is claimed (no
prior-day prices are stored); every price carries its as-of
date and its source. The report is stored by
``store_daily_market_report`` (one row per org per day; a re-run
upserts) and read back by ``app.api.routes.daily_market_report``.

Sending is in this module now: ``deliver_daily_market_report``
sends the stored day's newsletter draft via the weekly delivery
path (same subscriber list, same ``MarketReportDelivery`` dedup,
same unsubscribe handling) over the configured SMTP provider —
Resend free tier, chosen 2026-12-04 (see
``docs/daily-newsletter-reports.md`` §4). The job sends only
with an explicit ``--send``; the scheduled workflow never sends.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from html import escape
import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.routes.futures import (
    AMS_SETTLEMENTS_CACHE_KEY,
    AMS_SETTLEMENTS_DATASET,
    AMS_SETTLEMENTS_SOURCE,
    STRIP_COMMODITIES,
    _commodity_block,
    _settlements_by_symbol,
)
from app.api.routes.regional_prices import regional_prices as regional_prices_route
from app.core.config import settings
from app.models.daily_market_report import DailyMarketReport
from app.models.research_report import ResearchReport
from app.platform.market_data.sources.ams_source import fetch_ams_futures_settlements
from app.services.daily_newsletter import generate_daily_draft, toronto_now
from app.services.market_report import (
    DeliverySummary,
    MarketReport,
    append_research_section,
    build_market_report,
    deliver_market_report,
)
from app.services.research_cache import get_or_fetch
from app.services.research_articles import article_summaries, build_all_articles
from app.services.social_posts import build_article_posts, build_social_posts

# Regional sample: how many regions and how many rows per region
# the daily report shows. The full list stays on /regional-prices.
REGIONAL_SAMPLE_GROUPS = 6
REGIONAL_SAMPLE_ROWS_PER_GROUP = 3

FUTURES_EMPTY_REASON = (
    "No futures settlements on file — the AMS settlements feed "
    "was unavailable or empty."
)
REGIONAL_EMPTY_REASON = "No regional averages or trades on file."

CANOLA_NOTE = (
    "Canola is not in the AMS Futures Settlements block and has no "
    "free machine-readable settlement source — the canola desk stays "
    "blank until a real canola feed is wired."
)


@dataclass(frozen=True)
class DailyMarketReportData:
    issue_key: str
    report_date: date
    subject: str
    region: str
    generated_at: datetime
    data_as_of: date | None
    futures: dict[str, object]
    regional: dict[str, object]
    best_bids: dict[str, object]
    research: list[dict[str, object]]
    newsletter: dict[str, object]
    social_posts: list[dict[str, object]]
    text: str
    html: str
    articles: list[dict[str, object]] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "issue_key": self.issue_key,
            "report_date": self.report_date.isoformat(),
            "subject": self.subject,
            "region": self.region,
            "generated_at": self.generated_at.isoformat(),
            "data_as_of": self.data_as_of.isoformat() if self.data_as_of else None,
            "futures": self.futures,
            "regional": self.regional,
            "best_bids": self.best_bids,
            "research": self.research,
            "newsletter": self.newsletter,
            "social_posts": self.social_posts,
            "articles": self.articles,
            "text": self.text,
            "html": self.html,
        }


def daily_issue_key(report_date: date) -> str:
    return f"daily-{report_date.isoformat()}"


def build_daily_market_report(
    db: Session | None,
    report_date: date,
    *,
    org_id: uuid.UUID | None = None,
    region: str | None = None,
    generated_at: datetime | None = None,
    settlements_payload: dict[str, object] | None = None,
    regional_payload: dict[str, object] | None = None,
    price_rows: dict[str, list[dict[str, object]]] | None = None,
    research_rows: list[dict[str, object]] | None = None,
    upcoming_events: list[dict[str, object]] | None = None,
    compiled_report=None,
) -> DailyMarketReportData:
    """Assemble the daily report from live data (or injected data).

    ``compiled_report`` is an injection point (a ``MarketReport``
    from ``compile_market_report``): when given, its top-bid
    sections are used instead of loading them from the database.

    Report dates are Toronto calendar dates (see
    ``app.services.daily_newsletter.toronto_now``): the issue key
    is ``daily-<Toronto date>`` and ``generated_at`` is Toronto
    local time, so a report generated on a Toronto evening
    belongs to that Toronto day. ``data_as_of`` is the calendar
    date the report's data is actually from (see
    ``_resolve_data_as_of``): a concrete date, or ``None`` when
    no section carries one — the rendered 'Data as of' line is
    then omitted, never 'not available'.
    """
    generated_at = generated_at or toronto_now()
    region = (region or settings.market_report_region).strip() or "Eastern Ontario"
    issue_key = daily_issue_key(report_date)
    subject = (
        f"GrainBids Daily Market Report — {report_date:%B} {report_date.day}, {report_date:%Y}"
    )

    futures = _load_futures_section(db, report_date, settlements_payload)
    regional = _load_regional_section(db, regional_payload)

    if research_rows is not None:
        research_all: list[dict[str, object]] = list(research_rows)
    elif db is not None and org_id is not None:
        research_all = _load_research_rows(db, org_id)
    else:
        research_all = []
    if compiled_report is not None:
        compiled = append_research_section(compiled_report, research_all)
    elif org_id is None or db is None:
        compiled = None
    else:
        compiled = build_market_report(
            db, org_id=org_id, generated_at=generated_at, region=region
        )
        compiled = append_research_section(compiled, research_all)

    best_bids: dict[str, object]
    if compiled is None:
        best_bids = {"sections": [], "data_as_of": None, "empty": True}
        base_text = subject + "\n\nNo current bids were available.\n"
        base_html = (
            "<!doctype html><html><body style='margin:0;background:#f3f4f6;font-family:Arial,sans-serif;color:#111827'>"
            "<div style='max-width:680px;margin:0 auto;background:white;padding:32px'>"
            f"<h1 style='margin-top:0'>{escape(subject)}</h1>"
            "<p>No current bids were available.</p></div></body></html>"
        )
    else:
        best_bids = {
            "sections": compiled.as_dict()["sections"],
            "data_as_of": compiled.as_dict()["data_as_of"],
            "empty": False,
        }
        base_text = compiled.text
        base_html = compiled.html
    # The report's 'Data as of' date: the AMS settlements date when
    # the report has futures, else the latest date actually used.
    # The weekly text/html above carry the bids' own as-of (or
    # 'not available' when the bids have none) — rewrite that line
    # to the resolved date, or drop it when no date exists.
    data_as_of = _resolve_data_as_of(futures, best_bids, regional)
    base_text = _with_data_as_of_text(base_text, data_as_of)
    base_html = _with_data_as_of_html(base_html, data_as_of)

    # Research articles: built from the warmed cache, never a live
    # fetch. A failure here must never break the daily report.
    if db is not None:
        try:
            articles = build_all_articles(db)
        except Exception:
            articles = []
    else:
        articles = []

    newsletter = generate_daily_draft(
        db,
        report_date,
        org_id=org_id,
        region=region,
        price_rows=price_rows,
        research_rows=research_all,
        upcoming_events=upcoming_events,
        futures_section=futures,
        regional_section=regional,
        articles=article_summaries(articles),
        generated_at=generated_at,
    ).as_dict()

    top_bid_rows: list[dict[str, object]] = []
    if compiled is not None:
        for section in compiled.sections:
            top_bid_rows.extend(dict(row) for row in (section.get("top_bids") or []))
        top_bid_rows.sort(
            key=lambda row: _as_number(row.get("cash_price_bu")) or float("-inf"),
            reverse=True,
        )
    social_posts = build_social_posts(
        report_date=report_date,
        futures_items=[dict(item) for item in (futures.get("items") or [])],  # type: ignore[union-attr]
        regional_items=[dict(item) for item in (regional.get("items") or [])],  # type: ignore[union-attr]
        top_bids=top_bid_rows[:2],
        futures_as_of=str(futures.get("as_of")) if futures.get("as_of") else None,
        bids_as_of=best_bids.get("data_as_of"),  # type: ignore[arg-type]
    )
    # One extra draft per platform for the freshest recent article
    # (build_article_posts returns [] when nothing is fresh).
    social_posts = social_posts + build_article_posts(articles, report_date)

    text = _insert_futures_text(base_text, futures)
    text = _insert_regional_text(text, regional)
    html = _insert_futures_html(base_html, futures)
    html = _insert_regional_html(html, regional)

    return DailyMarketReportData(
        issue_key=issue_key,
        report_date=report_date,
        subject=subject,
        region=region,
        generated_at=generated_at,
        data_as_of=data_as_of,
        futures=futures,
        regional=regional,
        best_bids=best_bids,
        research=research_all,
        newsletter=newsletter,
        social_posts=social_posts,
        articles=articles,
        text=text,
        html=html,
    )


def store_daily_market_report(
    db: Session,
    *,
    org_id: uuid.UUID,
    data: DailyMarketReportData,
) -> DailyMarketReport:
    """Store (or refresh) the daily report row for this org + day.

    One row per (org, issue_key): re-running the job for the same
    day updates the row instead of duplicating it.
    """
    row = db.execute(
        select(DailyMarketReport).where(
            DailyMarketReport.org_id == org_id,
            DailyMarketReport.issue_key == data.issue_key,
        )
    ).scalar_one_or_none()
    if row is None:
        row = DailyMarketReport(
            org_id=org_id,
            issue_key=data.issue_key,
            report_date=data.report_date,
            subject=data.subject,
            text=data.text,
            html=data.html,
            payload=data.as_dict(),
            generated_at=data.generated_at,
        )
        db.add(row)
    else:
        row.report_date = data.report_date
        row.subject = data.subject
        row.text = data.text
        row.html = data.html
        row.payload = data.as_dict()
        row.generated_at = data.generated_at
    db.commit()
    db.refresh(row)
    return row


PREVIEW_TEXT_MARKER = "Preview only — nothing was sent."
PREVIEW_HTML_MARKER = " | Preview only — nothing was sent."


def _newsletter_for_delivery(newsletter: dict[str, object]) -> tuple[str, str]:
    """Newsletter draft text/html with the preview markers removed.

    The stored draft is a preview artifact: its text carries a
    "Preview only — nothing was sent." line and its HTML header
    carries the same note. A sent email must not claim it was
    never sent, so the markers are stripped here — at the one
    place where sending actually happens — and nowhere else.
    The stored draft itself is left untouched.
    """
    text = str(newsletter.get("text") or "")
    html = str(newsletter.get("html") or "")
    text = "\n".join(
        line for line in text.split("\n") if line.strip() != PREVIEW_TEXT_MARKER
    )
    html = html.replace(PREVIEW_HTML_MARKER, "")
    return text, html


def deliver_daily_market_report(
    db: Session,
    *,
    org_id: uuid.UUID,
    data: DailyMarketReportData,
    send: bool = False,
    retry_failed: bool = False,
) -> DeliverySummary:
    """Send the day's newsletter draft to active subscribers.

    Reuses the weekly delivery path verbatim — same subscriber
    list, same ``MarketReportDelivery`` dedup (subscriber +
    issue_key, so a re-run for the same day skips instead of
    re-sending), same unsubscribe handling. The email body is the
    stored newsletter draft with its preview markers stripped.

    Fails loudly instead of silently skipping: an empty draft
    raises before any send, and with ``send=True`` the weekly
    config validation raises when the provider is not configured.
    """
    text, html = _newsletter_for_delivery(data.newsletter or {})
    if not text.strip() or not html.strip():
        raise RuntimeError(
            f"Daily newsletter draft for {data.issue_key} is empty; "
            "refusing to send an empty email."
        )
    report = MarketReport(
        issue_key=data.issue_key,
        subject=str(data.newsletter.get("subject") or data.subject),
        region=data.region,
        generated_at=data.generated_at,
        # data_as_of is a calendar date here (see
        # _resolve_data_as_of); the deliver path never re-renders
        # the report from it — the text/html are already built —
        # so a date flows through safely.
        data_as_of=data.data_as_of,
        sections=(),
        text=text,
        html=html,
    )
    return deliver_market_report(
        db, org_id=org_id, report=report, send=send, retry_failed=retry_failed
    )


def serialize_daily_report(row: DailyMarketReport) -> dict[str, object]:
    """Public shape of a stored daily report (route output)."""
    payload = dict(row.payload or {})
    return {
        "issue_key": row.issue_key,
        "date": row.report_date.isoformat() if hasattr(row.report_date, "isoformat") else str(row.report_date),
        "subject": row.subject,
        "generated_at": row.generated_at.isoformat() if row.generated_at else None,
        # The resolved "Data as of" calendar date (AMS settlements
        # first, else the latest date actually used; None when
        # nothing carries a date). Stored in the payload by the
        # build; surfaced here so readers never re-derive it.
        "data_as_of": payload.get("data_as_of"),
        "text": row.text,
        "html": row.html,
        "futures": payload.get("futures"),
        "regional": payload.get("regional"),
        "best_bids": payload.get("best_bids"),
        "research": payload.get("research"),
        "newsletter": payload.get("newsletter"),
        "social_posts": payload.get("social_posts"),
        "articles": payload.get("articles"),
    }


# ---------------------------------------------------------------------------
# Loaders
# ---------------------------------------------------------------------------

def _load_futures_section(
    db: Session | None,
    report_date: date,
    settlements_payload: dict[str, object] | None,
) -> dict[str, object]:
    """Front-month settlements per strip commodity (AMS block)."""
    try:
        if settlements_payload is not None:
            payload = settlements_payload
            cache_state = "injected"
        elif db is None:
            return _empty_futures()
        else:
            cached = get_or_fetch(
                db,
                dataset=AMS_SETTLEMENTS_DATASET,
                cache_key=AMS_SETTLEMENTS_CACHE_KEY,
                source=AMS_SETTLEMENTS_SOURCE,
                fetcher=fetch_ams_futures_settlements,
            )
            payload = cached.payload
            cache_state = cached.cache_state
    except Exception:
        return _empty_futures()
    by_symbol = _settlements_by_symbol(payload)  # type: ignore[arg-type]
    as_of = payload.get("as_of") if isinstance(payload, dict) else None
    items: list[dict[str, object]] = []
    for commodity, exchange, root, months, unit, currency in STRIP_COMMODITIES:
        block = _commodity_block(
            commodity, exchange, root, months, unit, currency,
            report_date, by_symbol, str(as_of) if as_of else None,
        )
        priced = [c for c in block["contracts"] if c.get("price") is not None]
        if not priced:
            continue
        front = priced[0]
        items.append(
            {
                "commodity": commodity,
                "exchange": exchange,
                "symbol": front["symbol"],
                "contract_month": front["contract_month"],
                "settle": front["price"],
                "unit": unit,
                "currency": currency,
                "as_of": as_of,
                "priced_months": len(priced),
                "furthest_month": priced[-1]["contract_month"],
            }
        )
    if not items:
        return _empty_futures(as_of=str(as_of) if as_of else None)
    return {
        "kind": "futures",
        "title": "Futures settlements",
        "items": items,
        "empty": False,
        "empty_reason": None,
        "as_of": as_of,
        "cache_state": cache_state,
        "source": AMS_SETTLEMENTS_SOURCE,
        "delay_label": "End-of-day closing settlements (previous trading day)",
        "note": (
            "End-of-day closing settlements published by USDA AMS in "
            "its daily state grain bid reports (Futures Settlements "
            "block) — the previous trading day's closes, not live or "
            "intraday prices. Change is not published in the block, "
            "so no change is shown. " + CANOLA_NOTE
        ),
    }


def _empty_futures(as_of: str | None = None) -> dict[str, object]:
    return {
        "kind": "futures",
        "title": "Futures settlements",
        "items": [],
        "empty": True,
        "empty_reason": FUTURES_EMPTY_REASON,
        "as_of": as_of,
        "cache_state": None,
        "source": AMS_SETTLEMENTS_SOURCE,
        "delay_label": "End-of-day closing settlements (previous trading day)",
        "note": CANOLA_NOTE,
    }


def _load_regional_section(
    db: Session | None,
    regional_payload: dict[str, object] | None,
) -> dict[str, object]:
    """Sample of the latest regional-average / trade rows."""
    try:
        if regional_payload is not None:
            groups = regional_payload.get("groups") or []
        elif db is None:
            return _empty_regional()
        else:
            result = regional_prices_route(
                commodity=None,
                region=None,
                kind="all",
                limit=REGIONAL_SAMPLE_ROWS_PER_GROUP,
                convert_to=None,
                db=db,
            )
            groups = result.get("groups") or []
    except Exception:
        return _empty_regional()
    items: list[dict[str, object]] = []
    for group in groups[:REGIONAL_SAMPLE_GROUPS]:
        for row in (group.get("rows") or [])[:REGIONAL_SAMPLE_ROWS_PER_GROUP]:
            price = row.get("price")
            items.append(
                {
                    "region": row.get("region"),
                    "commodity_name": row.get("commodity_name"),
                    "price_kind": row.get("price_kind"),
                    "price": price,
                    "unit": row.get("unit"),
                    "currency": row.get("currency"),
                    "as_of": row.get("quote_date"),
                    "source": row.get("source"),
                }
            )
    if not items:
        return _empty_regional()
    return {
        "kind": "regional_prices",
        "title": "Regional prices",
        "items": items,
        "empty": False,
        "empty_reason": None,
        "note": (
            "Sample of the latest regional averages and trades — "
            "prices for a region, or prices something actually sold "
            "for — not standing cash bids at an elevator. Full list "
            "on /regional-prices."
        ),
    }


def _empty_regional() -> dict[str, object]:
    return {
        "kind": "regional_prices",
        "title": "Regional prices",
        "items": [],
        "empty": True,
        "empty_reason": REGIONAL_EMPTY_REASON,
        "note": (
            "Regional averages and completed trades — prices for a "
            "region, or prices something actually sold for — not "
            "standing cash bids at an elevator."
        ),
    }


def _load_research_rows(db: Session, org_id: uuid.UUID) -> list[dict[str, object]]:
    rows = db.execute(
        select(ResearchReport)
        .where(ResearchReport.org_id == org_id)
        .order_by(ResearchReport.report_date.desc())
        .limit(10)
    ).scalars().all()
    return [
        {
            "report_type": row.report_type,
            "commodity": row.commodity,
            "report_date": row.report_date,
            "vintage": row.vintage,
            "source": row.source,
            "payload": row.payload,
        }
        for row in rows
    ]


# ---------------------------------------------------------------------------
# 'Data as of' resolution + line rewriting
# ---------------------------------------------------------------------------

def _parse_as_of_date(value: object) -> date | None:
    """Parse a loose as-of value (date, datetime, or ISO string) to a calendar date."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value.strip():
        text = value.strip()
        try:
            return date.fromisoformat(text)
        except ValueError:
            pass
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
        except ValueError:
            return None
    return None


def _resolve_data_as_of(
    futures: dict[str, object],
    best_bids: dict[str, object],
    regional: dict[str, object],
) -> date | None:
    """The report's 'Data as of' date, in priority order.

    1. The AMS settlements date from the futures section — the
       daily report is anchored on that settlements day.
    2. The latest bid capture date actually used.
    3. The latest regional quote date actually used.
    None when no section carries a date: the caller omits the
    'Data as of' line rather than printing 'not available'.
    """
    parsed = _parse_as_of_date(futures.get("as_of"))
    if parsed is not None:
        return parsed
    parsed = _parse_as_of_date(best_bids.get("data_as_of"))
    if parsed is not None:
        return parsed
    regional_dates = [
        _parse_as_of_date(item.get("as_of"))
        for item in (regional.get("items") or [])
    ]
    dated = [d for d in regional_dates if d is not None]
    return max(dated) if dated else None


def _format_data_as_of_date(value: date) -> str:
    """A calendar date as the report prints it: 'December 4, 2026'."""
    return f"{value:%B} {value.day}, {value:%Y}"


def _with_data_as_of_text(text: str, as_of: date | None) -> str:
    """Set the report text's 'Data as of:' line to the resolved date.

    Replaces the line when present; inserts it after the subject
    when the text has none and a date exists; drops the line (and
    the extra blank line it leaves behind) when no date exists,
    instead of printing 'not available'.
    """
    lines = text.split("\n")
    target = next(
        (index for index, line in enumerate(lines) if line.startswith("Data as of:")),
        None,
    )
    if target is not None:
        if as_of is None:
            del lines[target]
            # The line sat between two blank lines; drop one blank
            # so the text does not gain a double gap.
            if (
                target > 0
                and target < len(lines)
                and lines[target - 1] == ""
                and lines[target] == ""
            ):
                del lines[target]
        else:
            lines[target] = f"Data as of: {_format_data_as_of_date(as_of)}"
    elif as_of is not None:
        insert_at = 2 if len(lines) >= 2 else len(lines)
        lines[insert_at:insert_at] = [
            f"Data as of: {_format_data_as_of_date(as_of)}",
            "",
        ]
    return "\n".join(lines)


_DATA_AS_OF_HTML_RE = re.compile(r"<p style='color:#4b5563'>Data as of .*?</p>")


def _with_data_as_of_html(html: str, as_of: date | None) -> str:
    """Set the report HTML's 'Data as of' paragraph to the resolved date.

    Replaces the paragraph when present; inserts it after the
    subject heading when the HTML has none and a date exists;
    drops the paragraph when no date exists, instead of printing
    'not available'.
    """
    match = _DATA_AS_OF_HTML_RE.search(html)
    if match is not None:
        if as_of is None:
            return html[: match.start()] + html[match.end() :]
        replacement = (
            f"<p style='color:#4b5563'>Data as of {_format_data_as_of_date(as_of)}</p>"
        )
        return html[: match.start()] + replacement + html[match.end() :]
    if as_of is None:
        return html
    paragraph = f"<p style='color:#4b5563'>Data as of {_format_data_as_of_date(as_of)}</p>"
    head, sep, tail = html.partition("</h1>")
    if sep:
        return head + sep + paragraph + tail
    return html + paragraph


# ---------------------------------------------------------------------------
# Rendering: futures + regional blocks inserted into the compiled report
# ---------------------------------------------------------------------------

def _futures_text_block(futures: dict[str, object]) -> str:
    lines = ["Futures settlements (end of day)", "-"]
    if futures.get("empty"):
        lines.append(str(futures.get("empty_reason")))
    else:
        for item in futures.get("items", []) or []:  # type: ignore[union-attr]
            lines.append(
                f"• {item.get('commodity')} {item.get('contract_month')} "
                f"({item.get('symbol')}) — settle {_format_settle(item.get('settle'), item.get('unit'))}"
            )
        if futures.get("as_of"):
            lines.append(f"As of {futures.get('as_of')} (end-of-day settlements).")
    lines.append(str(futures.get("note") or ""))
    return "\n".join(lines)


def _regional_text_block(regional: dict[str, object]) -> str:
    lines = ["Regional prices (sample)", "-"]
    if regional.get("empty"):
        lines.append(str(regional.get("empty_reason")))
    else:
        for item in regional.get("items", []) or []:  # type: ignore[union-attr]
            lines.append(
                f"• {item.get('region')} — {item.get('commodity_name')} "
                f"({_format_regional_price(item)})"
            )
        lines.append(str(regional.get("note") or ""))
    return "\n".join(lines)


def _futures_html_block(futures: dict[str, object]) -> str:
    if futures.get("empty"):
        body = f"<p>{escape(str(futures.get('empty_reason')))}</p>"
    else:
        rows = "".join(
            f"<li>{escape(str(item.get('commodity')))} {escape(str(item.get('contract_month')))} "
            f"({escape(str(item.get('symbol')))}) — settle {escape(_format_settle(item.get('settle'), item.get('unit')))}</li>"
            for item in futures.get("items", []) or []  # type: ignore[union-attr]
        )
        body = f"<ul>{rows}</ul>"
        if futures.get("as_of"):
            body += f"<p style='font-size:13px;color:#4b5563'>As of {escape(str(futures.get('as_of')))} (end-of-day settlements).</p>"
    note = f"<p style='font-size:13px;color:#4b5563'>{escape(str(futures.get('note') or ''))}</p>" if futures.get("note") else ""
    return f"<h2 style='margin-top:28px'>Futures settlements</h2>{body}{note}"


def _regional_html_block(regional: dict[str, object]) -> str:
    if regional.get("empty"):
        body = f"<p>{escape(str(regional.get('empty_reason')))}</p>"
    else:
        rows = "".join(
            f"<li>{escape(str(item.get('region')))} — {escape(str(item.get('commodity_name')))} "
            f"({escape(_format_regional_price(item))})</li>"
            for item in regional.get("items", []) or []  # type: ignore[union-attr]
        )
        body = f"<ul>{rows}</ul>"
    note = f"<p style='font-size:13px;color:#4b5563'>{escape(str(regional.get('note') or ''))}</p>" if regional.get("note") else ""
    return f"<h2 style='margin-top:28px'>Regional prices</h2>{body}{note}"


def _insert_futures_text(text: str, futures: dict[str, object]) -> str:
    """Insert the futures block right after the 'Data as of:' line.

    Falls back to right after the subject header when the report
    carries no as-of line (no date was available to print).
    """
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if line.startswith("Data as of:"):
            block = ["", _futures_text_block(futures), ""]
            return "\n".join(lines[: index + 1] + block + lines[index + 1 :])
    block = [_futures_text_block(futures), ""]
    insert_at = 2 if len(lines) >= 2 else len(lines)
    return "\n".join(lines[:insert_at] + block + lines[insert_at:])


def _insert_regional_text(text: str, regional: dict[str, object]) -> str:
    """Insert the regional block right before the 'View current bids' line."""
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if line.startswith("View current bids:"):
            block = [_regional_text_block(regional), ""]
            return "\n".join(lines[:index] + block + lines[index:])
    return text + "\n\n" + _regional_text_block(regional)


def _insert_futures_html(html: str, futures: dict[str, object]) -> str:
    """Insert the futures block right after the data-as-of paragraph.

    Falls back to right after the subject heading when the report
    carries no as-of paragraph (no date was available to print).
    Anchoring on the paragraph itself — not on the first </p> in
    the document, which would land inside a bid section once the
    as-of paragraph is gone.
    """
    block = _futures_html_block(futures)
    match = _DATA_AS_OF_HTML_RE.search(html)
    if match is not None:
        return html[: match.end()] + block + html[match.end() :]
    head, sep, tail = html.partition("</h1>")
    if sep:
        return head + sep + block + tail
    return html + block


def _insert_regional_html(html: str, regional: dict[str, object]) -> str:
    """Append the regional block before the closing container."""
    anchor = "</div></body></html>"
    if anchor in html:
        return html.replace(anchor, _regional_html_block(regional) + anchor, 1)
    return html + _regional_html_block(regional)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _as_number(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _format_settle(value: object, unit: object = None) -> str:
    """Settlements arrive in cents/bushel; display dollars and cents.

    Adam, 2026-12-16: report prices in $/bu, not ¢/bu. Meal
    ($/short ton) and oil (cents/pound) keep their own units,
    also in dollars.
    """
    number = _as_number(value)
    if number is None:
        return "n/a"
    unit_label = str(unit or "cents/bushel")
    if unit_label == "$/short ton":
        return f"${number:,.2f}/short ton"
    if unit_label == "cents/pound":
        return f"${number / 100:,.2f}/lb"
    return f"${number / 100:,.2f}/bu"


def _format_regional_price(item: dict[str, object]) -> str:
    price = _as_number(item.get("price"))
    unit = str(item.get("unit") or "bu")
    currency = str(item.get("currency") or "").strip()
    if price is None:
        return "n/a"
    label = f"${price:,.2f}/{unit}"
    if currency:
        label += f" {currency}"
    kind = str(item.get("price_kind") or "").strip()
    if kind:
        label += f" ({kind})"
    return label
