"""add alert rule notification_channels_json column

Revision ID: 0023
Revises: 0022
Create Date: 2026-11-28

Restores ``alert_rules.notification_channels_json`` (nullable JSONB).

Why: an old ingestion process still runs against production from
Adam's old work computer (which he can no longer reach), and it
selects this column on every run. The column was dropped from the
current model at some point before Cycle 7 — it appears in no
surviving code, in either repo — so every one of those runs fails
with ``column alert_rules.notification_channels_json does not exist``
(Hensall 309 / Andersons 310 consecutive failures as of 2026-11-28
morning, 0% parse). Prices still land (they commit before the alert
check), but the runs are marked failed and the sources show broken
forever.

Decision (Adam, 2026-11-28): add the column back rather than cut
the old process off or leave the noise. Nullable, so existing rules
are unaffected: NULL means "no channels configured", the same
convention as the sibling ``delivery_months_json`` column. The exact
old type is unrecoverable (no surviving code references the column);
JSONB matches the sibling column and the ``_json`` naming in this
table. No backfill — old rows keep NULL, and the current alert
evaluator does not read this column.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

# JSONB on Postgres; plain JSON elsewhere. SQLite's compiler has no
# visit_JSONB, and the migration tests run against a real SQLite DB,
# so the variant keeps the migration portable. The model declares
# JSONB (production runs Postgres).
_NOTIFICATION_CHANNELS_TYPE = sa.JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.add_column(
        "alert_rules",
        sa.Column("notification_channels_json", _NOTIFICATION_CHANNELS_TYPE, nullable=True),
    )


def downgrade() -> None:
    op.drop_column("alert_rules", "notification_channels_json")
