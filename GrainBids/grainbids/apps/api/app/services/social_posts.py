"""Daily social-post drafts (staging only — nothing is posted).

Builds the day's post text from real numbers already assembled
for the daily market report: front-month futures settlements,
top cash bids, and a regional highlight. Nothing is ever posted
from this module — there are no GrainBids social accounts yet,
so there is nowhere to post to. Drafts are stored on the daily
report record for review (see ``app.services.daily_market_report``)
and can be copied out by hand until accounts + a posting step
exist (gates in ``docs/daily-newsletter-reports.md``).

Honesty rules (same as the reports):
- Only numbers passed in are used; nothing is invented.
- No day-over-day move is ever claimed — no prior-day prices
  are stored, so a draft only ever states today's levels.
- Every draft carries its as-of date. A draft built from empty
  sections is marked ``postable: False`` — there is nothing worth
  posting that day — instead of dressing up an empty state.
- Character limits are enforced in code: X 280, Facebook 500,
  LinkedIn 700 (self-imposed staging caps). If the full text does
  not fit, facts are dropped from the end — never cut mid-number.
"""

from __future__ import annotations

from datetime import date

X_LIMIT = 280
FACEBOOK_LIMIT = 500
LINKEDIN_LIMIT = 700

PUBLIC_URL = "https://grainbids.com"


def _fmt_settle(value: object, unit: object = None) -> str | None:
    """Settlements arrive in cents/bushel; display $/bu (Adam, 2026-12-16)."""
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    unit_label = str(unit or "cents/bushel")
    if unit_label == "$/short ton":
        return f"${number:,.2f}/short ton"
    if unit_label == "cents/pound":
        return f"${number / 100:,.2f}/lb"
    return f"${number / 100:,.2f}/bu"


def _fmt_cash(value: object) -> str | None:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return f"${number:,.2f}/bu"


def _fit(segments: list[str], limit: int) -> str:
    """Join segments with spaces, dropping from the end until it fits."""
    kept = list(segments)
    while kept and len(" ".join(kept)) > limit:
        kept.pop()
    return " ".join(kept)


def build_social_posts(
    *,
    report_date: date,
    futures_items: list[dict[str, object]] | None = None,
    regional_items: list[dict[str, object]] | None = None,
    top_bids: list[dict[str, object]] | None = None,
    futures_as_of: str | None = None,
    bids_as_of: str | None = None,
) -> list[dict[str, object]]:
    """Draft one post per platform from today's real numbers."""
    futures_items = list(futures_items or [])
    regional_items = list(regional_items or [])
    top_bids = list(top_bids or [])
    date_label = f"{report_date:%b} {report_date.day}"
    as_of = futures_as_of or bids_as_of or report_date.isoformat()
    has_data = bool(futures_items or regional_items or top_bids)

    futures_bits: list[str] = []
    for item in futures_items[:3]:
        settle = _fmt_settle(item.get("settle"), item.get("unit"))
        if settle is None:
            continue
        name = str(item.get("commodity") or "").strip()
        month = str(item.get("contract_month") or "").strip()
        futures_bits.append(f"{name} {month} settle {settle}")

    bid_bits: list[str] = []
    for row in top_bids[:2]:
        cash = _fmt_cash(row.get("cash_price_bu"))
        if cash is None:
            continue
        # Tight social/card labels: compact name (LAC, Adam 2026-12-28).
        from app.services.company_display import compact_company_name

        company = compact_company_name(str(row.get("company_name") or "").strip()) or ""
        location = str(row.get("location") or "").strip()
        label = f"{company} — {location}" if company and location and company.casefold() != location.casefold() else (company or location or "Top bid")
        bid_bits.append(f"{label} {cash}")

    regional_bit: str | None = None
    if regional_items:
        first = regional_items[0]
        price = first.get("price")
        unit = str(first.get("unit") or "bu")
        try:
            price_text = f"${float(price):,.2f}/{unit}"  # type: ignore[arg-type]
        except (TypeError, ValueError):
            price_text = None
        if price_text:
            regional_bit = (
                f"{first.get('region')} {first.get('commodity_name')} "
                f"{first.get('price_kind', 'regional average')}: {price_text}"
            )

    posts: list[dict[str, object]] = []

    x_segments = [f"GrainBids daily — {date_label}:"]
    if futures_bits:
        x_segments.append(", ".join(futures_bits) + f" (EOD settlements, as of {as_of}).")
    if bid_bits:
        x_segments.append("Top cash: " + "; ".join(bid_bits) + ".")
    x_segments.append(f"Full report: {PUBLIC_URL}")
    x_text = _fit(x_segments, X_LIMIT) if has_data else (
        f"GrainBids daily — {date_label}: no new market data on file for today. "
        f"Full report: {PUBLIC_URL}"
    )
    posts.append({
        "platform": "x",
        "text": x_text,
        "chars": len(x_text),
        "limit": X_LIMIT,
        "within_limit": len(x_text) <= X_LIMIT,
        "postable": has_data,
        "as_of": as_of,
    })

    fb_lines = [f"GrainBids daily market update — {date_label}."]
    if futures_bits:
        fb_lines.append("Futures settlements (end of day, USDA AMS, as of " f"{as_of}): " + "; ".join(futures_bits) + ".")
    if bid_bits:
        fb_lines.append("Top cash bids: " + "; ".join(bid_bits) + ".")
    if regional_bit:
        fb_lines.append(f"Regional: {regional_bit}.")
    if not has_data:
        fb_lines.append("No new market data on file for today.")
    fb_lines.append(f"Full report: {PUBLIC_URL}")
    fb_text = _fit(fb_lines, FACEBOOK_LIMIT)
    posts.append({
        "platform": "facebook",
        "text": fb_text,
        "chars": len(fb_text),
        "limit": FACEBOOK_LIMIT,
        "within_limit": len(fb_text) <= FACEBOOK_LIMIT,
        "postable": has_data,
        "as_of": as_of,
    })

    li_lines = [f"GrainBids daily market update — {date_label}."]
    if futures_bits:
        li_lines.append(
            "Closing futures settlements (end of day, published by USDA AMS, as of "
            f"{as_of}): " + "; ".join(futures_bits) + "."
        )
    if bid_bits:
        li_lines.append("Top posted cash bids: " + "; ".join(bid_bits) + ".")
    if regional_bit:
        li_lines.append(f"Regional highlight: {regional_bit}.")
    if not has_data:
        li_lines.append("No new market data on file for today.")
    li_lines.append(
        "Posted-bid snapshot only, not a delivered-netback recommendation. "
        f"Full report: {PUBLIC_URL}"
    )
    li_text = _fit(li_lines, LINKEDIN_LIMIT)
    posts.append({
        "platform": "linkedin",
        "text": li_text,
        "chars": len(li_text),
        "limit": LINKEDIN_LIMIT,
        "within_limit": len(li_text) <= LINKEDIN_LIMIT,
        "postable": has_data,
        "as_of": as_of,
    })

    return posts


