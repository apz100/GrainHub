"""Price history + seasonal averages (Cycle 2).

Read-only views over real ``NormalizedPrice`` rows already in the
database. Nothing here calls an external service, scrapes, or invents
a price:

- ``GET /api/prices/history`` returns the stored time series for one
  commodity (optionally one location), sorted by quote date.
- ``GET /api/prices/seasonal`` averages the stored cash prices by ISO
  week of year, per year, then across the years actually present
  (at most the 5 most recent). Years with no data are reported as
  missing, never invented or interpolated.

Currency note: each point carries its stored source currency
(migration 0022); points whose source records no currency return
``currency`` as ``null`` with ``currency_unknown: true`` and a note
explaining that no currency is assumed for them. Prices are never
converted here. ``unit`` is ``"bu"`` for ``cash_price_bu``
(``cash_price_mt`` is also returned, unit ``"mt"``).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import mean
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, defer

from app.api.routes.normalized_prices import (
    _canonical_month_label,
    _display_company_name_for_row,
    _load_company_name_map,
    _to_basis_float,
    _to_float,
)
from app.core.config import settings
from app.core.request_context import RequestContext, get_request_context
from app.db.session import get_db
from app.models.location import Location
from app.models.normalized_price import NormalizedPrice
from app.models.price_snapshot import PriceSnapshot
from app.services.entitlements import has_silo, require_silo
from app.services.market_canonicalization import canonical_commodity_name, normalize_text

router = APIRouter(prefix="/api/prices", tags=["prices"])

CURRENCY_NOTE = (
    "Each point carries its stored source currency; points whose "
    "source records no currency return currency null with "
    "currency_unknown true — no currency is assumed for those points, "
    "and no conversion is applied. "
    "Unit is \"bu\" for cash_price_bu (cash_price_mt is also shown, unit \"mt\")."
)
SEASONAL_YEARS = 5
_HISTORY_FETCH_LIMIT = 5000
# Daily-reduced history (one latest point per location/delivery/day)
# can legitimately hold far more points than the raw cap across a
# 365-day window; the bound stays defensive and truncation is
# reported, never silent.
_DAILY_HISTORY_FETCH_LIMIT = 20_000

# Cycle 17: the empty state (and every state) names its source and the
# date it was computed, so "no data" is honest and dated rather than
# a bare empty list.
HISTORY_SOURCE = (
    "Normalized prices already in the database (ingested elevator "
    "cash bids); no price is invented, backfilled or estimated."
)


def _quote_date(snapshot: PriceSnapshot) -> datetime | None:
    captured = snapshot.captured_at if snapshot is not None else None
    if captured is None:
        return None
    if captured.tzinfo is None:
        return captured.replace(tzinfo=timezone.utc)
    return captured


def _invalid_commodity_labels() -> tuple[str, ...]:
    return tuple(settings.invalid_commodity_labels_set) or ("__invalid_commodity__",)


def _load_price_rows(
    db: Session,
    *,
    commodity: str,
    location_id: uuid.UUID | None,
    currency: str | None = None,
    cutoff: datetime | None = None,
    daily: bool = False,
    row_limit: int | None = None,
    snapshot_ids: list[uuid.UUID] | None = None,
) -> tuple[list[tuple[NormalizedPrice, PriceSnapshot]], bool]:
    """Fetch (price, snapshot) pairs for a commodity, newest first.

    Returns (pairs, truncated). Filtering that depends on stored
    values (commodity match, location, date window, cash price
    present) is also done in Python so the endpoint behaves
    identically against the real database and against the fake
    sessions used in tests.

    With ``daily=True`` the load is reduced in SQL to the latest
    capture per (location, delivery, currency, day) via row_number()
    (same pattern as the basis loaders; runs on Postgres and SQLite).
    Without that reduction the raw newest-first cap silently ate the
    older end of long windows — a 90-day corn chart only ever saw the
    last few days of captures.
    """
    wanted_base = {
        "soybeans": "soybean",
        "soybean": "soybean",
        "oats": "oat",
    }.get((commodity or "").strip().casefold(), (commodity or "").strip().casefold())
    query = (
        select(NormalizedPrice, PriceSnapshot)
        .join(PriceSnapshot, PriceSnapshot.id == NormalizedPrice.snapshot_id)
        .where(NormalizedPrice.price_kind == "cash_bid")
        .order_by(desc(PriceSnapshot.captured_at))
        # Phase A audit (2026-11-20): only snapshot.captured_at is
        # read here; defer the unbounded raw_payload_json (whole day
        # file per snapshot) instead of transferring up to
        # _HISTORY_FETCH_LIMIT copies of it per request.
        .options(defer(PriceSnapshot.raw_payload_json))
    )
    if wanted_base:
        query = query.where(
            func.lower(NormalizedPrice.commodity_name).like(f"%{wanted_base}%")
        )
    if location_id is not None:
        query = query.where(NormalizedPrice.location_id == location_id)
    if currency:
        query = query.where(func.upper(NormalizedPrice.currency) == currency)
    if cutoff is not None:
        query = query.where(PriceSnapshot.captured_at >= cutoff)
    if snapshot_ids:
        query = query.where(NormalizedPrice.snapshot_id.in_(snapshot_ids))
    if daily:
        row_number = func.row_number().over(
            partition_by=(
                NormalizedPrice.location_id,
                NormalizedPrice.location,
                NormalizedPrice.commodity_name,
                NormalizedPrice.delivery_label,
                NormalizedPrice.delivery_end,
                NormalizedPrice.currency,
                func.date(PriceSnapshot.captured_at),
            ),
            order_by=(
                desc(PriceSnapshot.captured_at),
                desc(NormalizedPrice.created_at),
                desc(NormalizedPrice.id),
            ),
        )
        daily_stmt = (
            select(NormalizedPrice.id.label("price_id"), row_number.label("rn"))
            .join(PriceSnapshot, PriceSnapshot.id == NormalizedPrice.snapshot_id)
            .where(NormalizedPrice.price_kind == "cash_bid")
        )
        if wanted_base:
            daily_stmt = daily_stmt.where(
                func.lower(NormalizedPrice.commodity_name).like(f"%{wanted_base}%")
            )
        if location_id is not None:
            daily_stmt = daily_stmt.where(NormalizedPrice.location_id == location_id)
        if currency:
            daily_stmt = daily_stmt.where(
                func.upper(NormalizedPrice.currency) == currency
            )
        if cutoff is not None:
            daily_stmt = daily_stmt.where(PriceSnapshot.captured_at >= cutoff)
        daily_groups = daily_stmt.subquery()
        query = query.join(
            daily_groups, daily_groups.c.price_id == NormalizedPrice.id
        ).where(daily_groups.c.rn == 1)
    fetch_limit = row_limit or (_DAILY_HISTORY_FETCH_LIMIT if daily else _HISTORY_FETCH_LIMIT)
    rows = db.execute(query.limit(fetch_limit + 1)).all()
    truncated = len(rows) > fetch_limit
    rows = rows[:fetch_limit]
    wanted = (commodity or "").strip().casefold()
    invalid = {label.casefold() for label in _invalid_commodity_labels()}
    kept: list[tuple[NormalizedPrice, PriceSnapshot]] = []
    for price, snapshot in rows:
        if (getattr(price, "price_kind", None) or "cash_bid") != "cash_bid":
            continue
        name = (price.commodity_name or "").strip()
        if not name or name.casefold() in invalid:
            continue
        if wanted and wanted not in name.casefold():
            continue
        if location_id is not None and price.location_id != location_id:
            continue
        kept.append((price, snapshot))
    return kept, truncated


def _load_location_identity(
    db: Session, *, location_ids: set[uuid.UUID]
) -> tuple[dict[uuid.UUID, uuid.UUID], dict[uuid.UUID, dict[str, object]]]:
    """Company + resolved town identity for Company – Town display."""
    if not location_ids:
        return {}, {}
    rows = db.execute(
        select(
            Location.id,
            Location.company_id,
            Location.town,
            Location.state_province,
            Location.country,
            Location.city,
            Location.street_address,
            Location.coordinate_precision,
        ).where(Location.id.in_(location_ids))
    ).all()
    company_map: dict[uuid.UUID, uuid.UUID] = {}
    geo_map: dict[uuid.UUID, dict[str, object]] = {}
    for item in rows:
        try:
            values = list(item)
        except TypeError:
            continue
        if len(values) < 8 or not isinstance(values[0], uuid.UUID):
            continue
        location_id, company_id, town, province, country, city, street, precision = values[:8]
        if isinstance(company_id, uuid.UUID):
            company_map[location_id] = company_id
        geo_map[location_id] = {
            "town": town,
            "state_province": province,
            "country": country,
            "city": city,
            "street_address": street,
            "coordinate_precision": precision,
        }
    return company_map, geo_map


def _serialize_history_point(
    price: NormalizedPrice,
    snapshot: PriceSnapshot,
    company_name_map: dict[uuid.UUID, str],
    location_company_map: dict[uuid.UUID, uuid.UUID],
    location_geo_map: dict[uuid.UUID, dict[str, object]] | None = None,
) -> dict[str, object]:
    captured = _quote_date(snapshot)
    geo = (location_geo_map or {}).get(price.location_id, {}) if price.location_id else {}
    return {
        "date": captured.date().isoformat() if captured else None,
        "quote_date": captured.isoformat() if captured else None,
        "location": price.location,
        "location_id": str(price.location_id) if price.location_id else None,
        "company_name": _display_company_name_for_row(
            price,
            company_name_map=company_name_map,
            location_company_map=location_company_map,
        ),
        "commodity_name": canonical_commodity_name(price.commodity_name) or price.commodity_name,
        "source_name": price.source_name,
        "town": geo.get("town"),
        "state_province": geo.get("state_province"),
        "country": geo.get("country"),
        "city": geo.get("city"),
        "street_address": geo.get("street_address"),
        "coordinate_precision": geo.get("coordinate_precision"),
        "delivery_label": _canonical_month_label(normalize_text(price.delivery_label) or normalize_text(price.delivery_end)),
        "futures_month": _canonical_month_label(normalize_text(price.futures_month)),
        # CME-safe: futures month only, never a futures price.
        "price_kind": getattr(price, "price_kind", None) or "cash_bid",
        "basis": _to_basis_float(price.basis),
        "cash_price_bu": _to_float(price.cash_price_bu),
        "cash_price_mt": _to_float(price.cash_price_mt),
        "currency": (price.currency or "").strip().upper() or None,
        "currency_unknown": not (price.currency or "").strip(),
        "unit": "bu",
    }


def _currency_filter(currency: str | None) -> str | None:
    if not isinstance(currency, str) or not currency.strip():
        return None
    value = currency.strip().upper()
    if value not in {"CAD", "USD"}:
        raise HTTPException(status_code=400, detail="currency must be CAD or USD")
    return value


def _matches_currency(price: NormalizedPrice, currency: str | None) -> bool:
    return currency is None or (price.currency or "").strip().upper() == currency


@router.get("/history")
def price_history(
    commodity: str = Query(...),
    location_id: uuid.UUID | None = Query(None),
    days: int = Query(90, ge=1, le=1825),
    currency: str | None = Query(None),
    max_locations: int | None = Query(None, ge=1, le=100),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    """Daily cash + basis history: latest capture per location,
    delivery month and day. ``max_locations`` keeps the locations
    with the most captured days (chart pickers); locations_total /
    locations_shown / truncated say plainly when anything was cut.
    """
    if not (commodity or "").strip():
        raise HTTPException(status_code=400, detail="commodity is required")
    selected_currency = _currency_filter(currency)
    # Free preview: real captured bids, capped window/locations, so
    # BidTracker shows working data instead of a bare paywall.
    # BidsPro (pro silo) gets the full requested window.
    preview = not has_silo(db, context.org_id, "pro")
    effective_days = min(days, 30) if preview else days
    if preview:
        max_locations = min(max_locations or 6, 6)
    cutoff = datetime.now(timezone.utc) - timedelta(days=effective_days)
    if preview:
        # Fast preview: newest snapshots in window first (small table),
        # then a bounded raw load for just those snapshots; the route
        # dedupes to one point per location/delivery/day in Python.
        # Relevant snapshots only: newest captures that actually hold
        # this commodity/currency (80 newest overall can be <1 day of
        # per-source snapshots and miss the board entirely).
        snapshot_stmt = (
            select(PriceSnapshot.id, PriceSnapshot.captured_at)
            .join(NormalizedPrice, NormalizedPrice.snapshot_id == PriceSnapshot.id)
            .where(
                PriceSnapshot.captured_at >= cutoff,
                NormalizedPrice.price_kind == "cash_bid",
                func.lower(NormalizedPrice.commodity_name).like(
                    f"%{commodity.strip().casefold().rstrip('s')}%"
                ),
            )
            .distinct()
            .order_by(desc(PriceSnapshot.captured_at))
            .limit(120)
        )
        if selected_currency:
            snapshot_stmt = snapshot_stmt.where(
                func.upper(NormalizedPrice.currency) == selected_currency
            )
        snapshot_rows = db.execute(snapshot_stmt).all()
        snapshot_ids = [
            row[0] for row in snapshot_rows if row and isinstance(row[0], uuid.UUID)
        ]
        loaded, truncated = _load_price_rows(
            db,
            commodity=commodity,
            location_id=location_id,
            currency=selected_currency,
            cutoff=cutoff,
            daily=False,
            row_limit=3000,
            snapshot_ids=snapshot_ids or None,
        )
    else:
        loaded, truncated = _load_price_rows(
            db,
            commodity=commodity,
            location_id=location_id,
            currency=selected_currency,
            cutoff=cutoff,
            daily=True,
        )
    rows = [pair for pair in loaded if _matches_currency(pair[0], selected_currency)]

    location_ids = {price.location_id for price, _s in rows if price.location_id is not None}
    company_ids = {price.company_id for price, _s in rows if price.company_id is not None}
    location_company_map, location_geo_map = _load_location_identity(
        db, location_ids=location_ids
    )
    company_ids.update(location_company_map.values())
    company_name_map = _load_company_name_map(db, company_ids=company_ids)

    points: list[dict[str, object]] = []
    seen: set[tuple[object, ...]] = set()
    for price, snapshot in rows:
        captured = _quote_date(snapshot)
        if captured is None or captured < cutoff:
            continue
        if _to_float(price.cash_price_bu) is None and _to_float(price.cash_price_mt) is None:
            continue
        point = _serialize_history_point(
            price,
            snapshot,
            company_name_map,
            location_company_map,
            location_geo_map,
        )
        # One point per location + delivery + day: rows arrive
        # newest-first, so the first row seen for a key is that
        # day's latest capture (the SQL daily reduction already did
        # this against a real database; repeating it here keeps the
        # behaviour identical for any session).
        dedupe_key = (
            point["date"],
            point["location_id"] or point["location"],
            point["company_name"],
            point["delivery_label"],
            point["currency"],
        )
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        points.append(point)

    def location_key(point: dict[str, object]) -> tuple[object, ...]:
        return (point["location_id"] or point["location"], point["company_name"])

    locations_total = len({location_key(point) for point in points})
    locations_shown = locations_total
    if max_locations is not None and locations_total > max_locations:
        days_by_location: dict[tuple[object, ...], set[object]] = defaultdict(set)
        for point in points:
            days_by_location[location_key(point)].add(point["date"])
        ranked = sorted(
            days_by_location,
            key=lambda key: (-len(days_by_location[key]), str(key[1] or ""), str(key[0] or "")),
        )
        keep = set(ranked[:max_locations])
        points = [point for point in points if location_key(point) in keep]
        locations_shown = len(keep)
        truncated = True
    points.sort(key=lambda p: (str(p["date"] or ""), str(p["location"] or ""), str(p["company_name"] or "")))
    return {
        "commodity": commodity,
        "location_id": str(location_id) if location_id else None,
        "days": effective_days,
        "requested_days": days,
        "preview": preview,
        "currency": selected_currency,
        "point_count": len(points),
        "points": points,
        "currencies": sorted({str(p["currency"]) for p in points if p["currency"]}),
        "locations_total": locations_total,
        "locations_shown": locations_shown,
        "truncated": truncated,
        "source": HISTORY_SOURCE,
        "as_of": datetime.now(timezone.utc).date().isoformat(),
        "note": CURRENCY_NOTE,
    }


def _seasonal_points(
    rows: list[tuple[NormalizedPrice, PriceSnapshot]],
) -> tuple[list[dict[str, object]], list[int], dict[int, int]]:
    """Group stored cash prices by ISO week, per year, then average.

    Only years actually present in the rows are used, capped at the
    5 most recent. A week's seasonal value is the mean of that week's
    per-year means, so a year with many quotes does not outweigh a
    year with few. No missing year is invented or interpolated.
    """
    by_week_year: dict[int, dict[int, list[float]]] = defaultdict(lambda: defaultdict(list))
    observations_by_year: dict[int, int] = defaultdict(int)
    for price, snapshot in rows:
        captured = _quote_date(snapshot)
        cash = _to_float(price.cash_price_bu)
        if captured is None or cash is None:
            continue
        year = captured.year
        observations_by_year[year] += 1
        by_week_year[captured.isocalendar()[1]][year].append(cash)

    years_present = sorted(observations_by_year)
    years_used = years_present[-SEASONAL_YEARS:]
    years_set = set(years_used)
    points: list[dict[str, object]] = []
    for week in sorted(by_week_year):
        yearly_means: dict[int, float] = {}
        observations = 0
        for year in sorted(by_week_year[week]):
            if year not in years_set:
                continue
            values = by_week_year[week][year]
            yearly_means[year] = mean(values)
            observations += len(values)
        if not yearly_means:
            continue
        month = _month_for_iso_week(week, years_used[-1] if years_used else datetime.now(timezone.utc).year)
        points.append(
            {
                "week": week,
                "month": month,
                "average_cash_price_bu": mean(yearly_means.values()),
                "years": sorted(yearly_means),
                "yearly_averages": {str(year): value for year, value in sorted(yearly_means.items())},
                "observations": observations,
            }
        )
    return points, years_used, dict(observations_by_year)


def _month_for_iso_week(week: int, year: int) -> int | None:
    """Calendar month containing the Monday of an ISO week in a year."""
    try:
        monday = datetime.strptime(f"{year}-W{week:02d}-1", "%G-W%V-%u")
    except ValueError:
        return None
    return monday.month


@router.get("/seasonal")
def price_seasonal(
    commodity: str = Query(...),
    currency: str | None = Query(None),
    context: RequestContext = Depends(require_silo("pro")),
    db: Session = Depends(get_db),
):
    if not (commodity or "").strip():
        raise HTTPException(status_code=400, detail="commodity is required")
    selected_currency = _currency_filter(currency)
    loaded, _truncated = _load_price_rows(
        db, commodity=commodity, location_id=None, currency=selected_currency
    )
    rows = [pair for pair in loaded if _matches_currency(pair[0], selected_currency)]
    points, years_used, observations_by_year = _seasonal_points(rows)
    for point in points:
        point["currency"] = selected_currency
    years_covered = len(years_used)
    if years_covered >= SEASONAL_YEARS:
        note = (
            f"Seasonal average by ISO week from {SEASONAL_YEARS} years of real "
            "normalized prices already in the database. "
            "USDA research-report rows hold report metrics (ending stocks, "
            "crop progress), not cash prices, so no price is derived from them."
        )
    else:
        note = (
            f"Only {years_covered} year(s) of real normalized prices exist in "
            "the database for this commodity; the seasonal average uses only "
            "those years. Missing years are not invented or interpolated. "
            "USDA research-report rows hold report metrics (ending stocks, "
            "crop progress), not cash prices, so no price is derived from them."
        )
    return {
        "commodity": commodity,
        "currency": selected_currency,
        "granularity": "iso_week",
        "years_requested": SEASONAL_YEARS,
        "years_covered": years_covered,
        "years": years_used,
        "observations_by_year": {str(year): count for year, count in sorted(observations_by_year.items())},
        "point_count": len(points),
        "points": points,
        "currencies": sorted(
            {(price.currency or "").strip().upper() for price, _s in rows if (price.currency or "").strip()}
        ),
        "source": HISTORY_SOURCE,
        "as_of": datetime.now(timezone.utc).date().isoformat(),
        "note": f"{note} {CURRENCY_NOTE}",
    }
