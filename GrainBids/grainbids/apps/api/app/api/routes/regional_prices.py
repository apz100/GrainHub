"""Public regional-prices page API.

``GET /api/regional-prices`` is public: no auth, no ``X-Org-Id``
header, no user data. It returns the stored prices that are NOT
standing per-elevator cash bids — the ``regional_average`` rows
(AMS state reports, PDQ, GrainWiz) and the ``trade`` rows
(Johnston's Daily Trades) — grouped by region, latest row per
(region, commodity, delivery, kind, currency).

These rows are invisible in best-bids by design: the best-bids
quality filters require a futures month, a futures price, a basis
and both cash prices, and regional averages / trades carry none
of those (see ``_build_quality_filters``). This route is the
dedicated view for them, so a stored regional price is never
mistaken for a bid at a place.

Currency (decision 2026-11-20): each row carries its stored
source currency (migration 0022); rows whose source records none
report ``currency: null`` with ``currency_unknown: true``. Rows
are grouped by region and never compared across currencies.
Conversion happens only when the caller explicitly passes
``convert_to=CAD|USD``; converted rows are labelled with the Bank
of Canada daily noon rate and its as-of date (see
``app.services.fx_rates``), and rows with an unknown currency are
never converted.

Price units: a row shows its $/bu price when one is stored
(``unit: "bu"``) and falls back to its $/MT price when only that
is stored (PDQ and GrainWiz publish $CAD/t; ``unit: "mt"``).
Both figures are always present in the payload when stored.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session, defer

from app.api.routes.best_bids import _convert_bids
from app.api.routes.normalized_prices import (
    _canonical_month_label,
    _to_basis_float,
    _to_float,
)
from app.core.config import settings
from app.db.session import get_db
from app.models.normalized_price import PRICE_KINDS, NormalizedPrice
from app.models.price_snapshot import PriceSnapshot
from app.services.market_canonicalization import canonical_commodity_name, normalize_text
from app.services.currency_rules import resolve_currency

router = APIRouter(prefix="/api/regional-prices", tags=["regional-prices"])

# Newest-first fetch; the dedup below keeps the first row per key,
# so the fetch must cover the latest poll of every regional source
# (currently ~800 distinct regional keys, two polls a day).
_REGIONAL_FETCH_LIMIT = 3000

REGIONAL_KINDS: tuple[str, ...] = ("regional_average", "trade")

NOTE = (
    "Regional averages (AMS state reports, PDQ, GrainWiz) and completed "
    "trades (Johnston's Daily Trades) from real normalized prices already "
    "in the database. These are prices for a region, or prices something "
    "actually sold for — not standing cash bids at an elevator, and they "
    "never appear in best-bids. One row per region, commodity, delivery "
    "and kind: the latest stored row. Each row carries its stored source "
    "currency; rows are grouped by region and ranked only within their "
    "own currency; the limit caps each region. No conversion is applied "
    "unless convert_to is passed. "
    "Unit is \"bu\" when a $/bu price is stored, otherwise \"mt\" "
    "(cash_price_mt, also shown when stored)."
)

CONVERTED_NOTE = (
    "Converted figures use the Bank of Canada daily noon rate shown "
    "in fx (with its as-of date); each converted row is labelled "
    "converted true with its original currency and original cash "
    "price. Rows with an unknown currency are never converted."
)


def _delivery_label(price: NormalizedPrice) -> str:
    return _canonical_month_label(
        normalize_text(price.delivery_label)
        or normalize_text(price.delivery_end)
        or normalize_text(price.futures_month)
    ) or "Unspecified"


@router.get("")
def regional_prices(
    commodity: str | None = Query(None),
    region: str | None = Query(None),
    kind: str = Query(
        "all",
        description="Which non-bid kinds to include: all, regional_average, or trade.",
    ),
    limit: int = Query(50, ge=1, le=100, description="Max rows per region (per currency)."),
    convert_to: str | None = Query(
        None,
        description=(
            "Explicit FX toggle: convert every row with a known currency "
            "to this ISO currency (CAD or USD) using the Bank of Canada "
            "daily noon rate, labelled in the response. Omitted (the "
            "default): no conversion, rows grouped by region and currency."
        ),
    ),
    db: Session = Depends(get_db),
):
    target_currency: str | None = None
    # isinstance guard: direct (non-HTTP) callers receive the Query()
    # default object itself when they omit convert_to; that means
    # "not requested", exactly like an absent query parameter.
    if isinstance(convert_to, str) and convert_to.strip():
        target_currency = convert_to.strip().upper()
        if target_currency not in {"CAD", "USD"}:
            raise HTTPException(
                status_code=400,
                detail="convert_to must be CAD or USD (the only currencies stored prices use).",
            )
    wanted_kind = (kind or "all").strip().casefold()
    if wanted_kind == "all":
        kinds = list(REGIONAL_KINDS)
    elif wanted_kind in REGIONAL_KINDS:
        kinds = [wanted_kind]
    else:
        raise HTTPException(
            status_code=400,
            detail="kind must be all, regional_average, or trade.",
        )
    invalid = {(label or "").strip().casefold() for label in settings.invalid_commodity_labels_set}
    wanted = (commodity or "").strip().casefold() or None
    wanted_region = (region or "").strip().casefold() or None

    query = (
        select(NormalizedPrice, PriceSnapshot)
        .join(PriceSnapshot, PriceSnapshot.id == NormalizedPrice.snapshot_id)
        .where(
            NormalizedPrice.price_kind.in_(kinds),
            or_(
                NormalizedPrice.cash_price_bu.is_not(None),
                NormalizedPrice.cash_price_mt.is_not(None),
            ),
        )
        .order_by(desc(PriceSnapshot.captured_at), desc(NormalizedPrice.cash_price_bu))
        # Only snapshot.captured_at is read; defer the unbounded
        # raw_payload_json (same as best-bids).
        .options(defer(PriceSnapshot.raw_payload_json))
    )
    rows = db.execute(query.limit(_REGIONAL_FETCH_LIMIT)).all()

    # Sort in Python as well as SQL so the latest-row pick does not
    # depend on the database returning rows in order (same rationale
    # as best-bids).
    rows = sorted(
        rows,
        key=lambda pair: (
            -(pair[1].captured_at.timestamp() if pair[1] is not None and pair[1].captured_at is not None else 0.0),
            -(_to_float(pair[0].cash_price_bu) if _to_float(pair[0].cash_price_bu) is not None else float("-inf")),
        ),
    )

    # Newest first: rows arrive captured_at descending, so the first
    # row seen for a key wins. A key is one stored price: region,
    # commodity, delivery, kind and currency.
    latest_by_key: dict[tuple[str, str, str, str, str], dict[str, object]] = {}
    for price, snapshot in rows:
        # Kind is filtered in SQL for real databases; enforce it here
        # too so the pick never depends on the query alone.
        if price.price_kind not in kinds:
            continue
        name = (price.commodity_name or "").strip()
        if not name or name.casefold() in invalid:
            continue
        if wanted and wanted not in name.casefold():
            continue
        location = (price.location or "").strip()
        if wanted_region and wanted_region not in location.casefold():
            continue
        commodity_label = canonical_commodity_name(name) or name
        delivery = _delivery_label(price)
        currency = resolve_currency(price.currency, source_name=price.source_name)
        key = (
            location.casefold(),
            commodity_label.casefold(),
            delivery.casefold(),
            price.price_kind,
            currency or "",
        )
        if key in latest_by_key:
            continue
        captured = snapshot.captured_at if snapshot is not None else None
        if captured is not None and captured.tzinfo is None:
            captured = captured.replace(tzinfo=timezone.utc)
        latest_by_key[key] = {
            "region": location,
            "commodity_name": commodity_label,
            "price_kind": price.price_kind,
            "cash_price_bu": _to_float(price.cash_price_bu),
            "cash_price_mt": _to_float(price.cash_price_mt),
            "basis": _to_basis_float(price.basis),
            "futures_price": _to_float(price.futures_price),
            "delivery_label": delivery,
            "currency": currency,
            "currency_unknown": currency is None,
            "converted": False,
            "quote_date": captured.date().isoformat() if captured else None,
            "captured_at": captured.isoformat() if captured else None,
            "source": price.source_name,
        }

    entries = list(latest_by_key.values())

    fx_payload: dict[str, object] | None = None
    if target_currency is not None:
        fx_payload = _convert_bids(entries, target_currency=target_currency)

    # Display price: $/bu when stored, otherwise $/MT. Computed
    # after conversion so a converted row shows its converted price.
    for entry in entries:
        bu = entry["cash_price_bu"]
        mt = entry["cash_price_mt"]
        if isinstance(bu, (int, float)):
            entry["price"] = bu
            entry["unit"] = "bu"
        else:
            entry["price"] = mt
            entry["unit"] = "mt"

    # Group by region + currency (a region is single-source, so in
    # practice a region is one currency; the key keeps the currency
    # rule explicit). Known currencies first in ISO order, unknown
    # last; regions alphabetical. The limit caps each region so one
    # big state can never crowd out the rest.
    def _group_order(item: tuple[tuple[str, str], list[dict[str, object]]]) -> tuple[bool, str, str]:
        (location, currency), _rows = item
        return (currency == "", currency, location.casefold())

    grouped: dict[tuple[str, str], list[dict[str, object]]] = defaultdict(list)
    for entry in entries:
        grouped[(str(entry["region"]), str(entry["currency"] or ""))].append(entry)

    def _row_order(entry: dict[str, object]) -> tuple[str, str, float]:
        price = entry["price"]
        return (
            str(entry["commodity_name"] or ""),
            str(entry["delivery_label"] or ""),
            -(price if isinstance(price, (int, float)) else float("-inf")),
        )

    groups = []
    for (location, currency), rows_in_group in sorted(grouped.items(), key=_group_order):
        rows_in_group.sort(key=_row_order)
        groups.append(
            {
                "region": location,
                "currency": currency or None,
                "currency_unknown": not currency,
                "row_count": len(rows_in_group),
                "rows": rows_in_group[:limit],
            }
        )
    row_count = sum(len(group["rows"]) for group in groups)
    note = NOTE if target_currency is None else f"{NOTE} {CONVERTED_NOTE}"
    return {
        "commodity": commodity,
        "region": region,
        "kind": wanted_kind,
        "limit": limit,
        "convert_to": target_currency,
        "fx": fx_payload,
        "row_count": row_count,
        "groups": groups,
        "note": note,
    }
