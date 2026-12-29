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
from app.services.crop_class import CROP_CLASS_LABELS, DEFERRED, classify_crop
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
        return {"personalized": False, "origin_label": None, "radius_km": 80,
                "radius_label": "50 miles" if edition_for_subscriber(sub) == "us" else "80 km",
                "bids": [], "note": "Add your town or postal code to get bids near you."}
    lat, lng, label = origin
    # Adam, 2026-12-29 (revised same day): best local bids =
    # within 80 km of their county/town in Canada, 50 miles
    # (~80 km) in the U.S. Fixed radius (stored value was an
    # unchosen default), so existing subscribers get it too.
    radius = 80
    radius_label = "50 miles" if edition_for_subscriber(sub) == "us" else "80 km"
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
        # Best prices are old crop (nearby delivery) or new crop
        # (next harvest: soy Oct/Nov vs Nov futures, corn Nov/Dec
        # vs Dec futures) only — far-deferred rows never top the
        # email (Adam, 2026-12-29; services/crop_class.py).
        crop = classify_crop(commodity, price.delivery_label or price.delivery_end,
                             price.futures_month, today=report_date)
        if crop == DEFERRED:
            continue
        town = loc.town or loc.city or price.location
        company_name = company.name if company else (price.source_name or "Unknown")
        key = (commodity, price.currency or "", company_name.lower(), str(town).lower(),
                (price.delivery_label or price.delivery_end or "").lower())
        bid = {"commodity": commodity, "company": _coop(company_name), "town": town,
               "state_province": getattr(loc, "state_province", None),
               "cash_price_bu": float(price.cash_price_bu),
               "basis": float(price.basis) if price.basis is not None else None,
               "currency": price.currency, "delivery": price.delivery_label or price.delivery_end,
               "crop_class": crop, "crop_label": CROP_CLASS_LABELS.get(crop, ""),
               "distance_km": round(dist), "captured_at": snap.captured_at.isoformat()}
        if key not in best or bid["cash_price_bu"] > best[key]["cash_price_bu"]:
            best[key] = bid
    bids: list[dict] = []
    for commodity in COMMODITIES:
        for currency in sorted({b["currency"] or "" for b in best.values() if b["commodity"] == commodity}):
            # Old crop and new crop ranked separately — a new-crop
            # harvest bid never crowds out the nearby best, or
            # vice versa (Adam, 2026-12-29).
            for crop in ("old_crop", "new_crop", "unknown"):
                group = sorted((b for b in best.values()
                                if b["commodity"] == commodity
                                and (b["currency"] or "") == currency
                                and b.get("crop_class", "unknown") == crop),
                               key=lambda b: -b["cash_price_bu"])[:per_commodity]
                bids.extend(group)
    return {"personalized": True, "origin_label": label, "radius_km": radius,
            "radius_label": radius_label, "bids": bids,
            "note": None if bids else f"No bids with known locations within {radius_label} of {label} in the last 3 days."}

# --- Canada / U.S. editions (v8 template, Dec 27 night) -------------------
# Ordering is locked: Pricing first (best bids near you, then basis
# movers directly under top bids), then Markets, Inventory, Transport.
# Card images, never HTML data tables. CAD/USD never blended.
_CA_PROVINCES = {"ON","QC","MB","SK","AB","BC","NB","NS","PE","NL","YT","NT","NU",
                 "ONTARIO","QUEBEC","QUÉBEC","MANITOBA","SASKATCHEWAN","ALBERTA",
                 "BRITISH COLUMBIA","NEW BRUNSWICK","NOVA SCOTIA","PRINCE EDWARD ISLAND",
                 "NEWFOUNDLAND","CANADA","EASTERN CANADA","WESTERN CANADA"}
_US_STATES = {"AL","AK","AZ","AR","CA","CO","CT","DE","FL","GA","HI","ID","IL","IN",
              "IA","KS","KY","LA","ME","MD","MA","MI","MN","MS","MO","MT","NE","NV",
              "NH","NJ","NM","NY","NC","ND","OH","OK","OR","PA","RI","SC","SD","TN",
              "TX","UT","VT","VA","WA","WV","WI","WY","TENNESSEE","IOWA","ILLINOIS",
              "INDIANA","OHIO","MICHIGAN","MINNESOTA","WISCONSIN","MISSOURI",
              "NEBRASKA","SOUTH DAKOTA","NORTH DAKOTA","KANSAS","UNITED STATES","USA"}
