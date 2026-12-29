"""county name on locations + registration capture

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-29

Adam Dec 29: collect the county name of every location (Ontario
regions Eastern/Central/Southwestern and U.S. county grouping both
need it). County comes from the same OSM/Nominatim address details
already fetched for town/coords — forward geocode captures it, and
the backfill job reverse-geocodes existing coordinates (exact
facility or town centre) at 1 req/s, cached on the row. Nullable:
single-tier cities and aggregate rows honestly have no county;
never guessed.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("locations", sa.Column("county", sa.String(length=120), nullable=True))
    op.create_index("ix_locations_county", "locations", ["county"])
    # Registration capture (Adam Dec 29): town or county (at least
    # one required at signup) on
    # newsletter signup + website account, for regional curation
    # (Eastern/Central/Southwestern Ontario, U.S. counties).
    op.add_column("newsletter_subscribers", sa.Column("county", sa.String(length=120), nullable=True))
    op.add_column("users", sa.Column("county", sa.String(length=120), nullable=True))
    op.add_column("users", sa.Column("town", sa.String(length=120), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "town")
    op.drop_column("users", "county")
    op.drop_column("newsletter_subscribers", "county")
    op.drop_index("ix_locations_county", table_name="locations")
    op.drop_column("locations", "county")
