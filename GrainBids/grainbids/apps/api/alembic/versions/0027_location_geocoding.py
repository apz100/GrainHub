"""location geocoding fields for radius search

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-16

locations.latitude/longitude existed but were never populated, so
radius search could only use ~50 hardcoded web towns (Ottawa
100 km showed 3 December bids). Add the resolved place + geocode
provenance/status so each board location is geocoded once and
cached on the row; radius search filters on coordinates.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("locations", sa.Column("town", sa.String(length=120), nullable=True))
    op.add_column("locations", sa.Column("state_province", sa.String(length=80), nullable=True))
    op.add_column("locations", sa.Column("country", sa.String(length=2), nullable=True))
    # pending | resolved | unresolvable | failed
    op.add_column(
        "locations",
        sa.Column("geocode_status", sa.String(length=20), nullable=False, server_default="pending"),
    )
    op.add_column("locations", sa.Column("geocode_source", sa.String(length=30), nullable=True))
    op.add_column("locations", sa.Column("geocoded_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_locations_lat_lng", "locations", ["latitude", "longitude"])


def downgrade() -> None:
    op.drop_index("ix_locations_lat_lng", table_name="locations")
    for col in ("geocoded_at", "geocode_source", "geocode_status", "country", "state_province", "town"):
        op.drop_column("locations", col)
