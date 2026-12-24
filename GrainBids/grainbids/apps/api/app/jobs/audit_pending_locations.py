"""Read-only audit of location indexing (exact / town-centre / pending).

    python -m app.jobs.audit_pending_locations
    python -m app.jobs.audit_pending_locations --examples 20 --json

Writes nothing. Prints totals that reconcile to the locations table,
per-reason counts for every pending row (see
app.services.facility_audit), and examples per reason so the
classification can be spot-checked. Aggregate query only — output is
small, so this is safe against the Supabase egress budget.
"""

from __future__ import annotations

import argparse
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_sessionmaker
from app.models.company import Company
from app.models.location import Location
from app.services.facility_addresses import FACILITY_ADDRESSES, validate_registry
from app.services.facility_audit import audit_locations


def run_audit(db: Session, *, examples: int = 10) -> dict:
    rows = db.execute(
        select(Location, Company.name)
        .outerjoin(Company, Company.id == Location.company_id)
        .order_by(Location.name)
    ).all()
    summary = audit_locations(
        [{
            "name": loc.name,
            "company_name": company_name,
            "region": loc.region,
            "town": loc.town,
            "coordinate_precision": loc.coordinate_precision,
            "geocode_status": loc.geocode_status,
            "latitude": loc.latitude,
        } for loc, company_name in rows],
        examples_per_reason=examples,
    )
    summary["registry_entries"] = len(FACILITY_ADDRESSES)
    summary["registry_problems"] = validate_registry()
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--examples", type=int, default=10)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    db = get_sessionmaker()()
    try:
        summary = run_audit(db, examples=args.examples)
    finally:
        db.close()
    if args.json:
        print(json.dumps(summary, indent=2, default=str))
        return
    print(f"Locations: {summary['total_locations']}")
    print(f"By precision: {summary['by_precision']}")
    print(f"Registry: {summary['registry_entries']} proven entries, "
          f"{len(summary['registry_problems'])} problems")
    for problem in summary["registry_problems"]:
        print(f"  REGISTRY: {problem}")
    print("By reason:")
    for reason, count in summary["by_reason"].items():
        print(f"  {count:>5}  {reason}")
        for ex in summary["examples"].get(reason, []):
            company = f"{ex['company_name']} – " if ex["company_name"] else ""
            print(f"         e.g. {company}{ex['name']}: {ex['detail']}")


if __name__ == "__main__":
    main()
