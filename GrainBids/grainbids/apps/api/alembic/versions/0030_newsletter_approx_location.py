"""newsletter subscriber approximate location

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.add_column("newsletter_subscribers", sa.Column("location_label", sa.String(length=160), nullable=True))
    op.add_column("newsletter_subscribers", sa.Column("postal_code", sa.String(length=20), nullable=True))
    op.add_column("newsletter_subscribers", sa.Column("latitude", sa.Numeric(9, 6), nullable=True))
    op.add_column("newsletter_subscribers", sa.Column("longitude", sa.Numeric(9, 6), nullable=True))
    op.add_column("newsletter_subscribers", sa.Column("radius_km", sa.Integer(), nullable=False, server_default="100"))

def downgrade() -> None:
    for col in ("radius_km", "longitude", "latitude", "postal_code", "location_label"):
        op.drop_column("newsletter_subscribers", col)
