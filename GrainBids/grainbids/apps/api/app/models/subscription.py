"""Per-organization subscription (paywall entitlements).

One row per org. The four silo flags are the source of truth for
what the org can use; ``bundle`` records which bundle granted them
(``grower`` / ``advisor`` / ``elevator`` / ``complete`` / None).
A bundle grants its silos even if the flags were written before the
bundle was recorded — ``effective_silos`` in
``app.services.entitlements`` unions both, so neither write path can
silently lose access.
"""

from __future__ import annotations

import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, unique=True, index=True
    )

    # One flag per silo (plan §3 step 2).
    pro: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    research: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    advisor: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ops: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Which bundle granted the flags, if any. None = flags were set
    # another way (trial, manual grant, standalone legacy).
    bundle: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # Alerts $50/mo real-time upgrade (add-on to any bundle).
    alerts_addon: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # none | trialing | active | past_due | canceled. Only trialing
    # (inside its trial) and active (inside its period) grant access.
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="none")
    trial_ends_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    current_period_end: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    stripe_customer_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
