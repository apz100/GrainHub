"""add subscriptions table (paywall entitlements)

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-06

One row per org: one flag per silo (pro / research / advisor /
ops), the bundle that granted them, the Alerts add-on, trial /
period dates, and the Stripe customer / subscription ids. No
rows are seeded — an org with no row is Free.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pro", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("research", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("advisor", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("ops", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("bundle", sa.String(length=50), nullable=True),
        sa.Column("alerts_addon", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="none"),
        sa.Column("trial_ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("stripe_customer_id", sa.String(length=128), nullable=True),
        sa.Column("stripe_subscription_id", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("org_id"),
    )
    op.create_index("ix_subscriptions_org_id", "subscriptions", ["org_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_subscriptions_org_id", table_name="subscriptions")
    op.drop_table("subscriptions")