# Article posts: one draft per platform for the freshest recent article.
# An article is postable when its data date (as_of) is within the last
# ARTICLE_POST_FRESH_DAYS days of the report date. The data date is the
# release's own date (week ending / map date / report date), so a fresh
# release gets one post and an old one gets none.
#
# WASDE is never auto-posted: the PSD payload carries no release date,
# so its as_of is a marketing-year label ("2026/27 marketing year"),
# not a date. WASDE is linked from the newsletter instead. If a
# release date is ever added to the PSD payload, WASDE will start
# posting on the same rule as the others.
ARTICLE_POST_FRESH_DAYS = 3


def _article_date(raw: object) -> date | None:
    """Parse an article's YYYY-MM-DD data date; None when there is none."""
    if raw is None:
        return None
    text = str(raw).strip()
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def build_article_posts(
    articles: list[dict] | None,
    report_date: date,
) -> list[dict]:
    """Draft one post per platform for the freshest recent article.

    Returns [] when no available article is fresh. Drafts only —
    nothing is posted (same rule as the daily posts).
    """
    fresh: list[tuple[date, dict]] = []
    for article in articles or []:
        if not article.get("available"):
            continue
        as_of = _article_date(article.get("as_of"))
        if as_of is None:
            continue
        age = (report_date - as_of).days
        if 0 <= age <= ARTICLE_POST_FRESH_DAYS:
            fresh.append((as_of, article))
    if not fresh:
        return []
    # Freshest first; the list is in registry order, so a tie keeps the
    # earlier-registered article (stable sort).
    fresh.sort(key=lambda item: item[0], reverse=True)
    article = fresh[0][1]
    as_of = fresh[0][0].isoformat()

    # The link must survive: the headline is shortened word by word
    # (a word boundary never splits a number) until headline + link
    # fits. The link itself is never dropped or cut.
    link = f"Read: {article['url']}"
    headline = str(article["headline"])
    posts = []
    for platform, limit in (
        ("x", X_LIMIT),
        ("facebook", FACEBOOK_LIMIT),
        ("linkedin", LINKEDIN_LIMIT),
    ):
        room = limit - len(link) - 1
        kept: list[str] = []
        length = 0
        for word in headline.split():
            piece = word if not kept else f" {word}"
            if length + len(piece) > room:
                break
            kept.append(piece)
            length += len(piece)
        short_headline = "".join(kept)
        text = f"{short_headline} {link}".strip() if short_headline else link
        posts.append({
            "platform": platform,
            "text": text,
            "chars": len(text),
            "limit": limit,
            "within_limit": len(text) <= limit,
            "postable": True,
            "as_of": as_of,
            "article_slug": article["slug"],
            "kind": "article",
        })
    return posts
