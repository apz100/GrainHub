from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import copy
import math
import re
import threading
import time as _time
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import Select, String, and_, case, cast, desc, false, func, or_, select
from sqlalchemy.orm import Session, aliased, defer

from app.core.config import settings
from app.core.request_context import RequestContext, get_request_context
from app.db.session import get_db
from app.models.alert import Alert
from app.models.alert_rule import AlertRule
from app.models.company import Company
from app.models.ingestion_run import IngestionRun
from app.models.location import Location
from app.models.normalized_price import NormalizedPrice
from app.models.price_snapshot import PriceSnapshot
from app.models.source import Source
from app.services.company_display import (
    SEARCH_TOKEN_ALIASES,
    compact_company_name,
    full_company_name,
)
from app.services.currency_rules import resolve_currency
from app.services.static_snapshot import (
    homepage_pool_specs,
    latest_cache_control,
    seconds_until_next_price_refresh,
)
from app.services.market_canonicalization import (
    canonical_commodity_name,
    canonical_key,
    canonical_location_name,
    canonical_source_name,
    normalize_text,
    region_source_names,
    source_scope,
)


router = APIRouter(prefix="/api/normalized-prices", tags=["normalized-prices"])

class PreviewBatchRequest(BaseModel):
    """One named preview pool in an aggregated homepage fetch."""

    key: str = Field(min_length=1, max_length=120)
    commodity: str | None = Field(default=None, max_length=120)
    locations: list[str] | None = Field(default=None, max_length=80)
    source_name: str | None = Field(default=None, max_length=160)
    currency: str | None = Field(default=None, pattern="^(?i:CAD|USD)$")
    sort: str = Field(
        default="cash_bu_desc",
        pattern="^(captured_desc|basis_desc|basis_asc|cash_bu_desc|cash_bu_asc|basis_change_desc)$",
    )
    limit: int = Field(default=60, ge=1, le=250)


class PreviewBatchBody(BaseModel):
    requests: list[PreviewBatchRequest] = Field(min_length=1, max_length=32)

QUALITY_SCORE_FIELDS = 7.0
LOCATION_COMPANY_DISPLAY_OVERRIDES = {
    "prescott": "Wilson Farms Grain",  # FMN: Prescott bid is Wilson Farms Grain's (Adam Dec 29)
    # FMN "Port Colborne Transfer" rows were stored under Richardson
    # International, but FMN's page names no company and Richardson has
    # no Port Colborne facility. The bid is LAC's: LAC owns the Port
    # Colborne terminal (bought from Ceres, Feb 2023; CGC lists LAC –
    # Port Colborne, 62,500 t) and FMN's Dec 29, 2026 transfer basis
    # matches LAC's own Port Colborne board basis-for-basis (corn
    # +2.00/+1.70, soy +4.72/+4.49). See docs/port-colborne-transfer-owner.md
    "port colborne transfer": "London Agricultural Commodities",
    "cardinal": "Ingredion",
    "johnstown": "Greenfield Global",
    "embrun": "Embrun Co-op (GLG)",
    "embrun co-op": "Embrun Co-op (GLG)",
}


def _to_float(value: Decimal | float | int | None) -> float | None:
    if value is None:
        return None
    if isinstance(value, Decimal) and not value.is_finite():
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    return number

def _to_basis_float(value: Decimal | float | int | None) -> float | None:
    number = _to_float(value)
    if number is None:
        return None
    # Some legacy rows were loaded as cents-per-bu (140) instead of dollars (1.40).
    if abs(number) >= 10:
        return number / 100.0
    return number


def _coalesce_zero(value: float | None) -> float:
    return 0.0 if value is None else value


def _quality_score_expr():
    delivery_present = func.coalesce(NormalizedPrice.delivery_end, NormalizedPrice.delivery_label, NormalizedPrice.delivery_start).is_not(None)
    invalid_labels = tuple(settings.invalid_commodity_labels_set) or ("__invalid_commodity__",)
    commodity_valid = func.lower(func.trim(NormalizedPrice.commodity_name)).not_in(invalid_labels)
    return (
        case((commodity_valid, 1), else_=0)
        + case((NormalizedPrice.futures_month.is_not(None), 1), else_=0)
        + case((NormalizedPrice.futures_price.is_not(None), 1), else_=0)
        + case((NormalizedPrice.basis.is_not(None), 1), else_=0)
        + case((NormalizedPrice.cash_price_bu.is_not(None), 1), else_=0)
        + case((NormalizedPrice.cash_price_mt.is_not(None), 1), else_=0)
        + case((delivery_present, 1), else_=0)
    ) / QUALITY_SCORE_FIELDS


def _canonical_and_quality_filters(include_non_canonical: bool):
    invalid_labels = tuple(settings.invalid_commodity_labels_set) or ("__invalid_commodity__",)
    filters = [func.lower(func.trim(NormalizedPrice.commodity_name)).not_in(invalid_labels)]
    if not include_non_canonical:
        filters.append(NormalizedPrice.is_canonical.is_(True))
    filters.append(_quality_score_expr() >= settings.canonical_min_quality_score)
    return filters


def _user_visible_market_filters(include_non_canonical: bool):
    return [
        *_canonical_and_quality_filters(include_non_canonical),
        *_build_quality_filters(),
        *_build_market_period_recency_filters(),
    ]


def _staleness_month_key(value: str | None) -> int | None:
    normalized = normalize_text(value)
    if normalized is None:
        return None
    lowered = normalized.casefold()
    if "crop" in lowered or "harvest" in lowered:
        return None
    key = _month_sort_key_value(normalized)
    if key is None:
        return None
    # Month-only labels without year (for example "May") are intentionally
    # treated as unspecified and should not be filtered as stale.
    if key >= 9999 * 12:
        return None
    return key


def _is_expired_market_period(price: NormalizedPrice) -> bool:
    current_key = (date.today().year * 12) + date.today().month
    delivery_value = normalize_text(price.delivery_label) or normalize_text(price.delivery_end) or normalize_text(price.delivery_start)
    delivery_key = _staleness_month_key(delivery_value)
    if delivery_key is not None and delivery_key < current_key:
        return True
    futures_key = _staleness_month_key(normalize_text(price.futures_month))
    if futures_key is not None and futures_key < current_key:
        return True
    return False


def _build_market_period_recency_filters() -> list:
    # Prevent stale month/year market periods (for example, April delivery / May futures)
    # from surfacing in user-facing tables after contracts roll forward.
    period_pattern = (
        r"(?i)^(january|february|march|april|may|june|july|august|"
        r"september|october|november|december)\s+\d{4}$"
    )
    delivery_value = func.trim(
        func.coalesce(
            NormalizedPrice.delivery_label,
            NormalizedPrice.delivery_end,
            NormalizedPrice.delivery_start,
            "",
        )
    )
    futures_value = func.trim(func.coalesce(NormalizedPrice.futures_month, ""))
    delivery_month = case(
        (delivery_value.op("~")(period_pattern), func.to_date(func.initcap(delivery_value), "Month YYYY")),
        else_=None,
    )
    futures_month = case(
        (futures_value.op("~")(period_pattern), func.to_date(func.initcap(futures_value), "Month YYYY")),
        else_=None,
    )
    current_month_start = date.today().replace(day=1)
    return [
        or_(delivery_month.is_(None), delivery_month >= current_month_start),
        or_(futures_month.is_(None), futures_month >= current_month_start),
    ]


def _parse_locations(locations: str | None) -> list[str] | None:
    # Direct handler calls in tests may leave the Query default in place.
    if not isinstance(locations, str) or not locations:
        return None
    terms = [term.strip() for term in locations.split(",") if term.strip()]
    return terms or None


def _build_filters(
    commodity: str | None,
    location: str | None,
    source_name: str | None,
    region: str | None,
    captured_date: date | None,
    company_id: uuid.UUID | None = None,
    location_id: uuid.UUID | None = None,
    locations: list[str] | None = None,
    currency: str | None = None,
):
    filters = []

    if commodity:
        # Marathon Phase B: a query that names a canonical commodity
        # ("HRW Wheat", "Hard Red Winter Wheat") expands to the raw
        # labels sources actually stored ("HRW New Crop Wheat",
        # "HARD RED WINTER", ...) — a plain substring search for the
        # canonical name matches none of them. Unresolvable free-text
        # queries keep the original substring behaviour.
        from app.services.commodity_normalization import search_patterns_for_query

        patterns = search_patterns_for_query(commodity)
        if patterns:
            filters.append(
                or_(
                    *(
                        NormalizedPrice.commodity_name.ilike(f"%{pattern}%")
                        for pattern in patterns
                    )
                )
            )
        else:
            filters.append(NormalizedPrice.commodity_name.ilike(f"%{commodity.strip()}%"))
    if location:
        filters.append(NormalizedPrice.location.ilike(f"%{location.strip()}%"))
    if locations:
        # Multi-location OR filter: the homepage default view used to
        # fire one preview request per Eastern Ontario town (12 parallel
        # heavy queries); one request with locations= replaces the fan-out.
        terms = [term.strip() for term in locations if term and term.strip()]
        if terms:
            filters.append(
                or_(*(NormalizedPrice.location.ilike(f"%{term}%") for term in terms))
            )
    if source_name:
        source_filter_values = _canonical_source_filter_values(source_name)
        if source_filter_values:
            filters.append(func.lower(func.trim(func.coalesce(NormalizedPrice.source_name, ""))).in_(source_filter_values))
    if region:
        region_filter_values = [value.casefold() for value in region_source_names(region)]
        if region_filter_values:
            filters.append(func.lower(func.trim(func.coalesce(NormalizedPrice.source_name, ""))).in_(region_filter_values))
        else:
            filters.append(false())
    if isinstance(currency, str) and currency.strip():
        # Homepage regional best bids (2026-12-12): CAD cash/bu is
        # numerically higher than USD, so an unfiltered top-250 is all
        # Canadian rows and US regions never surface. Filtering by the
        # stored currency lets callers rank within one currency only;
        # rows with unknown currency are excluded, never assumed.
        filters.append(
            func.upper(func.trim(func.coalesce(NormalizedPrice.currency, "")))
            == currency.strip().upper()
        )
    if company_id:
        filters.append(NormalizedPrice.company_id == company_id)
    if location_id:
        filters.append(NormalizedPrice.location_id == location_id)
    if captured_date:
        start_dt = datetime.combine(captured_date, time.min, tzinfo=timezone.utc)
        end_dt = datetime.combine(captured_date, time.max, tzinfo=timezone.utc)
        filters.append(and_(PriceSnapshot.captured_at >= start_dt, PriceSnapshot.captured_at <= end_dt))

    return filters


