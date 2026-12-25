"""Ops-only: list every location still missing coordinates, grouped by company."""

from collections import Counter

from sqlalchemy import select

from app.db.session import get_sessionmaker
from app.models.company import Company
from app.models.location import Location


def main() -> None:
    db = get_sessionmaker()()
    try:
        rows = db.execute(
            select(Location, Company.name)
            .outerjoin(Company, Company.id == Location.company_id)
            .where(Location.latitude.is_(None))
            .order_by(Company.name, Location.name)
        ).all()
    finally:
        db.close()
    counts = Counter(company or "(no company)" for _, company in rows)
    print(f"PENDING_TOTAL {len(rows)}")
    for company, count in counts.most_common():
        print(f"PENDING_COMPANY\t{count}\t{company}")
    for loc, company in rows:
        print(
            "PENDING_ROW\t"
            f"{company or ''}\t{loc.name}\t{loc.region or ''}\t"
            f"{loc.town or ''}\t{loc.state_province or ''}\t{loc.country or ''}\t"
            f"{loc.coordinate_precision}\t{loc.geocode_status}"
        )


if __name__ == "__main__":
    main()
