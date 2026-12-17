"""Coverage: exact facility vs town-centre fallback vs pending.

With DATABASE_URL set (production pool), counts locations rows by
coordinate_precision. Without DB access, simulates the live pool
from code: registry exact entries, proven town overrides
(town_centre), and terminal-geofence entries that stay fallback.
Basis is always printed -- never present simulation as live counts.

    python scripts/report-location-address-coverage.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def db_counts() -> dict[str, int] | None:
    if not os.environ.get("DATABASE_URL"):
        return None
    from sqlalchemy import func, select

    from app.db.session import get_sessionmaker
    from app.models.location import Location

    db = get_sessionmaker()()
    try:
        rows = db.execute(
            select(Location.coordinate_precision, func.count()).group_by(
                Location.coordinate_precision)
        ).all()
        return {k or "pending": int(v) for k, v in rows}
    finally:
        db.close()


def simulated_counts() -> dict[str, int]:
    from app.services.facility_addresses import FACILITY_ADDRESSES
    from app.services.location_geocoding import LOCATION_OVERRIDES

    return {"exact_registry_entries": len(FACILITY_ADDRESSES),
            "town_centre_overrides": len(LOCATION_OVERRIDES)}


if __name__ == "__main__":
    live = db_counts()
    if live is not None:
        total = sum(live.values())
        print(f"basis: live locations table ({total} rows)")
        for key in ("exact", "town_centre", "pending"):
            n = live.get(key, 0)
            print(f"{key}: {n} ({n / total:.1%})" if total else f"{key}: 0")
    else:
        sim = simulated_counts()
        print("basis: SIMULATION (no DATABASE_URL) -- code registry/overrides, "
              "not live location rows; run with DATABASE_URL for live counts")
        print(f"exact: {sim['exact_registry_entries']} proven facility registry entries "
              f"(of 39 terminal-geofence terminals; approx/conflicting stay fallback)")
        print(f"town_centre: {sim['town_centre_overrides']} proven town overrides "
              f"+ Nominatim-resolved board towns (live count needs DB)")
        print("pending: live count needs DB")