def _canonical_source_filter_values(source_name: str | None) -> list[str]:
    normalized = normalize_text(source_name)
    if normalized is None:
        return []
    values: list[str] = []
    for candidate in (normalized, canonical_source_name(normalized)):
        key = canonical_key(candidate)
        if key and key not in values:
            values.append(key)
    return values


def _source_key(source_name: str | None) -> str | None:
    return canonical_key(canonical_source_name(source_name))


_AGGREGATOR_SOURCE_KEYS = {"agricharts", "fmn", "farm market news"}


def _is_aggregator_source(source_name: str | None) -> bool:
    key = canonical_key(canonical_source_name(source_name))
    return key is not None and (
        key in settings.canonical_aggregator_sources_set
        or key in _AGGREGATOR_SOURCE_KEYS
    )


def _prettify_source_key_name(name: str) -> str:
    """'mercer_landmark' -> 'Mercer Landmark' (adapter keys stored as
    source_name on AgriCharts-family rows must never display raw)."""
    if "_" not in name:
        return name
    words = [w for w in name.replace("_", " ").split() if w]
    return " ".join(w if w.isupper() else w.capitalize() for w in words)


def _display_company_name(source_name: str | None) -> str | None:
    display_name = canonical_source_name(source_name)
    if display_name is None:
        return None
    scope, _label = source_scope(display_name)
    if scope == "region":
        return None
    if _is_aggregator_source(source_name):
        return None
    return _prettify_source_key_name(display_name)


def _source_attribution_name(source_name: str | None) -> str | None:
    display_name = canonical_source_name(source_name)
    if display_name is None:
        return None
    scope, _label = source_scope(display_name)
    if scope == "region":
        return display_name
    if _is_aggregator_source(source_name):
        return display_name
    return None


def _trusted_company_name(company_name: str | None) -> str | None:
    normalized = canonical_source_name(company_name)
    if normalized is None:
        return None
    scope, _label = source_scope(normalized)
    if scope == "region":
        return None
    if _is_aggregator_source(company_name):
        return None
    return _prettify_source_key_name(normalized)


def _display_company_name_for_row(
    price: NormalizedPrice,
    *,
    company_name_map: dict[uuid.UUID, str],
    location_company_map: dict[uuid.UUID, uuid.UUID] | None = None,
) -> str | None:
    location_key = canonical_key(canonical_location_name(price.location))
    if location_key is not None:
        override = LOCATION_COMPANY_DISPLAY_OVERRIDES.get(location_key)
        if override:
            return override
    if price.company_id is not None:
        trusted = _trusted_company_name(company_name_map.get(price.company_id))
        if trusted is not None:
            return trusted
    if location_company_map and price.location_id is not None:
        location_company_id = location_company_map.get(price.location_id)
        if location_company_id is not None:
            trusted = _trusted_company_name(company_name_map.get(location_company_id))
            if trusted is not None:
                return trusted
    source_display = _display_company_name(price.source_name)
    if source_display is not None:
        return source_display
    return None


def _load_company_name_map(
    db: Session,
    *,
    company_ids: set[uuid.UUID],
) -> dict[uuid.UUID, str]:
    if not company_ids:
        return {}
    rows = db.execute(select(Company.id, Company.name).where(Company.id.in_(company_ids))).all()
    return {company_id: name for company_id, name in rows if company_id is not None and name}


def _load_company_display_identity_map(
    db: Session,
    *,
    org_id: uuid.UUID,
) -> dict[str, tuple[str, str]]:
    rows = db.execute(select(Company.id, Company.name).where(Company.org_id == org_id)).all()
    identities: dict[str, tuple[str, str]] = {}
    for company_id, raw_name in rows:
        display_name = canonical_source_name(raw_name) or normalize_text(raw_name)
        display_key = canonical_key(display_name)
        if not display_key or not display_name:
            continue
        if display_key not in identities:
            identities[display_key] = (str(company_id), display_name)
    return identities


def _load_location_company_map(
    db: Session,
    *,
    location_ids: set[uuid.UUID],
) -> dict[uuid.UUID, uuid.UUID]:
    if not location_ids:
        return {}
    rows = db.execute(select(Location.id, Location.company_id).where(Location.id.in_(location_ids))).all()
    return {
        location_id: company_id
        for location_id, company_id in rows
        if location_id is not None and company_id is not None
    }


def _load_location_geo_map(db: Session, *, location_ids: set[uuid.UUID]) -> dict[uuid.UUID, dict[str, object]]:
    """Resolved town/coords per location for radius search."""
    if not location_ids:
        return {}
    rows = db.execute(
        select(Location.id, Location.town, Location.state_province, Location.country,
               Location.latitude, Location.longitude, Location.coordinate_precision,
               Location.street_address, Location.city)
        .where(Location.id.in_(location_ids))
    ).all()
    return {
        loc_id: {
            "town": town, "state_province": prov, "country": country,
            "latitude": float(lat) if lat is not None else None,
            "longitude": float(lng) if lng is not None else None,
            "coordinate_precision": precision or "pending",
            "street_address": street,
            "city": city,
        }
        for loc_id, town, prov, country, lat, lng, precision, street, city in rows
    }


def _market_period_dedupe_key(value: str | None) -> str:
    month_key = _month_sort_key_value(value)
    if month_key is not None:
        return f"month:{month_key}"
    return canonical_key(value) or "-"


def _preview_row_dedupe_key(
    price: NormalizedPrice,
    *,
    company_name_map: dict[uuid.UUID, str],
    location_company_map: dict[uuid.UUID, uuid.UUID],
) -> str:
    location_key = canonical_key(canonical_location_name(price.location)) or canonical_key(price.location) or "-"
    display_company_name = _display_company_name_for_row(
        price,
        company_name_map=company_name_map,
        location_company_map=location_company_map,
    )
    company_key = canonical_key(display_company_name) or "-"
    commodity_key = canonical_key(price.commodity_name) or "-"
    delivery_key = _market_period_dedupe_key(
        normalize_text(price.delivery_label)
        or normalize_text(price.delivery_end)
        or normalize_text(price.delivery_start)
        or normalize_text(price.futures_month)
    )
    futures_key = _market_period_dedupe_key(normalize_text(price.futures_month))
    return "|".join([location_key, company_key, commodity_key, delivery_key, futures_key])


def _serialize_preview_row(
    price: NormalizedPrice,
    snapshot: PriceSnapshot,
    candidate_counts: dict[str, int],
    company_name_map: dict[uuid.UUID, str],
    location_company_map: dict[uuid.UUID, uuid.UUID],
    location_geo_map: dict[uuid.UUID, dict[str, object]] | None = None,
) -> dict[str, object]:
    geo = (location_geo_map or {}).get(price.location_id) or {}
    company_name = _display_company_name_for_row(
        price,
        company_name_map=company_name_map,
        location_company_map=location_company_map,
    )
    basis_change = _to_basis_float(price.basis_change)
    futures_change = _to_float(getattr(price, "futures_change", None))
    cash_price_bu_change = _to_float(price.cash_price_bu_change)
    cash_price_mt_change = _to_float(price.cash_price_mt_change)
    source_attribution = _source_attribution_name(price.source_name)
    # Country rule for rows stored before/without a stated currency:
    # a CA delivery point is CAD, US is USD (Adam, 2026-11-20).
    # Without this, null-currency Ontario rows form their own pool
    # and Eastern Canada top-3 collapses to the few CAD-labelled rows.
    currency = resolve_currency(
        getattr(price, "currency", None),
        country=geo.get("country") if isinstance(geo.get("country"), str) else None,
        source_name=price.source_name,
    )
    # Honest display identity (AgriCharts search fix, 2026-12-28):
    # company rows read "Company – Town"; rows with no proven company
    # (Farm Market News board) read "Town · Farm Market News" — never
    # an invented company. Basis-only rows (no cash) are flagged so
    # the UI labels the missing cash instead of hiding the row.
    source_key = _source_key(price.source_name)
    if source_key in {"agricharts", "fmn", "farm market news"}:
        source_label: str | None = "Farm Market News"
    else:
        source_label = source_attribution
    town_label = geo.get("town") if isinstance(geo.get("town"), str) and geo.get("town") else None
    place_label = town_label or canonical_location_name(price.location) or "-"
    # Tight-row label uses the compact name (LAC, Adam 2026-12-28);
    # company_name/company_name_full keep the full name for spacious
    # headings. Identity/dedupe above stays on the full name.
    compact_name = compact_company_name(company_name)
    if company_name:
        display_label = (
            place_label
            if canonical_key(company_name) and canonical_key(company_name) in (canonical_key(place_label) or "")
            else f"{compact_name} – {place_label}"
        )
    elif source_label:
        display_label = f"{place_label} · {source_label}"
    else:
        display_label = place_label
    return {
        "display_label": display_label,
        "source_label": source_label,
        "basis_only": price.cash_price_bu is None and price.basis is not None,
        "id": str(price.id),
        "company_id": str(price.company_id) if price.company_id else None,
        "location_id": str(price.location_id) if price.location_id else None,
        "captured_at": snapshot.captured_at.isoformat() if snapshot.captured_at else None,
        "location": canonical_location_name(price.location) or "-",
        "town": geo.get("town"),
        "state_province": geo.get("state_province"),
        "country": geo.get("country"),
        "latitude": geo.get("latitude"),
        "longitude": geo.get("longitude"),
        "coordinate_precision": geo.get("coordinate_precision") or "pending",
        "street_address": geo.get("street_address"),
        "city": geo.get("city"),
        "company_name": company_name,
        "company_name_compact": compact_name,
        "company_name_full": full_company_name(company_name),
        "source_name": canonical_source_name(price.source_name),
        "source_attribution": source_attribution,
        "commodity_name": canonical_commodity_name(price.commodity_name) or "-",
        "delivery_label": _canonical_month_label(normalize_text(price.delivery_label) or normalize_text(price.delivery_end)),
        "futures_month": _canonical_month_label(normalize_text(price.futures_month)),
        "futures_price": _to_float(price.futures_price),
        "futures_change": futures_change if futures_change is not None else 0.0,
        "basis": _to_basis_float(price.basis),
        "basis_change": basis_change if basis_change is not None else 0.0,
        "basis_last_changed_at": price.basis_last_changed_at.isoformat() if price.basis_last_changed_at else None,
        "cash_price_bu": _to_float(price.cash_price_bu),
        "cash_price_bu_change": cash_price_bu_change if cash_price_bu_change is not None else 0.0,
        "cash_price_mt": _to_float(price.cash_price_mt),
        "cash_price_mt_change": cash_price_mt_change if cash_price_mt_change is not None else 0.0,
        "currency": currency,
        "currency_unknown": currency is None,
        "composite_key": price.composite_key,
        "candidate_count": candidate_counts.get(str(price.composite_key), 1),
        "selected_source_key": canonical_key(canonical_source_name(price.source_name)),
        "canonical_reason": price.canonical_reason,
        "is_canonical": price.is_canonical,
        "canonical_rank": price.canonical_rank,
    }


