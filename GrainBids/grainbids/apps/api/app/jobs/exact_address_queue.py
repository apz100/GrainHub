"""Read-only exact-address upgrade queue export.

Prints JSON for likely real locations that lack exact facility
coordinates, grouped by company/source. Writes nothing.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.db.session import get_sessionmaker
from app.models.company import Company
from app.models.location import Location
from app.models.normalized_price import NormalizedPrice
from app.models.price_snapshot import PriceSnapshot
from app.services.facility_audit import classify_location

EASTERN_CANADA = {"ON", "QC", "NB", "NS", "PE", "NL"}
WESTERN_CORN_BELT = {"IA", "MN", "MO", "WI"}


def priority(state: str | None, country: str | None) -> str:
    if state in EASTERN_CANADA:
        return "eastern_canada"
    if state in WESTERN_CORN_BELT:
        return "western_corn_belt"
    return "other"


def main() -> None:
    db = get_sessionmaker()()
    try:
        locations = db.execute(
            select(Location, Company.name)
            .outerjoin(Company, Company.id == Location.company_id)
            .order_by(Location.name)
        ).all()
        stats = {}
        recent_snapshots = db.execute(
            select(PriceSnapshot.id, PriceSnapshot.captured_at).where(
                PriceSnapshot.captured_at >= datetime.now(timezone.utc) - timedelta(days=21)
            )
        ).all()
        captured_by_snapshot = {sid: captured for sid, captured in recent_snapshots}
        rows = db.execute(
            select(
                NormalizedPrice.location_id,
                NormalizedPrice.snapshot_id,
                func.count(NormalizedPrice.id),
                func.array_agg(func.distinct(NormalizedPrice.source_name)),
            )
            .where(
                NormalizedPrice.location_id.is_not(None),
                NormalizedPrice.snapshot_id.in_(list(captured_by_snapshot)),
            )
            .group_by(NormalizedPrice.location_id, NormalizedPrice.snapshot_id)
        ).all() if captured_by_snapshot else []
        for location_id, snapshot_id, count, sources in rows:
            stat = stats.setdefault(location_id, {
                "latest_captured_at": None,
                "price_rows": 0,
                "source_names": set(),
            })
            captured = captured_by_snapshot[snapshot_id]
            if stat["latest_captured_at"] is None or captured > stat["latest_captured_at"]:
                stat["latest_captured_at"] = captured
            stat["price_rows"] += count
            stat["source_names"].update(s for s in (sources or []) if s)
        for stat in stats.values():
            stat["source_names"] = sorted(stat["source_names"])

        queue = []
        reasons = Counter()
        for loc, company_name in locations:
            audit = classify_location(
                loc.name,
                company_name=company_name,
                region=loc.region,
                town=loc.town,
                coordinate_precision=loc.coordinate_precision,
                geocode_status=loc.geocode_status,
                has_coordinates=loc.latitude is not None,
            )
            reasons[audit.reason] += 1
            if audit.reason in {"exact_done", "aggregate_not_a_place"}:
                continue
            stat = stats.get(loc.id, {})
            sources = stat.get("source_names", [])
            display_company = company_name or (sources[0] if sources else None)
            queue.append({
                "id": str(loc.id),
                "name": loc.name,
                "company_name": company_name,
                "source_names": sources,
                "display_company": display_company,
                "company_known": bool(company_name),
                "source_known": bool(sources),
                "town": loc.town,
                "state_province": loc.state_province,
                "country": loc.country,
                "region": loc.region,
                "precision": loc.coordinate_precision,
                "geocode_status": loc.geocode_status,
                "latitude": float(loc.latitude) if loc.latitude is not None else None,
                "longitude": float(loc.longitude) if loc.longitude is not None else None,
                "reason": audit.reason,
                "priority": priority(loc.state_province, loc.country),
                "latest_captured_at": stat.get("latest_captured_at").isoformat() if stat.get("latest_captured_at") else None,
                "price_rows": stat.get("price_rows", 0),
            })

        groups = defaultdict(list)
        for row in queue:
            groups[row["display_company"] or "UNKNOWN"].append(row)
        group_summary = []
        for company, items in groups.items():
            latest = max((i["latest_captured_at"] or "" for i in items), default="")
            group_summary.append({
                "company": company,
                "count": len(items),
                "company_known": sum(i["company_known"] for i in items),
                "source_known": sum(i["source_known"] for i in items),
                "eastern_canada": sum(i["priority"] == "eastern_canada" for i in items),
                "western_corn_belt": sum(i["priority"] == "western_corn_belt" for i in items),
                "current_14d": sum(
                    bool(i["latest_captured_at"]) and
                    datetime.fromisoformat(i["latest_captured_at"]) >= datetime.now(timezone.utc) - timedelta(days=14)
                    for i in items
                ),
                "latest_captured_at": latest or None,
                "reasons": dict(Counter(i["reason"] for i in items)),
            })
        group_summary.sort(key=lambda g: (-g["count"], -(g["eastern_canada"] + g["western_corn_belt"]), g["company"].casefold()))
        order = {g["company"]: n for n, g in enumerate(group_summary)}
        queue.sort(key=lambda r: (order[r["display_company"] or "UNKNOWN"], r["priority"], r["name"].casefold()))

        print(json.dumps({
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "total_locations": len(locations),
            "by_reason": dict(reasons),
            "queue_count": len(queue),
            "company_known": sum(r["company_known"] for r in queue),
            "company_unknown": sum(not r["company_known"] for r in queue),
            "source_known": sum(r["source_known"] for r in queue),
            "source_unknown": sum(not r["source_known"] for r in queue),
            "display_company_unknown": sum(not r["display_company"] for r in queue),
            "priority_counts": dict(Counter(r["priority"] for r in queue)),
            "groups": group_summary,
            "rows": queue,
        }, default=str))
    finally:
        db.close()


if __name__ == "__main__":
    main()
