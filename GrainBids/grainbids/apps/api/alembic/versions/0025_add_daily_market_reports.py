"""add daily market reports table

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-04

Stores one generated daily market report per org per day
(issue_key ``daily-YYYY-MM-DD``): the report text/html plus a
JSON payload with the structured sections (futures, regional
prices, best bids, USDA research), the day's newsletter draft
and the staged social-post drafts. Content only — no delivery
rows are created here and nothing is sent.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "daily_market_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("issue_key", sa.String(length=20), nullable=False),
        sa.Column("report_date", sa.Date(), nullable=False),
        sa.Column("subject", sa.String(length=250), nullable=False),
        sa.Column("text", sa.Text(), nullable=False, server_default=""),
        sa.Column("html", sa.Text(), nullable=False, server_default=""),
        sa.Column("payload", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("org_id", "issue_key", name="uq_daily_market_reports_org_issue"),
    )
    op.create_index(
        "ix_daily_market_reports_org_date",
        "daily_market_reports",
        ["org_id", "report_date"],
    )


def downgrade() -> None:
    op.drop_index("ix_daily_market_reports_org_date", table_name="daily_market_reports")
    op.drop_table("daily_market_reports")