def _canonical_month_label(value: str | None) -> str | None:
    normalized = normalize_text(value)
    if normalized is None:
        return None
    month_key = _month_sort_key_value(normalized)
    if month_key is None:
        return normalized
    year = (month_key - 1) // 12
    month = month_key - (year * 12)
    month_names = {
        1: "January",
        2: "February",
        3: "March",
        4: "April",
        5: "May",
        6: "June",
        7: "July",
        8: "August",
        9: "September",
        10: "October",
        11: "November",
        12: "December",
    }
    month_name = month_names.get(month)
    if month_name is None:
        return normalized
    if year >= 9999:
        return month_name
    return f"{month_name} {year}"


def _month_sort_key_value(value: str | None) -> int | None:
    normalized = normalize_text(value)
    if normalized is None:
        return None
    label = normalized.casefold()
    month_map = {
        "jan": 1,
        "january": 1,
        "feb": 2,
        "february": 2,
        "mar": 3,
        "march": 3,
        "apr": 4,
        "april": 4,
        "may": 5,
        "jun": 6,
        "june": 6,
        "jul": 7,
        "july": 7,
        "aug": 8,
        "august": 8,
        "sep": 9,
        "sept": 9,
        "september": 9,
        "oct": 10,
        "october": 10,
        "nov": 11,
        "november": 11,
        "dec": 12,
        "december": 12,
    }
    month_tokens = "jan|january|feb|february|mar|march|apr|april|may|jun|june|jul|july|aug|august|sep|sept|september|oct|october|nov|november|dec|december"
    # Month-day-year labels (e.g. "May 31, 2026") should sort as month/year.
    month_day_year_match = re.search(
        rf"\b({month_tokens})\b\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:\s*,\s*|\s+)(\d{{4}})\b",
        label,
    )
    if month_day_year_match:
        month = month_map.get(month_day_year_match.group(1))
        year = _parse_year_token(month_day_year_match.group(3))
        if month is not None and year is not None:
            return year * 12 + month

    # Month-year shorthand (e.g. May-26, Jul 2026). Exclude month-day-year where the
    # first number is day-of-month followed by comma and a full year.
    month_year_match = re.search(
        rf"\b({month_tokens})\b\s*([\-\/\s])\s*(\d{{2,4}})(?!\s*,\s*\d{{4}})\b",
        label,
    )
    if month_year_match:
        month = month_map.get(month_year_match.group(1))
        sep = month_year_match.group(2)
        year_token = month_year_match.group(3)
        year = _parse_year_token(year_token)
        try:
            raw_year = int(year_token)
        except (TypeError, ValueError):
            raw_year = None
        if month is not None and year is not None:
            # "May 31" is usually day-of-month (not year); keep it month-only.
            if not (sep.isspace() and raw_year is not None and len(str(year_token)) <= 2 and raw_year <= 31):
                return year * 12 + month

    harvest_match = re.search(r"\bharvest\b[^0-9]*(\d{2,4})?", label)
    if harvest_match:
        year = _parse_year_token(harvest_match.group(1))
        if year is not None:
            return year * 12 + 10

    futures_code_match = re.search(r"\b([fghjkmnquvxz])(?:c|s|w)?(\d{1,2})\b", label)
    if futures_code_match:
        code_to_month = {
            "f": 1,
            "g": 2,
            "h": 3,
            "j": 4,
            "k": 5,
            "m": 6,
            "n": 7,
            "q": 8,
            "u": 9,
            "v": 10,
            "x": 11,
            "z": 12,
        }
        month = code_to_month.get(futures_code_match.group(1))
        year = _parse_year_token(futures_code_match.group(2))
        if month is not None and year is not None:
            return year * 12 + month

    named_month_match = re.search(rf"\b({month_tokens})\b[^0-9]*(\d{{2,4}})?", label)
    if named_month_match:
        month = month_map.get(named_month_match.group(1))
        year_token = named_month_match.group(2)
        year = _parse_year_token(year_token)
        if month is not None and year is not None:
            # Avoid misreading month-day labels like "Nov 30" as year 2030.
            try:
                raw_year = int(year_token) if year_token is not None else None
            except (TypeError, ValueError):
                raw_year = None
            if raw_year is None or len(str(year_token)) == 4 or raw_year > 31:
                return year * 12 + month
        if month is not None:
            return 9999 * 12 + month
    return None


def _parse_year_token(token: str | None) -> int | None:
    if token is None:
        return None
    try:
        raw_year = int(token)
    except (TypeError, ValueError):
        return None
    return 2000 + raw_year if raw_year < 100 else raw_year


def _preview_group_sort_key(row: dict[str, object]) -> tuple[float, float, str]:
    cash_price_bu = row.get("cash_price_bu")
    basis = row.get("basis")
    location_name = str(row.get("location") or "")
    cash_value = float(cash_price_bu) if isinstance(cash_price_bu, (int, float)) else float("-inf")
    basis_value = float(basis) if isinstance(basis, (int, float)) else float("-inf")
    return (-cash_value, -basis_value, location_name.casefold())


def _group_preview_rows_by_delivery(
    rows: list[dict[str, object]],
    *,
    rows_per_group: int = 8,
) -> list[dict[str, object]]:
    groups: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        label = str(row.get("delivery_label") or row.get("futures_month") or "Unspecified")
        groups[label].append(row)

    output: list[dict[str, object]] = []
    sorted_labels = sorted(
        groups.keys(),
        key=lambda label: (
            _month_sort_key_value(label) is None,
            _month_sort_key_value(label) if _month_sort_key_value(label) is not None else 0,
        ),
    )
    for label in sorted_labels:
        grouped_rows = sorted(groups[label], key=_preview_group_sort_key)[:rows_per_group]
        top_cash_price_bu = None
        if grouped_rows:
            top_value = grouped_rows[0].get("cash_price_bu")
            if isinstance(top_value, (int, float)):
                top_cash_price_bu = float(top_value)
        output.append(
            {
                "label": label,
                "row_count": len(groups[label]),
                "top_cash_price_bu": top_cash_price_bu,
                "rows": grouped_rows,
            }
        )
    return output


def _prune_facet_rows(
    rows: list[dict[str, object]],
    *,
    minimum_market_count: int,
) -> list[dict[str, object]]:
    if minimum_market_count <= 1:
        return rows
    return [row for row in rows if int(row.get("market_count") or 0) >= minimum_market_count]


def _append_forced_company_rows(
    rows: list[dict[str, object]],
    *,
    all_company_rows_by_key: dict[str, dict[str, object]],
    forced_company_names: set[str],
) -> list[dict[str, object]]:
    merged = list(rows)
    present_keys = {
        key
        for key in (
            canonical_key(str(row.get("name") or ""))
            for row in rows
        )
        if key
    }
    for company_name in forced_company_names:
        key = canonical_key(company_name)
        if not key or key in present_keys:
            continue
        forced_row = all_company_rows_by_key.get(key)
        if forced_row is None:
            continue
        if int(forced_row.get("market_count") or 0) <= 0:
            continue
        merged.append(forced_row)
        present_keys.add(key)
    return merged


def _build_quality_filters() -> list:
    has_futures_month = func.length(func.trim(func.coalesce(NormalizedPrice.futures_month, ""))) > 0
    has_delivery_window = or_(
        func.length(func.trim(func.coalesce(NormalizedPrice.delivery_end, ""))) > 0,
        func.length(func.trim(func.coalesce(NormalizedPrice.delivery_label, ""))) > 0,
    )
    return [
        has_delivery_window,
        has_futures_month,
        NormalizedPrice.futures_price.is_not(None),
        NormalizedPrice.basis.is_not(None),
        NormalizedPrice.cash_price_bu.is_not(None),
        NormalizedPrice.cash_price_mt.is_not(None),
    ]


# --- Fresh-snapshot set (homepage load fix, 2026-12-12) -------------------
# The freshness rule below used to be expressed as per-row correlated
# subqueries plus a JSONB extraction (raw_payload_json->>'ingestion_run_id')
# evaluated for every joined history row. Measured live 2026-12-12: one
# warm preview query took ~29s, facets 502'd after ~69s, and the homepage
# fired 12 preview variants in parallel, so every request timed out and
# the table rendered 0 rows. The eligible snapshot set only changes when
# ingestion runs (twice daily), so compute it once per org, cache it
# in-process for a few minutes with single-flight locking, and let every
# price query restrict to `snapshot_id IN (<eligible>)` — an indexed
# lookup on the (snapshot_id, composite_key) unique constraint instead of
# a history scan. Semantics are identical to the correlated form, which
# remains as the fallback when no session/org is available.
# Single implementation in app.services.static_snapshot (shared with
# the snapshot publisher's CDN headers); alias keeps existing callers.
# Payloads keep captured_at, so a delayed ingestion serves last-good
# bids labelled by capture date, never blank.
_seconds_until_next_price_refresh = seconds_until_next_price_refresh


