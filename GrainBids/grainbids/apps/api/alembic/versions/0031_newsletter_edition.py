"""newsletter subscriber explicit edition override

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-27

Edition was inferred from postal/ZIP -> location -> coordinates with
a Canada default; a U.S. subscriber with none of those on file would
silently get the Canada edition. An explicit nullable edition
('ca'/'us') wins over inference when set.
"""
from alembic import op
import sqlalchemy as sa

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.add_column("newsletter_subscribers", sa.Column("edition", sa.String(length=2), nullable=True))

def downgrade() -> None:
    op.drop_column("newsletter_subscribers", "edition")
