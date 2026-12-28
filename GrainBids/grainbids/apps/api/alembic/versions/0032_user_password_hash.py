"""self-hosted password auth: users.password_hash

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-28

Supabase Auth quota-blocked until Jan 17, 2027; Adam declined
spend. Email+password accounts live in the existing users table.
Nullable: Supabase-provisioned rows keep working unchanged.
"""
from alembic import op
import sqlalchemy as sa

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.String(length=512), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "password_hash")