def _set_public_cache_headers(response: Response) -> None:
    """Let CDNs/edge caches hold public price GETs to the next
    post-ingestion boundary instead of re-asking the API (and, on a
    cold API process, Supabase). Same cadence as the snapshot."""
    response.headers["Cache-Control"] = latest_cache_control()
_fresh_snapshot_cache: dict[uuid.UUID, tuple[float, tuple[uuid.UUID, ...], datetime]] = {}
_fresh_snapshot_locks: dict[uuid.UUID, threading.Lock] = {}
_fresh_snapshot_guard = threading.Lock()



def _run_id_text_expr(db: Session):
    """raw_payload_json ingestion_run_id as text, per dialect.

    Postgres JSONB needs ->> (.astext); generic JSON (SQLite tests)
    extracts text directly and has no .astext comparator.
    """
    dialect = db.bind.dialect.name if db.bind is not None else "postgresql"
    if dialect == "postgresql":
        return PriceSnapshot.raw_payload_json["ingestion_run_id"].astext
    return cast(PriceSnapshot.raw_payload_json["ingestion_run_id"], String)


def _normalize_run_id(value: object) -> str | None:
    """Generic-JSON extraction yields '"<uuid>"' / 'null' on SQLite."""
    if value is None:
        return None
    text = str(value).strip().strip('"')
    return text if text and text != "null" else None

def _compute_fresh_snapshot_ids(db: Session, org_id: uuid.UUID) -> tuple[uuid.UUID, ...]:
    sources = db.execute(
        select(Source.id, Source.name).where(Source.org_id == org_id)
    ).all()
    if not sources:
        return ()
    source_name_by_id = {source_id: name for source_id, name in sources}
    source_ids = list(source_name_by_id)

    # Latest snapshot per source (window function: Postgres + SQLite).
    latest_ranked = (
        select(
            PriceSnapshot.id.label("snapshot_id"),
            PriceSnapshot.source_id.label("source_id"),
            _run_id_text_expr(db).label("run_id"),
            func.row_number()
            .over(
                partition_by=PriceSnapshot.source_id,
                order_by=(desc(PriceSnapshot.captured_at), desc(PriceSnapshot.id)),
            )
            .label("rn"),
        )
        .where(PriceSnapshot.source_id.in_(source_ids))
        .subquery()
    )
    latest_snapshots = db.execute(
        select(
            latest_ranked.c.snapshot_id,
            latest_ranked.c.source_id,
            latest_ranked.c.run_id,
        ).where(latest_ranked.c.rn == 1)
    ).all()

    # Latest completed ingestion run per source name.
    source_names = sorted(set(source_name_by_id.values()))
    run_ranked = (
        select(
            IngestionRun.id.label("run_id"),
            IngestionRun.source_name.label("source_name"),
            func.row_number()
            .over(
                partition_by=IngestionRun.source_name,
                order_by=(
                    desc(func.coalesce(IngestionRun.completed_at, IngestionRun.started_at)),
                    desc(IngestionRun.started_at),
                    desc(IngestionRun.id),
                ),
            )
            .label("rn"),
        )
        .where(
            IngestionRun.source_name.in_(source_names),
            IngestionRun.status == "completed",
        )
        .subquery()
    )
    latest_run_by_source_name = {
        source_name: str(run_id)
        for run_id, source_name in db.execute(
            select(run_ranked.c.run_id, run_ranked.c.source_name).where(run_ranked.c.rn == 1)
        ).all()
    }

    eligible: set[uuid.UUID] = set()
    # Snapshots with no run id are eligible only when they are the
    # source's latest snapshot.
    for snapshot_id, _source_id, run_id in latest_snapshots:
        if _normalize_run_id(run_id) is None:
            eligible.add(snapshot_id)
    # Snapshots stamped with their source's latest completed run are
    # eligible (file ingestion emits many snapshots per run).
    if latest_run_by_source_name:
        run_id_text = _run_id_text_expr(db)
        run_query = select(PriceSnapshot.id, PriceSnapshot.source_id, run_id_text).where(
            PriceSnapshot.source_id.in_(source_ids)
        )
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            run_query = run_query.where(
                run_id_text.in_(sorted(set(latest_run_by_source_name.values())))
            )
        for snapshot_id, source_id, run_id in db.execute(run_query).all():
            expected_run = latest_run_by_source_name.get(
                source_name_by_id.get(source_id, "")
            )
            if expected_run is not None and expected_run == _normalize_run_id(run_id):
                eligible.add(snapshot_id)
    return tuple(sorted(eligible, key=str))



def _ingestion_finished_since(db: Session, built_at: datetime) -> bool:
    """True only if new bids were captured after the cache was built.

    One indexed max(captured_at) -- bytes of egress, vs re-reading
    every row. Cache refresh happens only after an ingestion run
    has actually landed new captures; until then the saved copy
    keeps serving (checked again in 15 min), never blank.
    """
    latest = db.execute(select(func.max(PriceSnapshot.captured_at))).scalar()
    if latest is None:
        return False
    if latest.tzinfo is None:
        latest = latest.replace(tzinfo=timezone.utc)
    return latest > built_at

def _fresh_snapshot_ids(db: Session, org_id: uuid.UUID) -> tuple[uuid.UUID, ...]:
    now = _time.monotonic()
    cached = _fresh_snapshot_cache.get(org_id)
    if cached is not None and cached[0] > now:
        return cached[1]
    with _fresh_snapshot_guard:
        lock = _fresh_snapshot_locks.setdefault(org_id, threading.Lock())
    # Single-flight: parallel homepage requests wait for one computation
    # instead of stampeding the database with identical scans.
    with lock:
        now = _time.monotonic()
        cached = _fresh_snapshot_cache.get(org_id)
        if cached is not None and cached[0] > now:
            return cached[1]
        if cached is not None and not _ingestion_finished_since(db, cached[2]):
            _fresh_snapshot_cache[org_id] = (now + 900.0, cached[1], cached[2])
            return cached[1]
        snapshot_ids = _compute_fresh_snapshot_ids(db, org_id)
        _fresh_snapshot_cache[org_id] = (
            now + _seconds_until_next_price_refresh(), snapshot_ids, datetime.now(timezone.utc))
        return snapshot_ids


# In-process payload cache for the heaviest read endpoints (facets,
# preview, preview-batch). TTL runs to the next post-ingestion
# refresh boundary (see _seconds_until_next_price_refresh): bids
# change twice daily, payloads keep captured_at.
_payload_cache: dict[tuple, tuple[float, dict, datetime]] = {}
_payload_cache_locks: dict[tuple, threading.Lock] = {}
_payload_cache_guard = threading.Lock()


def _cached_payload(key: tuple, producer, db: Session | None = None) -> dict:
    now = _time.monotonic()
    cached = _payload_cache.get(key)
    if cached is not None and cached[0] > now:
        return copy.deepcopy(cached[1])
    with _payload_cache_guard:
        lock = _payload_cache_locks.setdefault(key, threading.Lock())
    with lock:
        now = _time.monotonic()
        cached = _payload_cache.get(key)
        if cached is not None and cached[0] > now:
            return copy.deepcopy(cached[1])
        if cached is not None and db is not None and not _ingestion_finished_since(db, cached[2]):
            _payload_cache[key] = (now + 900.0, cached[1], cached[2])
            return copy.deepcopy(cached[1])
        payload = producer()
        _payload_cache[key] = (
            now + _seconds_until_next_price_refresh(), copy.deepcopy(payload),
            datetime.now(timezone.utc))
        return payload


def _snapshot_freshness_filters(
    *,
    enforce_latest: bool,
    db: Session | None = None,
    org_id: uuid.UUID | None = None,
) -> list:
    if not enforce_latest:
        return []
    if db is not None and org_id is not None:
        snapshot_ids = _fresh_snapshot_ids(db, org_id)
        if not snapshot_ids:
            return [false()]
        return [PriceSnapshot.id.in_(snapshot_ids)]

    # Fallback (no session available): original correlated form.
    # File-ingestion sources can emit many snapshots per run (one per commodity chunk).
    # Keep rows from the latest completed run for that source to avoid leaking stale markets
    # that disappeared from the newest run (for example, expired delivery/futures combinations).
    latest_completed_run_id = (
        select(IngestionRun.id)
        .where(
            IngestionRun.source_name == Source.name,
            IngestionRun.status == "completed",
        )
        .order_by(desc(func.coalesce(IngestionRun.completed_at, IngestionRun.started_at)), desc(IngestionRun.started_at), desc(IngestionRun.id))
        .limit(1)
        .scalar_subquery()
    )
    snapshot_alias = aliased(PriceSnapshot)
    latest_snapshot_id = (
        select(snapshot_alias.id)
        .where(snapshot_alias.source_id == Source.id)
        .order_by(desc(snapshot_alias.captured_at), desc(snapshot_alias.id))
        .limit(1)
        .scalar_subquery()
    )
    run_id_text = PriceSnapshot.raw_payload_json["ingestion_run_id"].astext
    return [
        or_(
            and_(run_id_text.is_not(None), run_id_text == cast(latest_completed_run_id, String)),
            and_(run_id_text.is_(None), PriceSnapshot.id == latest_snapshot_id),
        )
    ]


