"""Backfill locations town/coords for radius search.

Run after migration 0027, then on a schedule (e.g. after ingestion)
to resolve newly-seen board locations:

    python -m app.jobs.backfill_location_coords --dry-run
    python -m app.jobs.backfill_location_coords --apply --limit 500

Order per location: exact facility registry
(app.services.facility_addresses, precision=exact) -> proven town
override -> Nominatim town geocode (precision=town_centre, cached on
the row, 1 req/s). Rows already town_centre are rescanned so a new
registry entry upgrades them to exact. Aggregate names are marked
unresolvable. Country
bias: region text containing a province/state hint, else CA+US.
Failed lookups stay ``failed`` and are retried next run only with
``--retry-failed`` (avoids hammering Nominatim for bad names).

County (Dec 29, migration 0033): rows with coordinates but no
county are reverse-geocoded (1 req/s, cached on the row) in the
same run, exact facilities included; forward geocodes capture
county from address details directly. --counties-only runs just
that pass. Single-tier cities stay null honestly.

Queue order matters (2026-12-22 audit): pending rows with NO
coordinates are scanned first, town-centre upgrades second. The old
unordered query let ~995 town-centre rescans consume the whole limit
and starve the 468 pending rows run after run.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from sqlalchemy import case, or_, select
from sqlalchemy.orm import Session

from app.db.session import get_sessionmaker
from app.models.company import Company
from app.models.location import Location
from app.services.facility_addresses import match_facility
from app.services.location_geocoding import (
    UNRESOLVABLE,
    board_province_hint,
    is_aggregate_name,
    NominatimGeocoder,
    company_state_hint,
    country_for_state,
    parse_town_candidate,
    parse_town_state,
    resolve_override,
)

_CA_HINTS = ("ontario", "quebec", "manitoba", "saskatchewan", "alberta", "canada", " on", " qc", " mb", " sk", " ab")
_US_HINTS = ("iowa", "indiana", "illinois", "ohio", "minnesota", "wisconsin", "nebraska", "kansas", "missouri", "michigan", "usa", "united states")


def country_hint(region: str | None) -> str | None:
    text = f" {(region or '').casefold()} "
    if any(h in text for h in _CA_HINTS):
        return "CA"
    if any(h in text for h in _US_HINTS):
        return "US"
    return None


def backfill(db: Session, *, apply: bool, limit: int, retry_failed: bool,
             geocoder: NominatimGeocoder | None = None,
             counties_only: bool = False) -> dict[str, int]:
    # Failed and unresolvable rows are rescanned too (a registry
    # entry added after a row was marked unresolvable must still
    # upgrade it to exact — South Essex/Ganaraska/Beach sat pending).
    # A company state hint (Dec 25) or a new suffix strip may also
    # resolve what failed before. Order
    # below keeps never-tried pending first so retries cannot starve
    # them; --retry-failed kept for CLI compatibility.
    statuses = ["pending", "failed", "unresolvable"]
    rows = db.execute(
        select(Location)
        .where(
            Location.coordinate_precision != "exact",
            or_(
                Location.latitude.is_(None) & Location.geocode_status.in_(statuses),
                # Rescan town-centre rows: a registry match upgrades to exact.
                Location.coordinate_precision == "town_centre",
            ),
        )
        # Pending (no coordinates at all) first — they are excluded
        # from radius search entirely. Town-centre upgrades second.
        .order_by(
            case(
                (Location.latitude.is_(None) & (Location.geocode_status == "pending"), 0),
                (Location.latitude.is_(None), 1),
                else_=2,
            ),
            Location.name,
        )
        .limit(limit)
    ).scalars().all()
    geocoder = geocoder or NominatimGeocoder()
    stats = {"scanned": len(rows), "exact": 0, "override": 0, "nominatim": 0,
             "unresolvable": 0, "failed": 0, "county": 0}
    if counties_only:
        rows = []
    else:
        stats["county"] = _backfill_counties(db, apply=apply, limit=limit,
                                             geocoder=geocoder)
    company_names: dict = {}
    for row in rows:
        if row.company_id and row.company_id not in company_names:
            company_names[row.company_id] = db.execute(
                select(Company.name).where(Company.id == row.company_id)
            ).scalar_one_or_none()
        facility = match_facility(row.name, company_name=company_names.get(row.company_id),
                                  town=row.town, region=row.region)
        if facility is not None:
            lat, lng = facility.latitude, facility.longitude
            if (lat is None or lng is None) and facility.street_address:
                place = geocoder.geocode_address(
                    facility.street_address, facility.city,
                    state_province=facility.state_province, country=facility.country)
                if place is not None:
                    lat, lng = place.latitude, place.longitude
            if lat is not None and lng is not None:
                stats["exact"] += 1
                if apply:
                    row.street_address, row.city = facility.street_address, facility.city
                    row.address_source = facility.address_source
                    row.address_verified_at = datetime.now(timezone.utc)
                    row.town, row.state_province, row.country = (
                        facility.city, facility.state_province, facility.country)
                    row.latitude, row.longitude = lat, lng
                    if row.county is None:
                        row.county = geocoder.reverse_county(lat, lng)
                    row.coordinate_precision = "exact"
                    row.geocode_status, row.geocode_source = "resolved", "facility_registry"
                    row.geocoded_at = datetime.now(timezone.utc)
                continue
        if row.latitude is not None:
            continue  # town-centre fallback already; no exact match yet
        if (is_aggregate_name(row.name, company_names.get(row.company_id))
                or parse_town_candidate(row.name) is None):
            stats["unresolvable"] += 1
            if apply:
                row.geocode_status = "unresolvable"
            continue
        place = resolve_override(row.name)
        if place is not None:
            stats["override"] += 1
        else:
            town_name, state = parse_town_state(row.name)
            # Company + town: the company is known for each bid and
            # single-state companies prove the state the board name
            # omitted ("ABILENE" + Producer Ag -> Abilene, KS).
            state = (state or company_state_hint(
                company_names.get(row.company_id), town_name)
                or board_province_hint(row.name))
            place = geocoder.geocode(
                town_name,
                country=country_hint(row.region) or country_for_state(state),
                state_province=state,
            )
            stats["nominatim" if place else "failed"] += 1
        if apply:
            if place is None:
                row.geocode_status = "failed"
            else:
                row.town, row.state_province, row.country = place.town, place.state_province, place.country
                row.county = place.county or geocoder.reverse_county(
                    place.latitude, place.longitude)
                row.latitude, row.longitude = place.latitude, place.longitude
                row.coordinate_precision = "town_centre"
                row.geocode_status, row.geocode_source = "resolved", place.source
                row.geocoded_at = datetime.now(timezone.utc)
    if apply:
        db.commit()
    return stats


def _backfill_counties(db: Session, *, apply: bool, limit: int,
                       geocoder: NominatimGeocoder) -> int:
    """Reverse-geocode county for rows that already have coords.

    Covers exact + town-centre + override rows alike (the main scan
    skips exact rows). ~1,600 resolved rows at 1 req/s is ~30 min
    one-time; run --limit in batches. Null result (single-tier
    city) leaves county null and will retry next run — acceptable
    at this scale, noted in docs/location-county.md.
    """
    rows = db.execute(
        select(Location)
        .where(Location.county.is_(None),
               Location.latitude.is_not(None),
               Location.longitude.is_not(None))
        .order_by(Location.name)
        .limit(limit)
    ).scalars().all()
    filled = 0
    for row in rows:
        county = geocoder.reverse_county(float(row.latitude), float(row.longitude))
        if county:
            filled += 1
            if apply:
                row.county = county
    if apply:
        db.commit()
    return filled


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write changes (default dry-run)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--retry-failed", action="store_true")
    parser.add_argument("--counties-only", action="store_true",
                        help="only reverse-geocode missing counties")
    args = parser.parse_args()
    db = get_sessionmaker()()
    try:
        stats = backfill(db, apply=args.apply and not args.dry_run,
                         limit=args.limit, retry_failed=args.retry_failed,
                         counties_only=args.counties_only)
        print(stats)
    finally:
        db.close()


if __name__ == "__main__":
    main()
