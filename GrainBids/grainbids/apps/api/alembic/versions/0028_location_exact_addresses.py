"""exact facility addresses + coordinate precision

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-16

Adam correction: distances to the exact elevator/processor/export
terminal, not town centre. coordinate_precision records honestly
what latitude/longitude point at: 'exact' (proven facility address
from app.services.facility_addresses), 'town_centre' (0027 town
geocode fallback), or 'pending'. Existing resolved rows backfill to
town_centre; the backfill job upgrades registry matches to exact.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("locations", sa.Column("street_address", sa.String(length=200), nullable=True))
    op.add_column("locations", sa.Column("city", sa.String(length=120), nullable=True))
    op.add_column("locations", sa.Column("address_source", sa.String(length=200), nullable=True))
    op.add_column("locations", sa.Column("address_verified_at", sa.DateTime(timezone=True), nullable=True))
    # exact | town_centre | pending
    op.add_column(
        "locations",
        sa.Column("coordinate_precision", sa.String(length=20), nullable=False, server_default="pending"),
    )
    op.execute(
        "UPDATE locations SET coordinate_precision = 'town_centre' "
        "WHERE geocode_status = 'resolved' AND latitude IS NOT NULL AND longitude IS NOT NULL"
    )
    op.create_index("ix_locations_coordinate_precision", "locations", ["coordinate_precision"])


def downgrade() -> None:
    op.drop_index("ix_locations_coordinate_precision", table_name="locations")
    for col in ("coordinate_precision", "address_verified_at", "address_source", "city", "street_address"):
        op.drop_column("locations", col)