def _base_query(
    context: RequestContext,
    *,
    enforce_latest: bool,
    db: Session | None = None,
) -> Select:
    # Phase A audit (2026-11-20): ``PriceSnapshot.raw_payload_json``
    # is deferred — it is the one unbounded-size field on the snapshot
    # (a whole day file per file-ingestion snapshot) and nothing in
    # the price paths reads it in Python; the freshness filters use it
    # in SQL only, which defer does not affect. Same pattern as the
    # basis-tracker fix (2026-11-19 prod OOM on the 512 MB instance).
    query = (
        select(NormalizedPrice, PriceSnapshot)
        .join(PriceSnapshot, PriceSnapshot.id == NormalizedPrice.snapshot_id)
        .join(Source, Source.id == PriceSnapshot.source_id)
        .where(Source.org_id == context.org_id)
        .options(defer(PriceSnapshot.raw_payload_json))
    )
    freshness_filters = _snapshot_freshness_filters(
        enforce_latest=enforce_latest, db=db, org_id=context.org_id
    )
    if freshness_filters:
        query = query.where(*freshness_filters)
    return query


def _with_sorting(query: Select, sort: str) -> Select:
    source_priority = case(
        (Source.source_type == "automated", 0),
        (Source.source_type == "file", 1),
        else_=2,
    )
    if sort == "basis_desc":
        return query.order_by(desc(NormalizedPrice.basis), source_priority.asc(), desc(PriceSnapshot.captured_at))
    if sort == "basis_asc":
        return query.order_by(NormalizedPrice.basis.asc(), source_priority.asc(), desc(PriceSnapshot.captured_at))
    if sort == "cash_bu_desc":
        return query.order_by(desc(NormalizedPrice.cash_price_bu), source_priority.asc(), desc(PriceSnapshot.captured_at))
    if sort == "cash_bu_asc":
        return query.order_by(NormalizedPrice.cash_price_bu.asc(), source_priority.asc(), desc(PriceSnapshot.captured_at))
    if sort == "basis_change_desc":
        return query.order_by(desc(func.abs(NormalizedPrice.basis_change)), source_priority.asc(), desc(PriceSnapshot.captured_at))
    return query.order_by(source_priority.asc(), desc(PriceSnapshot.captured_at), NormalizedPrice.location, NormalizedPrice.commodity_name)


def _load_preview_payload(
    *,
    context: RequestContext,
    db: Session,
    commodity: str | None,
    location: str | None,
    source_name: str | None,
    region: str | None,
    company_id: uuid.UUID | None,
    location_id: uuid.UUID | None,
    captured_date: date | None,
    include_non_canonical: bool,
    sort: str,
    limit: int,
    locations: list[str] | None = None,
    currency: str | None = None,
) -> list[dict[str, object]]:
    enforce_latest = captured_date is None
    filters = _build_filters(
        commodity=commodity,
        location=location,
        source_name=source_name,
        region=region,
        captured_date=captured_date,
        company_id=company_id,
        location_id=location_id,
        locations=locations,
        currency=currency,
    )
    query: Select = _base_query(context, enforce_latest=enforce_latest, db=db)
    query = query.where(*_user_visible_market_filters(include_non_canonical))
    if filters:
        query = query.where(*filters)
    query = _with_sorting(query, sort)

    rows = db.execute(query.limit(limit * 3)).all()
    location_ids = {price.location_id for price, _snapshot in rows if price.location_id is not None}
    company_ids = {price.company_id for price, _snapshot in rows if price.company_id is not None}
    location_company_map = _load_location_company_map(db, location_ids=location_ids)
    location_geo_map = _load_location_geo_map(db, location_ids=location_ids)
    company_ids.update(location_company_map.values())
    company_name_map = _load_company_name_map(db, company_ids=company_ids)
    deduped_rows: list[tuple[NormalizedPrice, PriceSnapshot]] = []
    seen: set[str] = set()
    for price, snapshot in rows:
        if _is_expired_market_period(price):
            continue
        dedupe_key = _preview_row_dedupe_key(
            price,
            company_name_map=company_name_map,
            location_company_map=location_company_map,
        )
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        deduped_rows.append((price, snapshot))
        if len(deduped_rows) >= limit:
            break

    candidate_counts: dict[str, int] = {}
    if deduped_rows:
        key_count_query = (
            select(NormalizedPrice.composite_key, func.count(NormalizedPrice.id))
            .join(PriceSnapshot, PriceSnapshot.id == NormalizedPrice.snapshot_id)
            .join(Source, Source.id == PriceSnapshot.source_id)
            .where(Source.org_id == context.org_id)
            .where(*_user_visible_market_filters(True))
            .where(NormalizedPrice.composite_key.in_([price.composite_key for price, _snapshot in deduped_rows]))
            .group_by(NormalizedPrice.composite_key)
        )
        freshness_filters = _snapshot_freshness_filters(
            enforce_latest=enforce_latest, db=db, org_id=context.org_id
        )
        if freshness_filters:
            key_count_query = key_count_query.where(*freshness_filters)
        if filters:
            key_count_query = key_count_query.where(*filters)
        for composite_key, count in db.execute(key_count_query).all():
            candidate_counts[str(composite_key)] = int(count)

    return [
        _serialize_preview_row(
            price,
            snapshot,
            candidate_counts,
            company_name_map,
            location_company_map,
            location_geo_map,
        )
        for price, snapshot in deduped_rows
    ]


# --- Full-set text search (AgriCharts fix, 2026-12-28) -----------------
# Search surfaces used to read top-cash preview pools (150-200 rows per
# commodity/currency), so most AgriCharts/Farm Market News rows in the
# database never surfaced: Kokomo showed 1 of 87 bids, Mercer Landmark
# and Farmers Win were absent entirely. Text search now queries the
# full latest-run set server-side by company / town / source, with a
# relaxed-but-honest quality bar: a real bid kind with cash OR basis
# (basis-only rows are labelled, not hidden), no regional averages,
# no FOB/transfer/aggregate labels, deduped preferring canonical and
# direct-company rows over the aggregator board. Results are capped
# with the total count shown; payloads use the same ingestion-boundary
# cache as preview, so repeats cost no database egress.
_AGGREGATE_LABEL_RE = re.compile(
    r"\b(average|avg|fob|transfer|aggregate|benchmark)\b", re.IGNORECASE
)
_SEARCH_CANDIDATE_CAP = 4000


def _is_aggregate_label(price: NormalizedPrice) -> bool:
    return bool(_AGGREGATE_LABEL_RE.search(price.location or ""))


def _search_filters(q: str, commodity: str | None, currency: str | None) -> list:
    invalid_labels = tuple(settings.invalid_commodity_labels_set) or ("__invalid_commodity__",)
    filters = [
        func.lower(func.trim(NormalizedPrice.commodity_name)).not_in(invalid_labels),
        NormalizedPrice.price_kind.in_(("cash_bid", "posted_cash")),
        or_(
            NormalizedPrice.cash_price_bu.is_not(None),
            NormalizedPrice.basis.is_not(None),
        ),
        # Expired market periods are dropped in Python below
        # (_is_expired_market_period), same as preview dedupe.
    ]
    # Every token must match company, town/location, or source, so
    # "kokomo frankfort" and "mercer landmark" both narrow correctly.
    for token in [t for t in re.split(r"\s+", q.strip()) if t][:6]:
        pattern = "%" + token.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        conditions = [
            NormalizedPrice.location.ilike(pattern, escape="\\"),
            NormalizedPrice.source_name.ilike(pattern, escape="\\"),
            Company.name.ilike(pattern, escape="\\"),
            Location.town.ilike(pattern, escape="\\"),
            Location.city.ilike(pattern, escape="\\"),
        ]
        # Compact/full aliases (Adam 2026-12-28): "LAC" and "London"
        # both find London Agricultural Commodities rows whichever
        # form the stored company/source name carries.
        for alias in SEARCH_TOKEN_ALIASES.get(token.casefold(), ()):
            alias_pattern = "%" + alias.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            conditions.append(Company.name.ilike(alias_pattern, escape="\\"))
            conditions.append(NormalizedPrice.source_name.ilike(alias_pattern, escape="\\"))
        filters.append(or_(*conditions))
    if commodity:
        from app.services.commodity_normalization import search_patterns_for_query

        patterns = search_patterns_for_query(commodity)
        if patterns:
            filters.append(
                or_(*(NormalizedPrice.commodity_name.ilike(f"%{p}%") for p in patterns))
            )
        else:
            filters.append(NormalizedPrice.commodity_name.ilike(f"%{commodity.strip()}%"))
    if isinstance(currency, str) and currency.strip():
        filters.append(
            func.upper(func.trim(func.coalesce(NormalizedPrice.currency, "")))
            == currency.strip().upper()
        )
    return filters


