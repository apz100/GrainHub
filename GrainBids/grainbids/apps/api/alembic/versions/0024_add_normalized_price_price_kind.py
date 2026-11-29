"""add normalized_prices.price_kind column

Revision ID: 0024
Revises: 0023
Create Date: 2026-11-29

Adds ``normalized_prices.price_kind`` (VARCHAR(30), NOT NULL,
server default ``'cash_bid'``).

Why: the Quebec + Prairies batch (2026-11-29) adds the first
sources that are NOT per-elevator cash-bid boards — PDQ regional
averages and the GrainWiz Quebec average (``regional_average``),
and Johnston's Grain brokered trade prints (``trade``). None of
those carries a basis or a futures month, and the ingestion
completeness gate (``app.services.upload_csv._check_completeness``)
rejects rows missing either. The honest fix is to record what a
row IS, and relax the gate for non-bid kinds, rather than invent
a basis or a futures month for a price that has neither.

Kinds (see ``app.models.normalized_price.PRICE_KINDS``):
- ``cash_bid`` — a standing per-elevator cash bid (the default;
  every row stored before this migration). Basis + futures month
  + both cash prices required, as before.
- ``regional_average`` — a published regional/provincial average
  (PDQ 10-region averages, GrainWiz Quebec average). A price for
  a region, not a bid at a place.
- ``trade`` — a completed brokered trade (Johnston's Daily
  Trades). A price something actually sold for, not a standing
  offer.

No backfill — every existing row is a cash bid, so the server
default is the backfill. The user-visible price lists
(``_build_quality_filters`` in ``app.api.routes.normalized_prices``)
still require basis + futures month, so regional-average and
trade rows are stored and pollable but do NOT appear in best-bids
or the price finder until a regional view is built for them —
an average must never rank as a bid you can sell to. That
surfacing work is a follow-up, not this migration.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "normalized_prices",
        sa.Column(
            "price_kind",
            sa.String(30),
            nullable=False,
            server_default="cash_bid",
        ),
    )


def downgrade() -> None:
    op.drop_column("normalized_prices", "price_kind")