_RELEASE_CATEGORY = {
    "wasde": "MARKETS", "cot": "MARKETS", "crush": "MARKETS", "ethanol": "MARKETS",
    "cattle-on-feed": "MARKETS", "drought": "MARKETS", "crop-progress": "MARKETS",
    "crop-production": "MARKETS", "export-sales": "MARKETS", "futures": "MARKETS",
    "nass-stocks": "INVENTORY", "inventory-draw": "INVENTORY",
    "statcan-production": "INVENTORY", "supply": "MARKETS",
    "export-inspections": "TRANSPORT", "barge": "TRANSPORT",
}
_CATEGORY_NOTE = {"PRICING": "$/bu", "MARKETS": "futures · supply",
                  "INVENTORY": "stocks", "TRANSPORT": "exports · shipments"}
# Adam Dec 27 night (v9): U.S. edition has no "Also in Canada" section —
# Canadian releases never render there. Canada keeps "Also in the U.S."
_CA_ONLY_SLUGS = {"inventory-draw", "supply", "statcan-production",
                  "cgc", "aafc", "statcan"}


def edition_for_subscriber(sub) -> str:
    """'ca' or 'us' from postal/ZIP, then location, then coordinates.

    Region is NOT trusted alone: signup defaults it to Eastern Ontario.
    Ambiguous subscribers get Canada (the historic default) and the
    footer carries a switch-edition link; first sends are checked by hand.
    An explicit sub.edition ('ca'/'us') always wins over inference.
    """
    explicit = (getattr(sub, "edition", None) or "").strip().lower()
    if explicit in ("ca", "us"):
        return explicit
    postal = (getattr(sub, "postal_code", None) or "").strip().upper().replace(" ", "")
    if re.fullmatch(r"[A-Z]\d[A-Z]\d[A-Z]\d", postal):
        return "ca"
    if re.fullmatch(r"\d{5}(-\d{4})?", postal):
        return "us"
    for value in (getattr(sub, "location_label", None), getattr(sub, "region", None)):
        text = (value or "").strip().upper()
        if not text or text == "EASTERN ONTARIO":
            continue
        tail = text.rsplit(",", 1)[-1].strip()
        if tail in _CA_PROVINCES or text in _CA_PROVINCES:
            return "ca"
        if tail in _US_STATES or text in _US_STATES:
            return "us"
    lat, lng = getattr(sub, "latitude", None), getattr(sub, "longitude", None)
    if lat is not None and lng is not None:
        return "ca" if float(lat) >= 49.0 else "us"
    return "ca"


def _coop(name: str) -> str:
    # Tight email bid lines: compact company name (LAC, Coop —
    # Adam 2026-12-28). Shared helper keeps every surface in sync.
    from app.services.company_display import compact_company_name

    return compact_company_name(str(name)) or str(name)


def _cat_band(name: str, note: str) -> str:
    return (f"<tr><td class='pad' style='padding:36px 36px 0'>"
            f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0'><tr>"
            f"<td style='background:#061a12;border-radius:10px;padding:12px 16px'>"
            f"<span style='font-family:Georgia,serif;font-size:19px;letter-spacing:3px;color:#ffffff'>{name}</span>"
            f"<span style='float:right;font-size:11px;color:#c9d8cd;padding-top:5px'>{escape(note)}</span>"
            f"</td></tr></table></td></tr>")


def _section(eyebrow: str, head: str, body: str, meta: str | None = None,
             source: str | None = None) -> str:
    m = (f"<p style='font-size:12.5px;line-height:1.55;color:#5c6b5f;margin:6px 0 0'>{escape(meta)}</p>"
         if meta else "")
    src = (f"<div style='font-size:11.5px;color:#8a948a;padding-top:10px'>{source}</div>"
           if source else "")
    return (f"<tr><td class='pad' style='padding:28px 36px 0'>"
            f"<div style='font-size:10.5px;font-weight:800;letter-spacing:2.5px;color:#8a6d00'>{escape(eyebrow)}</div>"
            f"<div style='font-family:Georgia,serif;font-size:20px;line-height:1.3;color:#0b2e1e;padding-top:5px'>{escape(head)}</div>"
            f"{m}{body}{src}</td></tr>")


def _card(url: str | None, alt: str, width: int = 568) -> str:
    if not url:
        return ""
    return (f"<img src='{escape(url)}' width='{width}' alt='{escape(alt)}' "
            f"style='width:100%;max-width:{width}px;border-radius:12px;display:block;margin:14px auto 0'>")


