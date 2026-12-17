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
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.session import get_sessionmaker
from app.models.company import Company
from app.models.location import Location
from app.services.facility_addresses import match_facility
from app.services.location_geocoding import (
    UNRESOLVABLE,
    NominatimGeocoder,
    parse_town_candidate,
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
             geocoder: NominatimGeocoder | None = None) -> dict[str, int]:
    statuses = ["pending"] + (["failed"] if retry_failed else [])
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
        .limit(limit)
    ).scalars().all()
    geocoder = geocoder or NominatimGeocoder()
    stats = {"scanned": len(rows), "exact": 0, "override": 0, "nominatim": 0,
             "unresolvable": 0, "failed": 0}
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
                    row.coordinate_precision = "exact"
                    row.geocode_status, row.geocode_source = "resolved", "facility_registry"
                    row.geocoded_at = datetime.now(timezone.utc)
                continue
        if row.latitude is not None:
            continue  # town-centre fallback already; no exact match yet
        if row.name.casefold() in UNRESOLVABLE or parse_town_candidate(row.name) is None:
            stats["unresolvable"] += 1
            if apply:
                row.geocode_status = "unresolvable"
            continue
        place = resolve_override(row.name)
        if place is not None:
            stats["override"] += 1
        else:
            place = geocoder.geocode(parse_town_candidate(row.name), country=country_hint(row.region))
            stats["nominatim" if place else "failed"] += 1
        if apply:
            if place is None:
                row.geocode_status = "failed"
            else:
                row.town, row.state_province, row.country = place.town, place.state_province, place.country
                row.latitude, row.longitude = place.latitude, place.longitude
                row.coordinate_precision = "town_centre"
                row.geocode_status, row.geocode_source = "resolved", place.source
                row.geocoded_at = datetime.now(timezone.utc)
    if apply:
        db.commit()
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write changes (default dry-run)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--retry-failed", action="store_true")
    args = parser.parse_args()
    db = get_sessionmaker()()
    try:
        stats = backfill(db, apply=args.apply and not args.dry_run,
                         limit=args.limit, retry_failed=args.retry_failed)
        print(stats)
    finally:
        db.close()


if __name__ == "__main__":
    main()
