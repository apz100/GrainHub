"""Personalized daily email: bids near you + every new release.

Built on the stored daily report. Per subscriber:
- Best bids within their optional approximate location/radius
  (town/postal resolved against known elevator towns; approximate
  coordinates when supplied). No location = regional top bids from
  the daily report, labelled as such. Never guessed distances:
  rows without coordinates are excluded from radius results.
- Every new data release that day (research articles + research
  rows dated that day + futures settlements when new), each with
  headline, source/date, link, and its visual card
  (<DAILY_EMAIL_VISUAL_BASE_URL>/<date>/<slug>.png, same cards as
  social; no <img> when no base URL is configured).

Sending reuses MarketReportDelivery dedup + Resend SMTP and only
happens when the caller passes send=True AND approved=True.
Scheduled generation never sends.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from email.message import EmailMessage
from html import escape
import re
import statistics
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.company import Company
from app.models.location import Location
from app.models.market_report_delivery import MarketReportDelivery
from app.models.newsletter_subscriber import NewsletterSubscriber
from app.models.normalized_price import NormalizedPrice
from app.models.price_snapshot import PriceSnapshot
from app.services.location_geocoding import haversine_km
from app.services.market_report import DeliverySummary, _validate_delivery_config
from app.services.smtp_sender import send_smtp_message

VISUAL_SLUGS = {
    "wasde": "wasde", "export-sales": "export-sales",
    "export-inspections": "export-inspections",
    "crop-progress": "crop-progress",
    "commitments-of-traders": "cot", "drought": "drought",
    "barge": "barge", "commitments_of_traders": "cot",
    "grain_stocks": "nass-stocks", "crop_production": "crop-production",
    "cgc": "inventory-draw", "aafc": "supply", "statcan": "statcan-production",
    "ethanol": "ethanol", "crush": "crush", "cattle_on_feed": "cattle-on-feed",
    "futures": "futures", "top-bids": "top-bids", "basis": "basis-movers",
}
COMMODITIES = ("Corn", "Soybeans", "Wheat", "Canola")


@dataclass(frozen=True)
class Release:
    slug: str
    headline: str
    source: str
    as_of: str
    url: str
    visual_url: str | None


def _visual_url(day: date, slug: str) -> str | None:
    base = (settings.daily_email_visual_base_url or "").rstrip("/")
    return f"{base}/{day.isoformat()}/{slug}.png" if base else None


def collect_releases(data, report_date: date) -> list[Release]:
    """All releases new on report_date, deduped, headline+visual each."""
    out: dict[str, Release] = {}
    public = settings.market_report_public_url.rstrip("/")
    for article in getattr(data, "articles", []) or []:
        if not article.get("available"):
            continue
        as_of = str(article.get("as_of") or "")[:10]
        if as_of != report_date.isoformat():
            continue
        slug = VISUAL_SLUGS.get(str(article.get("slug")), str(article.get("slug")))
        out[slug] = Release(slug, str(article.get("headline") or article.get("title")),
                            str(article.get("source") or ""), as_of,
                            str(article.get("url") or public), _visual_url(report_date, slug))
    for row in getattr(data, "research", []) or []:
        as_of = str(row.get("vintage") or row.get("report_date") or "")[:10]
        if as_of != report_date.isoformat():
            continue
        key = str(row.get("report_type") or "research")
        slug = VISUAL_SLUGS.get(key, re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-"))
        if slug in out:
            continue
        out[slug] = Release(
            slug, f"{key.replace('_', ' ').title()} — {row.get('commodity')}",
            str(row.get("source") or ""), as_of,
            str(row.get("source_url") or f"{public}/research"),
            _visual_url(report_date, slug))
    futures = getattr(data, "futures", {}) or {}
    if futures.get("items") and str(futures.get("as_of") or "")[:10] == report_date.isoformat():
        out.setdefault("futures", Release(
            "futures", "Futures settlements", str(futures.get("source") or "USDA AMS"),
            report_date.isoformat(), f"{public}/futures",
            _visual_url(report_date, "futures")))
    return list(out.values())


def resolve_origin(db: Session, sub: NewsletterSubscriber) -> tuple[float, float, str] | None:
    if sub.latitude is not None and sub.longitude is not None:
        return float(sub.latitude), float(sub.longitude), sub.location_label or "your area"
    label = (sub.location_label or "").strip()
    postal = (sub.postal_code or "").strip().upper().replace(" ", "")
    if not label and not postal:
        return None
    town = label.split(",")[0].strip()
    query = select(Location.latitude, Location.longitude).where(
        Location.latitude.is_not(None), Location.longitude.is_not(None))
    if town:
        query = query.where(func.lower(Location.town) == town.lower())
    elif postal:
        query = query.where(func.upper(func.replace(Location.postal_code, " ", "")).like(postal[:3] + "%"))
    points = [(float(a), float(b)) for a, b in db.execute(query.limit(200)).all()]
    if not points:
        return None
    return (statistics.median(p[0] for p in points),
            statistics.median(p[1] for p in points), label or postal)


def personalized_bids(db: Session, sub: NewsletterSubscriber, report_date: date,
                      *, per_commodity: int = 3) -> dict:
    origin = resolve_origin(db, sub)
    if origin is None:
        return {"personalized": False, "origin_label": None, "radius_km": sub.radius_km,
                "bids": [], "note": "Add your town or postal code to get bids near you."}
    lat, lng, label = origin
    radius = int(sub.radius_km or 100)
    start = datetime.combine(report_date - timedelta(days=3), time.min, tzinfo=timezone.utc)
    end = datetime.combine(report_date + timedelta(days=1), time.min, tzinfo=timezone.utc)
    rows = db.execute(
        select(NormalizedPrice, PriceSnapshot, Location, Company)
        .join(PriceSnapshot, PriceSnapshot.id == NormalizedPrice.snapshot_id)
        .join(Location, Location.id == NormalizedPrice.location_id)
        .outerjoin(Company, Company.id == NormalizedPrice.company_id)
        .where(NormalizedPrice.cash_price_bu.is_not(None),
               NormalizedPrice.price_kind.in_(("cash_bid", "posted_cash")),
               PriceSnapshot.captured_at >= start, PriceSnapshot.captured_at < end,
               Location.latitude.is_not(None), Location.longitude.is_not(None))
        .order_by(PriceSnapshot.captured_at.desc()).limit(5000)).all()
    best: dict[tuple, dict] = {}
    for price, snap, loc, company in rows:
        dist = haversine_km(lat, lng, float(loc.latitude), float(loc.longitude))
        if dist > radius:
            continue
        commodity = next((c for c in COMMODITIES if c.lower() in (price.commodity_name or "").lower()), None)
        if not commodity:
            continue
        town = loc.town or loc.city or price.location
        company_name = company.name if company else (price.source_name or "Unknown")
        key = (commodity, price.currency or "", company_name.lower(), str(town).lower(),
                (price.delivery_label or price.delivery_end or "").lower())
        bid = {"commodity": commodity, "company": company_name, "town": town,
               "cash_price_bu": float(price.cash_price_bu),
               "basis": float(price.basis) if price.basis is not None else None,
               "currency": price.currency, "delivery": price.delivery_label or price.delivery_end,
               "distance_km": round(dist), "captured_at": snap.captured_at.isoformat()}
        if key not in best or bid["cash_price_bu"] > best[key]["cash_price_bu"]:
            best[key] = bid
    bids: list[dict] = []
    for commodity in COMMODITIES:
        for currency in sorted({b["currency"] or "" for b in best.values() if b["commodity"] == commodity}):
            group = sorted((b for b in best.values()
                            if b["commodity"] == commodity and (b["currency"] or "") == currency),
                           key=lambda b: -b["cash_price_bu"])[:per_commodity]
            bids.extend(group)
    return {"personalized": True, "origin_label": label, "radius_km": radius,
            "bids": bids,
            "note": None if bids else f"No bids with known locations within {radius} km of {label} in the last 3 days."}


def render_daily_email(data, sub: NewsletterSubscriber, bids: dict,
                       releases: list[Release]) -> tuple[str, str, str]:
    day: date = data.report_date
    subject = f"GrainBids Daily — {day:%B} {day.day}, {day.year}"
    public = settings.market_report_public_url.rstrip("/")
    greeting = f"Hi {sub.first_name}," if sub.first_name else "Hi,"
    if bids["personalized"]:
        heading = f"Best bids within {bids['radius_km']} km of {bids['origin_label']}"
    else:
        heading = "Top bids"
    lines = [subject, "", greeting, "", heading, "-"]
    html_bids = []
    if bids["bids"]:
        for b in bids["bids"]:
            basis = f"; basis {b['basis']:+.2f}" if b["basis"] is not None else ""
            cur = f" {b['currency']}" if b["currency"] else ""
            lines.append(f"• {b['commodity']}: {b['company']} – {b['town']} — "
                         f"${b['cash_price_bu']:.2f}/bu{cur}{basis}; {b['distance_km']} km"
                         + (f"; {b['delivery']}" if b["delivery"] else ""))
            html_bids.append(f"<li><b>{escape(b['commodity'])}</b>: {escape(str(b['company']))} – "
                             f"{escape(str(b['town']))} — <b>${b['cash_price_bu']:.2f}/bu{escape(cur)}</b>"
                             f"{escape(basis)}; {b['distance_km']} km</li>")
    elif bids["personalized"]:
        lines.append(bids["note"]); html_bids.append(f"<p>{escape(bids['note'])}</p>")
    else:
        lines.append(bids["note"]); html_bids.append(f"<p>{escape(bids['note'])}</p>")
        # Regional fallback from the daily report itself.
        for section in (data.best_bids.get("sections") or []):
            for row in (section.get("top_bids") or [])[:1]:
                lines.append(f"• {section.get('commodity')}: {row.get('company_name') or row.get('location')} — ${float(row['cash_price_bu']):.2f}/bu")
    lines += ["", "New data releases", "-"]
    html_releases = []
    if releases:
        for r in releases:
            lines.append(f"• {r.headline} ({r.source}, {r.as_of}) — {r.url}")
            img = (f"<img src='{escape(r.visual_url)}' alt='{escape(r.headline)}' "
                   f"style='width:100%;max-width:640px;border-radius:12px'>" if r.visual_url else "")
            html_releases.append(
                f"<div style='margin:20px 0'><h3 style='margin:0 0 6px'>"
                f"<a href='{escape(r.url)}' style='color:#14532d'>{escape(r.headline)}</a></h3>"
                f"<p style='margin:0 0 8px;color:#4b5563;font-size:13px'>{escape(r.source)} · {escape(r.as_of)}</p>{img}</div>")
    else:
        lines.append("No new data releases today.")
        html_releases.append("<p>No new data releases today.</p>")
    lines += ["", f"Full board: {public}", "",
              "Posted bids only, before freight. Verify before selling."]
    html = ("<!doctype html><html><body style='margin:0;background:#f3f4f6;font-family:Arial,sans-serif;color:#111827'>"
            "<div style='max-width:680px;margin:0 auto;background:white;padding:32px'>"
            f"<h1 style='margin-top:0'>{escape(subject)}</h1><p>{escape(greeting)}</p>"
            f"<h2>{escape(heading)}</h2><ul>{''.join(html_bids)}</ul>"
            f"<h2>New data releases</h2>{''.join(html_releases)}"
            f"<p><a href='{public}'>Full board on GrainBids</a></p>"
            "<p style='font-size:12px;color:#6b7280'>Posted bids only, before freight. Verify before selling.</p>"
            "</div></body></html>")
    return subject, "\n".join(lines), html


def deliver_daily_email(db: Session, *, org_id: uuid.UUID, data,
                        send: bool = False, approved: bool = False,
                        retry_failed: bool = False) -> DeliverySummary:
    """Send personalized daily email. Approval is explicit and separate."""
    subscribers = db.execute(select(NewsletterSubscriber)
        .where(NewsletterSubscriber.status == "active")
        .order_by(NewsletterSubscriber.created_at.asc())).scalars().all()
    if not send:
        return DeliverySummary(data.issue_key, len(subscribers), 0, 0, 0, True)
    if not approved:
        raise RuntimeError("Daily email send refused: explicit approval required (--approved).")
    _validate_delivery_config()
    releases = collect_releases(data, data.report_date)
    sent = skipped = failed = 0
    for sub in subscribers:
        existing = db.execute(select(MarketReportDelivery).where(
            MarketReportDelivery.subscriber_id == sub.id,
            MarketReportDelivery.issue_key == data.issue_key)).scalar_one_or_none()
        if existing is not None and (existing.status != "failed" or not retry_failed):
            skipped += 1; continue
        if sub.unsubscribe_token is None:
            sub.unsubscribe_token = uuid.uuid4(); db.commit()
        subject, text, html = render_daily_email(
            data, sub, personalized_bids(db, sub, data.report_date), releases)
        delivery = existing or MarketReportDelivery(
            org_id=org_id, subscriber_id=sub.id, issue_key=data.issue_key,
            subject=subject, status="pending")
        delivery.subject, delivery.status, delivery.error_message = subject, "pending", None
        if existing is None:
            db.add(delivery)
        db.commit()
        try:
            send_smtp_message(_message(sub, subject, text, html))
            delivery.status = "sent"; delivery.sent_at = datetime.now(timezone.utc); sent += 1
        except Exception as exc:
            delivery.status = "failed"; delivery.error_message = str(exc)[:2000]; failed += 1
        db.commit()
    return DeliverySummary(data.issue_key, len(subscribers), sent, skipped, failed, False)


def _message(sub, subject, text, html) -> EmailMessage:
    base = settings.market_report_unsubscribe_url
    if not base:
        raise RuntimeError("MARKET_REPORT_UNSUBSCRIBE_URL is required")
    url = f"{base.rstrip('/')}?token={sub.unsubscribe_token}"
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.market_report_email_from
    msg["To"] = sub.email
    msg["List-Unsubscribe"] = f"<{url}>"
    msg["List-Unsubscribe-Post"] = "List-Unsubscribe, One-Click"
    msg.set_content(text + f"\n\nUnsubscribe: {url}")
    msg.add_alternative(html.replace("</div></body></html>",
        f"<p style='font-size:12px'><a href='{escape(url)}'>Unsubscribe</a></p></div></body></html>"),
        subtype="html")
    return msg