def render_daily_email(data, sub: NewsletterSubscriber, bids: dict,
                       releases: list[Release], edition: str | None = None) -> tuple[str, str, str]:
    """Canada/U.S. edition render (v9). Card sections by category,
    Pricing first, basis movers under top bids, futures prior-day
    settlement labelled, CAD/USD never blended."""
    day: date = data.report_date
    edition = edition or edition_for_subscriber(sub)
    is_ca = edition == "ca"
    if not is_ca:  # v9: no "Also in Canada" in the U.S. edition
        releases = [r for r in releases if r.slug not in _CA_ONLY_SLUGS]
    currency = "CAD" if is_ca else "USD"
    subject = f"GrainBids Daily — {day:%B} {day.day}, {day.year}"
    public = settings.market_report_public_url.rstrip("/")
    # Adam, 2026-12-29: emails say "Hey [name]".
    greeting = f"Hey {sub.first_name}," if sub.first_name else "Hey there,"
    scope = ("Cash bids, basis, futures, stocks, supply, exports, crush, vessels and rail — Canada first."
             if is_ca else
             "Cash bids, basis, futures, export sales, stocks, crush, inspections and barge — U.S. first.")
    lede = releases[0].headline if releases else (
        "Today's best bids, basis movers and the latest stocks and shipments.")
    radius_label = bids.get("radius_label") or (
        "50 miles" if not is_ca else f"{bids['radius_km']} km")
    heading = (f"Best bids within {radius_label} of {bids['origin_label']}"
               if bids["personalized"] else "Top bids")

    # ---- plain text (mirrors the HTML structure) ----
    lines = [subject, "", greeting, "", lede, "", "PRICING", heading, "-"]
    bid_rows_html = []
    shown = [b for b in bids["bids"] if not b.get("currency") or b["currency"] == currency]
    if shown:
        for b in shown:
            basis = f"; basis {b['basis']:+.2f}" if b["basis"] is not None else ""
            place = b["town"] + (f", {b['state_province']}" if b.get("state_province") else "")
            crop_txt = f" ({b['crop_label'].lower()})" if b.get("crop_label") and b.get("crop_class") in ("old_crop", "new_crop") else ""
            dist_txt = (f"{round(b['distance_km'] * 0.621371)} mi" if not is_ca
                        else f"{b['distance_km']} km")
            lines.append(f"• {b['commodity']}{crop_txt}: {b['company']} – {place} — "
                         f"${b['cash_price_bu']:.2f}/bu {currency}{basis}; {dist_txt}"
                         + (f"; {b['delivery']}" if b["delivery"] else ""))
            basis_html = (f"<div style='font-size:11px;color:#8a6d00;font-weight:700'>basis {b['basis']:+.2f}</div>"
                          if b["basis"] is not None else "")
            bid_rows_html.append(
                "<table role='presentation' width='100%' cellpadding='0' cellspacing='0' "
                "style='border-bottom:1px solid #e6dfc9'><tr>"
                f"<td style='padding:12px 0'><div style='font-size:15px;font-weight:700;color:#14231a'>"
                f"{escape(str(b['company']))} – {escape(str(place))}</div>"
                f"<div style='font-size:12.5px;color:#5c6b5f;padding-top:2px'>{escape(b['commodity'])}{escape(crop_txt)} · {currency}"
                + (f" · {escape(str(b['delivery']))}" if b["delivery"] else "")
                + f" · {dist_txt}</div></td>"
                f"<td align='right' style='padding:12px 0'><div style='font-size:20px;font-weight:800;color:#0b2e1e'>"
                f"${b['cash_price_bu']:.2f}</div>{basis_html}</td></tr></table>")
    else:
        note = bids.get("note") or "Add your town or postal code to get bids near you."
        lines.append(note)
        bid_rows_html.append(f"<p style='font-size:14px;line-height:1.6;color:#3d4a40'>{escape(note)}</p>")
        for section in (data.best_bids.get("sections") or []):
            for row in (section.get("top_bids") or [])[:1]:
                if row.get("currency") and row["currency"] != currency:
                    continue
                lines.append(f"• {section.get('commodity')}: "
                             f"{_coop(row.get('company_name') or row.get('location'))} — "
                             f"${float(row['cash_price_bu']):.2f}/bu {currency}")

    # ---- category sections ----
    by_cat: dict[str, list[Release]] = {c: [] for c in ("MARKETS", "INVENTORY", "TRANSPORT")}
    for r in releases:
        by_cat[_RELEASE_CATEGORY.get(r.slug, "MARKETS")].append(r)

    futures = getattr(data, "futures", {}) or {}
    futures_items = futures.get("items") or []
    contents = [("PRICING", "Best bids near you · basis movers")]
    if futures_items or by_cat["MARKETS"]:
        contents.append(("MARKETS", "Futures settlement" + (" · new releases" if by_cat["MARKETS"] else "")))
    if by_cat["INVENTORY"]:
        contents.append(("INVENTORY", " · ".join(r.headline for r in by_cat["INVENTORY"])[:80]))
    if by_cat["TRANSPORT"]:
        contents.append(("TRANSPORT", " · ".join(r.headline for r in by_cat["TRANSPORT"])[:80]))
    contents_html = "".join(
        f"<tr><td style='padding:7px 0;border-bottom:1px solid #e6dfc9;font-size:13px;color:#3d4a40'>"
        f"<b style='color:#0b2e1e;letter-spacing:1px;font-size:11px'>{k}</b>&nbsp;&nbsp;{escape(v)}</td></tr>"
        for k, v in contents)

    body = [f"<tr><td class='pad' style='padding:20px 36px 0'>"
            f"<div style='background:#f3efe0;border:1px solid #e6dfc9;border-radius:12px;padding:14px 18px 8px'>"
            f"<div style='font-size:10.5px;font-weight:800;letter-spacing:2.5px;color:#8a6d00;padding-bottom:4px'>IN TODAY'S REPORT</div>"
            f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0'>{contents_html}</table></div></td></tr>"]
    body.append(_cat_band("PRICING", f"{currency} · $/bu"))
    body.append(_section("BEST BIDS NEAR YOU" if bids["personalized"] else "TOP BIDS",
                         heading, "".join(bid_rows_html),
                         meta=f"{currency}, $/bu · basis under cash. One price per commodity."))
    body.append("<tr><td align='center' style='padding:20px 36px 2px'>"
                f"<a href='{public}/best-bids' style='background:#0b2e1e;color:#ffffff;font-size:14px;"
                "font-weight:800;text-decoration:none;padding:13px 32px;border-radius:999px;"
                "display:inline-block'>See every bid near you →</a></td></tr>")
    # Basis movers directly under top bids — card when visuals are hosted.
    basis_url = _visual_url(day, "basis-movers-eastern" if is_ca else "basis-movers")
    body.append(_section("BASIS MOVERS · EASTERN CANADA" if is_ca else "BASIS MOVERS",
                         "Biggest basis move per commodity",
                         _card(basis_url, "Biggest basis move per commodity, corn, soybeans and wheat")
                         + "<p style='font-size:14px;line-height:1.6;color:#3d4a40;margin:14px 0 0'>"
                           "Biggest move per commodity, one per company, $/bu. No move is said plainly.</p>",
                         meta=f"Basis change to {day:%B} {day.day}, {day.year}"))
    lines += ["", "Basis movers: biggest move per commodity, one per company."]

    if futures_items or by_cat["MARKETS"]:
        body.append(_cat_band("MARKETS", _CATEGORY_NOTE["MARKETS"]))
        lines += ["", "MARKETS"]
    if futures_items:
        as_of = str(futures.get("as_of") or "")[:10]
        rows, text_rows = [], []
        for item in futures_items:
            settle = item.get("settle")
            if settle is None:
                continue
            label = f"{item.get('commodity')} {item.get('contract_month') or ''}".strip()
            rows.append(f"<div style='font-size:14px;color:#3d4a40;padding:6px 0;border-bottom:1px solid #e6dfc9'>"
                        f"{escape(label)} <b style='float:right;color:#0b2e1e'>${float(settle):.2f}/bu</b></div>")
            text_rows.append(f"• {label}: ${float(settle):.2f}/bu")
        body.append(_section("FUTURES", "Prior-day settlement, labelled", "".join(rows),
                             meta=f"End-of-day settlement{f' · {as_of}' if as_of else ''} · never intraday."))
        lines += ["Futures — prior-day settlement" + (f" ({as_of})" if as_of else "")] + text_rows

    for cat in ("MARKETS", "INVENTORY", "TRANSPORT"):
        if cat != "MARKETS" and by_cat[cat]:
            body.append(_cat_band(cat, _CATEGORY_NOTE[cat]))
            lines += ["", cat]
        for r in by_cat[cat]:
            body.append(_section(r.slug.replace("-", " ").upper(), r.headline,
                                 _card(r.visual_url, r.headline),
                                 source=(f"{escape(r.source)} · {escape(r.as_of)} · "
                                         f"<a href='{escape(r.url)}' style='color:#2e7d63;font-weight:700'>Full report →</a>")))
            lines.append(f"• {r.headline} ({r.source}, {r.as_of}) — {r.url}")
    if not releases:
        body.append(_section("NEW DATA TODAY", "No new releases today",
                             "<p style='font-size:14px;line-height:1.6;color:#3d4a40'>"
                             "Quiet day — bids and basis above are the latest captured.</p>"))
        lines += ["", "No new data releases today."]

    postal = settings.daily_email_postal_address or "{{postal_address}}"
    lines += ["", f"Full board: {public}", "",
              "Posted bids only, before freight. Company – Town on every price. Verify before selling.",
              f"GrainBids · {postal}"]
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(subject)}</title>
<style>body{{margin:0;background:#e8e4d8}}img{{border:0;height:auto}}
@media only screen and (max-width:660px){{.wrap{{width:100%!important}}.pad{{padding-left:20px!important;padding-right:20px!important}}.h1{{font-size:27px!important}}}}</style></head>
<body style="margin:0;background:#e8e4d8;font-family:Arial,Helvetica,sans-serif">
<div style="display:none;max-height:0;overflow:hidden">{escape(lede)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:24px 12px">
<table class="wrap" role="presentation" width="640" cellpadding="0" cellspacing="0" style="width:640px;max-width:640px;background:#fdfbf4;border-radius:16px;overflow:hidden">
<tr><td class="pad" style="background:#061a12;padding:26px 36px 22px">
<div style="font-size:21px;font-weight:800;color:#ffffff">grain<span style="color:#f5b301">bids</span><span style="float:right;font-size:10.5px;letter-spacing:2px;color:#c9d8cd;padding-top:7px">DAILY REPORT · {'CANADA' if is_ca else 'U.S.'}</span></div>
<div class="h1" style="font-family:Georgia,serif;font-size:31px;color:#ffffff;padding-top:16px">{day:%A}, {day:%B} {day.day}</div>
<div style="font-size:13.5px;line-height:1.55;color:#c9d8cd;padding-top:7px">{escape(scope)} 🚜🌽</div></td></tr>
<tr><td style="background:#f5b301;height:5px;font-size:0;line-height:0">&nbsp;</td></tr>
<tr><td class="pad" style="padding:24px 36px 0"><div style="font-size:15px;color:#14231a">{escape(greeting)}</div>
<p style="font-family:Georgia,serif;font-size:16.5px;line-height:1.55;color:#24352a;margin:8px 0 0">{escape(lede)}</p></td></tr>
{''.join(body)}
<tr><td style="padding-top:34px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
<td class="pad" style="background:#f5b301;padding:13px 36px"><div style="font-size:11.5px;font-weight:800;letter-spacing:1.5px;color:#061a12;line-height:1.4">BIDS CAPTURED · {day:%b} {day.day}, {day.year} · GRAINBIDS.COM</div></td></tr></table></td></tr>
<tr><td class="pad" style="padding:22px 36px 30px"><div style="font-size:12px;line-height:1.7;color:#8a948a">
Posted bids only, before freight. Company – Town on every price. Verify before selling.<br>
You're getting this because you signed up at grainbids.com. {{{{unsubscribe_link}}}} · {{{{preferences_link}}}}<br>
GrainBids · {escape(postal)}</div></td></tr>
</table></td></tr></table></body></html>"""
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
    if not settings.daily_email_visual_base_url:
        raise RuntimeError("Daily email send refused: DAILY_EMAIL_VISUAL_BASE_URL is not set (visuals not hosted).")
    if not settings.daily_email_postal_address:
        raise RuntimeError("Daily email send refused: DAILY_EMAIL_POSTAL_ADDRESS is not set (CASL footer).")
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
    html = html.replace("{{unsubscribe_link}}",
                        f"<a href='{escape(url)}' style='color:#2e7d63;font-weight:700'>Unsubscribe</a>")
    html = html.replace("{{preferences_link}}",
                        f"<a href='{escape(url)}' style='color:#2e7d63;font-weight:700'>Switch edition / location</a>")
    msg.add_alternative(html, subtype="html")
    return msg