def _load_text_search_payload(
    *,
    context: RequestContext,
    db: Session,
    q: str,
    commodity: str | None = None,
    currency: str | None = None,
    limit: int = 200,
    offset: int = 0,
) -> dict:
    filters = _search_filters(q, commodity, currency)
    aggregator_keys = settings.canonical_aggregator_sources_set
    aggregator_last = case(
        (
            func.lower(func.trim(func.coalesce(NormalizedPrice.source_name, ""))).in_(
                tuple(aggregator_keys) or ("__none__",)
            ),
            1,
        ),
        else_=0,
    )
    query = (
        _base_query(context, enforce_latest=True, db=db)
        .outerjoin(Company, Company.id == NormalizedPrice.company_id)
        .outerjoin(Location, Location.id == NormalizedPrice.location_id)
        .where(*filters)
        .order_by(
            desc(NormalizedPrice.is_canonical),
            aggregator_last.asc(),
            desc(NormalizedPrice.cash_price_bu),
            desc(PriceSnapshot.captured_at),
        )
    )
    candidates = db.execute(query.limit(_SEARCH_CANDIDATE_CAP)).all()
    location_ids = {price.location_id for price, _ in candidates if price.location_id}
    company_ids = {price.company_id for price, _ in candidates if price.company_id}
    location_company_map = _load_location_company_map(db, location_ids=location_ids)
    location_geo_map = _load_location_geo_map(db, location_ids=location_ids)
    company_ids.update(location_company_map.values())
    company_name_map = _load_company_name_map(db, company_ids=company_ids)

    deduped: list[tuple[NormalizedPrice, PriceSnapshot]] = []
    seen: set[str] = set()
    for price, snapshot in candidates:
        if _is_expired_market_period(price) or _is_aggregate_label(price):
            continue
        key = _preview_row_dedupe_key(
            price,
            company_name_map=company_name_map,
            location_company_map=location_company_map,
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append((price, snapshot))

    total = len(deduped)
    page = deduped[offset : offset + limit]
    rows = [
        _serialize_preview_row(
            price, snapshot, {}, company_name_map, location_company_map, location_geo_map
        )
        for price, snapshot in page
    ]
    return {
        "q": q,
        "rows": rows,
        "row_count": len(rows),
        "total_count": total,
        "offset": offset,
        "limit": limit,
        "truncated": total > offset + len(rows) or len(candidates) >= _SEARCH_CANDIDATE_CAP,
        "note": (
            "Full latest-run set searched by company, town, and source — "
            "not a top-cash pool. Basis-only rows are labelled; regional "
            "averages and FOB/transfer labels are excluded."
        ),
    }


@router.get("/text-search")
def text_search(
    response: Response,
    q: str = Query(..., min_length=2, max_length=120),
    commodity: str | None = Query(None),
    currency: str | None = Query(None, pattern="^(?i:CAD|USD)$"),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0, le=10000),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    """Search every fresh bid by company or town (AgriCharts fix)."""
    _set_public_cache_headers(response)
    normalized_currency = currency.upper() if isinstance(currency, str) else None
    return _cached_payload(
        ("text-search", context.org_id, q.strip().casefold(), commodity,
         normalized_currency, limit, offset),
        lambda: _load_text_search_payload(
            context=context, db=db, q=q, commodity=commodity,
            currency=normalized_currency, limit=limit, offset=offset,
        ),
        db=db,
    )


@router.get("")
def list_normalized_prices(
    commodity: str | None = Query(None),
    location: str | None = Query(None),
    locations: str | None = Query(None),
    source_name: str | None = Query(None),
    region: str | None = Query(None),
    company_id: uuid.UUID | None = Query(None),
    location_id: uuid.UUID | None = Query(None),
    captured_date: date | None = Query(None),
    include_non_canonical: bool = Query(False),
    limit: int = Query(200, ge=1, le=1000),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    enforce_latest = captured_date is None
    query: Select = _base_query(context, enforce_latest=enforce_latest, db=db).where(*_user_visible_market_filters(include_non_canonical)).order_by(desc(PriceSnapshot.captured_at), NormalizedPrice.location)

    filters = _build_filters(
        commodity=commodity,
        location=location,
        source_name=source_name,
        region=region,
        captured_date=captured_date,
        company_id=company_id,
        location_id=location_id,
        locations=_parse_locations(locations),
    )
    if filters:
        query = query.where(*filters)

    rows = db.execute(query.limit(limit * 3)).all()
    filtered_rows: list[tuple[NormalizedPrice, PriceSnapshot]] = []
    for price, snapshot in rows:
        if _is_expired_market_period(price):
            continue
        filtered_rows.append((price, snapshot))
        if len(filtered_rows) >= limit:
            break
    company_name_map = _load_company_name_map(
        db,
        company_ids={price.company_id for price, _snapshot in filtered_rows if price.company_id is not None},
    )

    return {
        "rows": [
            {
                "id": str(price.id),
                "snapshot_id": str(price.snapshot_id),
                "company_id": str(price.company_id) if price.company_id else None,
                "location_id": str(price.location_id) if price.location_id else None,
                "captured_at": snapshot.captured_at.isoformat() if snapshot.captured_at else None,
                "location": canonical_location_name(price.location) or "-",
                "company_name": _display_company_name_for_row(price, company_name_map=company_name_map),
                "commodity_name": canonical_commodity_name(price.commodity_name) or "-",
                "source_name": canonical_source_name(price.source_name),
                "source_attribution": _source_attribution_name(price.source_name),
                "delivery_start": normalize_text(price.delivery_start),
                "delivery_end": normalize_text(price.delivery_end),
                "delivery_label": _canonical_month_label(normalize_text(price.delivery_label)),
                "futures_month": _canonical_month_label(normalize_text(price.futures_month)),
                "futures_price": _to_float(price.futures_price),
                "futures_change": _coalesce_zero(_to_float(getattr(price, "futures_change", None))),
                "basis": _to_basis_float(price.basis),
                "cash_price_bu": _to_float(price.cash_price_bu),
                "cash_price_mt": _to_float(price.cash_price_mt),
                "currency": resolve_currency(getattr(price, "currency", None), source_name=price.source_name),
                "currency_unknown": resolve_currency(getattr(price, "currency", None), source_name=price.source_name) is None,
                "basis_change": _coalesce_zero(_to_basis_float(price.basis_change)),
                "basis_last_changed_at": price.basis_last_changed_at.isoformat() if price.basis_last_changed_at else None,
                "cash_price_bu_change": _coalesce_zero(_to_float(price.cash_price_bu_change)),
                "cash_price_mt_change": _coalesce_zero(_to_float(price.cash_price_mt_change)),
                "composite_key": price.composite_key,
                "is_canonical": price.is_canonical,
                "canonical_rank": price.canonical_rank,
                "canonical_reason": price.canonical_reason,
            }
            for price, snapshot in filtered_rows
        ]
    }


@router.get("/facets")
def facets(
    response: Response,
    captured_date: date | None = Query(None),
    include_non_canonical: bool = Query(False),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    _set_public_cache_headers(response)
    # Facets run five distinct/group scans; measured live 2026-12-12 at
    # a 502 after ~69s uncached. Serve from the 5-minute payload cache
    # (single-flight) so filter dropdowns stop competing with preview.
    return _cached_payload(
        ("facets", context.org_id, captured_date, include_non_canonical),
        lambda: _load_facets_payload(
            captured_date=captured_date,
            include_non_canonical=include_non_canonical,
            context=context,
            db=db,
        ),
        db=db,
    )


def _load_facets_payload(
    *,
    captured_date: date | None,
    include_non_canonical: bool,
    context: RequestContext,
    db: Session,
) -> dict:
    enforce_latest = captured_date is None
    freshness_filters = _snapshot_freshness_filters(
        enforce_latest=enforce_latest, db=db, org_id=context.org_id
    )
    filters = _build_filters(
        commodity=None,
        location=None,
        source_name=None,
        region=None,
        captured_date=captured_date,
    )
    commodity_query = (
        select(func.distinct(NormalizedPrice.commodity_name))
        .join(PriceSnapshot, PriceSnapshot.id == NormalizedPrice.snapshot_id)
        .join(Source, Source.id == PriceSnapshot.source_id)
        .where(Source.org_id == context.org_id)
        .where(*_user_visible_market_filters(include_non_canonical))
    )
    if freshness_filters:
        commodity_query = commodity_query.where(*freshness_filters)
    location_query = (
        select(func.distinct(NormalizedPrice.location))
        .join(PriceSnapshot, PriceSnapshot.id == NormalizedPrice.snapshot_id)
        .join(Source, Source.id == PriceSnapshot.source_id)
        .where(Source.org_id == context.org_id)
        .where(*_user_visible_market_filters(include_non_canonical))
    )
    if freshness_filters:
        location_query = location_query.where(*freshness_filters)
    source_query = (
        select(func.distinct(NormalizedPrice.source_name))
        .join(PriceSnapshot, PriceSnapshot.id == NormalizedPrice.snapshot_id)
        .join(Source, Source.id == PriceSnapshot.source_id)
        .where(Source.org_id == context.org_id)
        .where(*_user_visible_market_filters(include_non_canonical))
    )
    if freshness_filters:
        source_query = source_query.where(*freshness_filters)
    if filters:
        commodity_query = commodity_query.where(*filters)
        location_query = location_query.where(*filters)
        source_query = source_query.where(*filters)

    commodity_map: dict[str, str] = {}
    for value in db.execute(commodity_query).scalars().all():
        normalized = canonical_commodity_name(value)
        key = canonical_key(normalized)
        if key and normalized and key not in commodity_map:
            commodity_map[key] = normalized

    location_map: dict[str, str] = {}
    for value in db.execute(location_query).scalars().all():
        normalized = canonical_location_name(value)
        key = canonical_key(normalized)
        if key and normalized and key not in location_map:
            location_map[key] = normalized

    company_map: dict[str, str] = {}
    region_map: dict[str, str] = {}
    for value in db.execute(source_query).scalars().all():
        scope, label = source_scope(value)
        key = canonical_key(label)
        if not key or not label:
            continue
        if scope == "region":
            if key not in region_map:
                region_map[key] = label
        else:
            display_name = _display_company_name(label)
            display_key = canonical_key(display_name)
            if display_name and display_key and display_key not in company_map:
                company_map[display_key] = display_name

    company_rows_query = (
        select(Company.id, Company.name, func.count(func.distinct(NormalizedPrice.composite_key)).label("market_count"))
        .join(NormalizedPrice, NormalizedPrice.company_id == Company.id)
        .join(PriceSnapshot, PriceSnapshot.id == NormalizedPrice.snapshot_id)
        .join(Source, Source.id == PriceSnapshot.source_id)
        .where(Source.org_id == context.org_id)
        .where(*_user_visible_market_filters(include_non_canonical))
        .group_by(Company.id, Company.name)
        .order_by(Company.name.asc())
    )
    if freshness_filters:
        company_rows_query = company_rows_query.where(*freshness_filters)
    location_rows_query = (
        select(
            Location.id,
            Location.name,
            Location.region,
            func.count(func.distinct(NormalizedPrice.composite_key)).label("market_count"),
        )
        .join(NormalizedPrice, NormalizedPrice.location_id == Location.id)
        .join(PriceSnapshot, PriceSnapshot.id == NormalizedPrice.snapshot_id)
        .join(Source, Source.id == PriceSnapshot.source_id)
        .where(Source.org_id == context.org_id)
        .where(*_user_visible_market_filters(include_non_canonical))
        .group_by(Location.id, Location.name, Location.region)
        .order_by(Location.name.asc())
    )
    if freshness_filters:
        location_rows_query = location_rows_query.where(*freshness_filters)
    if filters:
        company_rows_query = company_rows_query.where(*filters)
        location_rows_query = location_rows_query.where(*filters)

    company_rows = db.execute(company_rows_query).all()
    location_rows = db.execute(location_rows_query).all()

    deduped_companies: dict[str, dict[str, object]] = {}
    for company_id, name, market_count in company_rows:
        display_name = _display_company_name(name)
        if display_name is None:
            continue
        key = canonical_key(display_name)
        if not key or not display_name:
            continue
        if key not in deduped_companies:
            deduped_companies[key] = {"id": str(company_id), "name": display_name, "market_count": int(market_count or 0)}

    deduped_locations: dict[str, dict[str, object]] = {}
    for location_id, name, region, market_count in location_rows:
        display_name = canonical_location_name(name) or (name or "").strip()
        key = canonical_key(display_name)
        if not key or not display_name:
            continue
        if key not in deduped_locations:
            deduped_locations[key] = {
                "id": str(location_id),
                "name": display_name,
                "region": normalize_text(region),
                "market_count": int(market_count or 0),
            }

    fallback_company_market_counts: dict[str, int] = {}
    for location_row in deduped_locations.values():
        location_name = str(location_row.get("name") or "")
        location_key = canonical_key(location_name)
        if not location_key:
            continue
        fallback_company_name = LOCATION_COMPANY_DISPLAY_OVERRIDES.get(location_key)
        if not fallback_company_name:
            continue
        fallback_key = canonical_key(fallback_company_name)
        if not fallback_key:
            continue
        fallback_company_market_counts[fallback_key] = int(
            fallback_company_market_counts.get(fallback_key, 0)
        ) + int(location_row.get("market_count") or 0)

    company_identity_map = _load_company_display_identity_map(db, org_id=context.org_id)
    for fallback_key, fallback_market_count in fallback_company_market_counts.items():
        existing = deduped_companies.get(fallback_key)
        if existing is not None:
            existing["market_count"] = max(int(existing.get("market_count") or 0), int(fallback_market_count or 0))
            continue
        identity = company_identity_map.get(fallback_key)
        if identity is None:
            continue
        company_id, display_name = identity
        deduped_companies[fallback_key] = {
            "id": company_id,
            "name": display_name,
            "market_count": int(fallback_market_count or 0),
        }

    minimum_market_count = max(1, int(settings.user_visible_facet_min_market_count))
    company_row_values = _prune_facet_rows(list(deduped_companies.values()), minimum_market_count=minimum_market_count)
    forced_company_names = {
        company_name
        for company_name in LOCATION_COMPANY_DISPLAY_OVERRIDES.values()
        if company_name
    }
    company_row_values = _append_forced_company_rows(
        company_row_values,
        all_company_rows_by_key=deduped_companies,
        forced_company_names=forced_company_names,
    )
    location_row_values = _prune_facet_rows(list(deduped_locations.values()), minimum_market_count=minimum_market_count)
    company_name_values = sorted({str(row["name"]) for row in company_row_values})
    location_name_values = sorted({str(row["name"]) for row in location_row_values})

    return {
        "commodities": sorted(commodity_map.values()),
        "locations": location_name_values,
        "source_names": sorted([*company_name_values, *region_map.values()]),
        "company_names": company_name_values,
        "region_names": sorted(region_map.values()),
        "company_rows": sorted(company_row_values, key=lambda row: str(row["name"])),
        "location_rows": sorted(location_row_values, key=lambda row: str(row["name"])),
    }



@router.get("/search")
def radius_search(
    response: Response,
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    radius_km: float = Query(100, gt=0, le=1000),
    commodity: str | None = Query(None, description="Comma-separated commodity names"),
    limit: int = Query(500, ge=1, le=2000),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    """Radius bid search on resolved location coordinates.

    Server-side: SQL bounding-box prefilter on locations lat/lng,
    exact haversine in Python. Unlike /preview top-N pools this
    cannot starve a region (Ottawa 100 km returned 3 December bids
    from the hardcoded-town client filter). Rows whose location has
    no coordinates yet are excluded and counted, never guessed.
    """
    # Egress audit (2026-12-23): radius search was uncached -- every
    # /best-bids lookup re-read rows through the Supabase pooler.
    # Bids change twice daily, so serve repeats from the payload
    # cache (key rounds coordinates to ~100 m; distances in the
    # payload are computed from the first caller's exact origin,
    # which the rounding keeps within 0.1 km labelling).
    _set_public_cache_headers(response)
    return _cached_payload(
        (
            "radius-search",
            context.org_id,
            round(lat, 3),
            round(lng, 3),
            radius_km,
            commodity,
            limit,
        ),
        lambda: _load_radius_search_payload(
            lat=lat, lng=lng, radius_km=radius_km, commodity=commodity,
            limit=limit, context=context, db=db,
        ),
        db=db,
    )


def _load_radius_search_payload(
    *, lat: float, lng: float, radius_km: float, commodity: str | None,
    limit: int, context: RequestContext, db: Session,
) -> dict:
    from app.services.location_geocoding import bounding_box, haversine_km

    min_lat, max_lat, min_lng, max_lng = bounding_box(lat, lng, radius_km)
    query = _base_query(context, enforce_latest=True, db=db)
    query = query.where(*_user_visible_market_filters(False))
    query = query.join(Location, Location.id == NormalizedPrice.location_id).where(
        Location.latitude.is_not(None),
        Location.longitude.is_not(None),
        Location.latitude >= min_lat, Location.latitude <= max_lat,
        Location.longitude >= min_lng, Location.longitude <= max_lng,
        NormalizedPrice.cash_price_bu.is_not(None),
    )
    commodities = [c.strip() for c in (commodity or "").split(",") if c.strip()]
    if commodities:
        query = query.where(or_(*(
            NormalizedPrice.commodity_name.ilike(f"%{c}%") for c in commodities
        )))
    query = _with_sorting(query, "cash_bu_desc")
    rows = db.execute(query.limit(limit * 3)).all()
    location_ids = {price.location_id for price, _ in rows if price.location_id}
    company_ids = {price.company_id for price, _ in rows if price.company_id}
    location_company_map = _load_location_company_map(db, location_ids=location_ids)
    location_geo_map = _load_location_geo_map(db, location_ids=location_ids)
    company_ids.update(location_company_map.values())
    company_name_map = _load_company_name_map(db, company_ids=company_ids)
    out: list[dict[str, object]] = []
    seen: set[str] = set()
    for price, snapshot in rows:
        if _is_expired_market_period(price):
            continue
        geo = location_geo_map.get(price.location_id) or {}
        if geo.get("latitude") is None:
            continue
        distance = haversine_km(lat, lng, float(geo["latitude"]), float(geo["longitude"]))
        if distance > radius_km:
            continue
        key = _preview_row_dedupe_key(price, company_name_map=company_name_map,
                                      location_company_map=location_company_map)
        if key in seen:
            continue
        seen.add(key)
        row = _serialize_preview_row(price, snapshot, {}, company_name_map,
                                     location_company_map, location_geo_map)
        row["distance_km"] = round(distance, 1)
        out.append(row)
        if len(out) >= limit:
            break
    return {"rows": out, "radius_km": radius_km, "origin": {"lat": lat, "lng": lng}}


@router.get("/preview")
def preview(
    response: Response,
    commodity: str | None = Query(None),
    location: str | None = Query(None),
    locations: str | None = Query(None),
    source_name: str | None = Query(None),
    region: str | None = Query(None),
    currency: str | None = Query(
        None,
        pattern="^(?i:CAD|USD)$",
        description="Only rows whose stored currency is this ISO code; unknown-currency rows are excluded.",
    ),
    company_id: uuid.UUID | None = Query(None),
    location_id: uuid.UUID | None = Query(None),
    captured_date: date | None = Query(None),
    include_non_canonical: bool = Query(False),
    sort: str = Query(
        "captured_desc",
        pattern="^(captured_desc|basis_desc|basis_asc|cash_bu_desc|cash_bu_asc|basis_change_desc)$",
    ),
    limit: int = Query(80, ge=1, le=250),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    # Egress (2026-12-22): single preview was uncached, so every page
    # view re-read rows through the Supabase pooler. Same single-flight
    # payload cache as preview-batch/facets.
    _set_public_cache_headers(response)
    parsed_locations = _parse_locations(locations)
    normalized_currency = currency.upper() if isinstance(currency, str) else None
    return _cached_payload(
        (
            "preview",
            context.org_id,
            commodity,
            location,
            tuple(parsed_locations or ()),
            source_name,
            region,
            company_id,
            location_id,
            captured_date,
            include_non_canonical,
            sort,
            limit,
            normalized_currency,
        ),
        lambda: {
            "rows": _load_preview_payload(
                context=context,
                db=db,
                commodity=commodity,
                location=location,
                source_name=source_name,
                region=region,
                company_id=company_id,
                location_id=location_id,
                captured_date=captured_date,
                include_non_canonical=include_non_canonical,
                sort=sort,
                limit=limit,
                locations=parsed_locations,
                currency=normalized_currency,
            )
        },
        db=db,
    )


@router.post("/preview-batch")
def preview_batch(
    body: PreviewBatchBody,
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    """Aggregated preview pools for the homepage, cached server-side.

    The homepage needs 24 differently filtered/sorted preview pools.
    Firing those as 24 HTTP requests against the single free-tier API
    instance made every homepage load compete with itself. This
    endpoint computes the named pools in one request and serves the
    whole batch from the existing 5-minute single-flight payload
    cache (ingestion runs twice daily; rows keep captured_at).
    """
    keys = [request.key for request in body.requests]
    if len(set(keys)) != len(keys):
        raise HTTPException(status_code=422, detail="Preview batch keys must be unique")
    cache_key = (
        "preview-batch",
        context.org_id,
        tuple(
            (
                request.key,
                request.commodity,
                tuple(request.locations or ()),
                request.source_name,
                request.currency.upper() if request.currency else None,
                request.sort,
                request.limit,
            )
            for request in body.requests
        ),
    )

    def produce() -> dict:
        return {
            "pools": {
                request.key: _load_preview_payload(
                    context=context,
                    db=db,
                    commodity=request.commodity,
                    location=None,
                    source_name=request.source_name,
                    region=None,
                    company_id=None,
                    location_id=None,
                    captured_date=None,
                    include_non_canonical=False,
                    sort=request.sort,
                    limit=request.limit,
                    locations=request.locations,
                    currency=request.currency.upper() if request.currency else None,
                )
                for request in body.requests
            }
        }

    return _cached_payload(cache_key, produce, db=db)


def build_public_snapshot(
    *, context: RequestContext, db: Session
) -> tuple[dict[str, list[dict]], dict]:
    """Homepage pools + facets for the static snapshot publisher.

    Same queries as POST /preview-batch and GET /facets (the exact
    payloads the homepage/board render today), so the published JSON
    is byte-for-byte the same rows -- Company - Town, $/bu, CAD/USD
    separate, captured_at labelling. Called by
    app.jobs.publish_static_snapshot after each ingestion; the web
    layer then serves public reads from Cloudflare instead of
    re-reading Supabase on every cold API process.
    """
    pools = {
        spec.key: _load_preview_payload(
            context=context,
            db=db,
            commodity=spec.commodity,
            location=None,
            source_name=spec.source_name,
            region=None,
            company_id=None,
            location_id=None,
            captured_date=None,
            include_non_canonical=False,
            sort=spec.sort,
            limit=spec.limit,
            locations=list(spec.locations) if spec.locations else None,
            currency=spec.currency,
        )
        for spec in homepage_pool_specs()
    }
    facets = _load_facets_payload(
        captured_date=None,
        include_non_canonical=False,
        context=context,
        db=db,
    )
    return pools, facets


@router.get("/preview-grouped")
def preview_grouped(
    response: Response,
    commodity: str | None = Query(None),
    location: str | None = Query(None),
    locations: str | None = Query(None),
    source_name: str | None = Query(None),
    region: str | None = Query(None),
    company_id: uuid.UUID | None = Query(None),
    location_id: uuid.UUID | None = Query(None),
    captured_date: date | None = Query(None),
    include_non_canonical: bool = Query(False),
    sort: str = Query(
        "captured_desc",
        pattern="^(captured_desc|basis_desc|basis_asc|cash_bu_desc|cash_bu_asc|basis_change_desc)$",
    ),
    limit: int = Query(80, ge=1, le=250),
    rows_per_group: int = Query(8, ge=1, le=20),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    # Egress audit (2026-12-23): grouped preview was uncached
    # (dashboard fetches it no-store per load). Same payload cache
    # as preview; data changes twice daily.
    _set_public_cache_headers(response)
    parsed_locations = _parse_locations(locations)

    def produce() -> dict:
        rows = _load_preview_payload(
            context=context,
            db=db,
            commodity=commodity,
            location=location,
            source_name=source_name,
            region=region,
            company_id=company_id,
            location_id=location_id,
            captured_date=captured_date,
            include_non_canonical=include_non_canonical,
            sort=sort,
            limit=limit,
            locations=parsed_locations,
        )
        return {
            "groups": _group_preview_rows_by_delivery(rows, rows_per_group=rows_per_group),
            "row_count": len(rows),
        }

    return _cached_payload(
        (
            "preview-grouped", context.org_id, commodity, location,
            tuple(parsed_locations or ()), source_name, region,
            company_id, location_id, captured_date,
            include_non_canonical, sort, limit, rows_per_group,
        ),
        produce,
        db=db,
    )


@router.get("/top-movers")
def top_movers(
    response: Response,
    commodity: str | None = Query(None),
    location: str | None = Query(None),
    locations: str | None = Query(None),
    source_name: str | None = Query(None),
    region: str | None = Query(None),
    company_id: uuid.UUID | None = Query(None),
    location_id: uuid.UUID | None = Query(None),
    captured_date: date | None = Query(None),
    include_non_canonical: bool = Query(False),
    limit: int = Query(10, ge=1, le=100),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    # Egress audit (2026-12-23): top-movers was uncached (dashboard
    # fetches it no-store per load). Same payload cache as preview.
    _set_public_cache_headers(response)
    return _cached_payload(
        (
            "top-movers", context.org_id, commodity, location,
            tuple(_parse_locations(locations) or ()), source_name,
            region, company_id, location_id, captured_date,
            include_non_canonical, limit,
        ),
        lambda: _load_top_movers_payload(
            commodity=commodity, location=location, locations=locations,
            source_name=source_name, region=region,
            company_id=company_id, location_id=location_id,
            captured_date=captured_date,
            include_non_canonical=include_non_canonical, limit=limit,
            context=context, db=db,
        ),
        db=db,
    )


def _load_top_movers_payload(
    commodity: str | None = Query(None),
    location: str | None = Query(None),
    locations: str | None = Query(None),
    source_name: str | None = Query(None),
    region: str | None = Query(None),
    company_id: uuid.UUID | None = Query(None),
    location_id: uuid.UUID | None = Query(None),
    captured_date: date | None = Query(None),
    include_non_canonical: bool = Query(False),
    limit: int = Query(10, ge=1, le=100),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    enforce_latest = captured_date is None
    # Via _base_query so the raw_payload_json deferral applies here
    # too (Phase A audit, 2026-11-20); _base_query applies the same
    # freshness filters this handler used to add by hand.
    query: Select = (
        _base_query(context, enforce_latest=enforce_latest, db=db)
        .where(NormalizedPrice.basis_change.is_not(None))
        .where(*_user_visible_market_filters(include_non_canonical))
        .order_by(desc(func.abs(NormalizedPrice.basis_change)), desc(PriceSnapshot.captured_at))
    )

    filters = _build_filters(
        commodity=commodity,
        location=location,
        source_name=source_name,
        region=region,
        captured_date=captured_date,
        company_id=company_id,
        location_id=location_id,
        locations=_parse_locations(locations),
    )
    if filters:
        query = query.where(*filters)

    rows = db.execute(query.limit(limit * 3)).all()
    filtered_rows: list[tuple[NormalizedPrice, PriceSnapshot]] = []
    for price, snapshot in rows:
        if _is_expired_market_period(price):
            continue
        filtered_rows.append((price, snapshot))
        if len(filtered_rows) >= limit:
            break
    company_name_map = _load_company_name_map(
        db,
        company_ids={price.company_id for price, _snapshot in filtered_rows if price.company_id is not None},
    )

    return {
        "rows": [
            {
                "id": str(price.id),
                "snapshot_id": str(price.snapshot_id),
                "captured_at": snapshot.captured_at.isoformat() if snapshot.captured_at else None,
                "location": canonical_location_name(price.location) or "-",
                "company_name": _display_company_name_for_row(price, company_name_map=company_name_map),
                "commodity_name": canonical_commodity_name(price.commodity_name) or "-",
                "source_name": canonical_source_name(price.source_name),
                "source_attribution": _source_attribution_name(price.source_name),
                "basis": _to_basis_float(price.basis),
                "basis_change": _coalesce_zero(_to_basis_float(price.basis_change)),
                "basis_last_changed_at": price.basis_last_changed_at.isoformat() if price.basis_last_changed_at else None,
                "futures_change": _coalesce_zero(_to_float(getattr(price, "futures_change", None))),
                "cash_price_bu": _to_float(price.cash_price_bu),
                "cash_price_bu_change": _coalesce_zero(_to_float(price.cash_price_bu_change)),
                "cash_price_mt": _to_float(price.cash_price_mt),
                "cash_price_mt_change": _coalesce_zero(_to_float(price.cash_price_mt_change)),
                "currency": resolve_currency(getattr(price, "currency", None), source_name=price.source_name),
                "currency_unknown": resolve_currency(getattr(price, "currency", None), source_name=price.source_name) is None,
            }
            for price, snapshot in filtered_rows
        ]
    }


@router.get("/summary")
def summary(
    commodity: str | None = Query(None),
    location: str | None = Query(None),
    locations: str | None = Query(None),
    source_name: str | None = Query(None),
    region: str | None = Query(None),
    company_id: uuid.UUID | None = Query(None),
    location_id: uuid.UUID | None = Query(None),
    captured_date: date | None = Query(None),
    include_non_canonical: bool = Query(False),
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
):
    enforce_latest = captured_date is None
    freshness_filters = _snapshot_freshness_filters(
        enforce_latest=enforce_latest, db=db, org_id=context.org_id
    )
    filters = _build_filters(
        commodity=commodity,
        location=location,
        source_name=source_name,
        region=region,
        captured_date=captured_date,
        company_id=company_id,
        location_id=location_id,
        locations=_parse_locations(locations),
    )

    normalized_basis_expr = case(
        (func.abs(NormalizedPrice.basis) >= 10, NormalizedPrice.basis / 100),
        else_=NormalizedPrice.basis,
    )
    basis_query = (
        select(func.avg(normalized_basis_expr), func.count(NormalizedPrice.id))
        .join(PriceSnapshot, PriceSnapshot.id == NormalizedPrice.snapshot_id)
        .join(Source, Source.id == PriceSnapshot.source_id)
        .where(Source.org_id == context.org_id)
        .where(*_user_visible_market_filters(include_non_canonical))
    )
    if freshness_filters:
        basis_query = basis_query.where(*freshness_filters)
    if filters:
        basis_query = basis_query.where(*filters)

    avg_basis, row_count = db.execute(basis_query).one()

    active_alert_rules = db.execute(
        select(func.count(AlertRule.id)).where(AlertRule.org_id == context.org_id, AlertRule.is_active.is_(True))
    ).scalar_one()

    open_alerts = db.execute(
        select(func.count(Alert.id))
        .join(AlertRule, AlertRule.id == Alert.alert_rule_id)
        .where(AlertRule.org_id == context.org_id, Alert.status.in_(["new", "open", "pending"]))
    ).scalar_one()

    return {
        "average_basis": _to_float(avg_basis),
        "row_count": int(row_count or 0),
        "active_alert_rules": int(active_alert_rules or 0),
        "open_alerts": int(open_alerts or 0),
    }
