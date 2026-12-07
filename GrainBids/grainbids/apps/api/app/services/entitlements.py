"""Paywall entitlements: one flag per silo, plus bundle.

Source of truth is the ``subscriptions`` row for the org. A bundle
grants its silos (plan decision #15, combos/bundles): the effective
silos are the stored flags union the bundle's silos, so neither
write path can silently lose access.

Access rule (``subscription_is_live``): only ``trialing`` inside
its trial window and ``active`` inside its billing period grant
access. ``past_due`` / ``canceled`` / ``none`` grant nothing, and
an org with no subscription row is Free. A trial that has ended
never silently becomes a paid subscription — the flags simply
stop granting.

``require_silo`` is the FastAPI dependency the gated routes use;
it returns the RequestContext on success and raises 402
(Payment Required) otherwise, with a message that points at the
pricing page. 402 — not 403 — because the caller is authenticated
(or anonymous-free) but has not paid for this feature.
"""

from __future__ import annotations

from datetime import datetime, timezone
import uuid

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.request_context import RequestContext, get_request_context
from app.db.session import get_db
from app.models.subscription import Subscription

SILOS = ("pro", "research", "advisor", "ops")

SILO_LABELS = {
    "pro": "Price Finder Pro",
    "research": "Research Pro",
    "advisor": "Advisor",
    "ops": "Elevator Ops",
}

# Bundle -> silos it grants (plan decision #15, 20% off CAD).
BUNDLE_SILOS: dict[str, tuple[str, ...]] = {
    "grower": ("pro", "research"),
    "advisor": ("advisor", "research", "pro"),
    "elevator": ("ops", "pro"),
    "complete": ("pro", "research", "advisor", "ops"),
}

LIVE_STATUSES = {"trialing", "active"}


def subscription_is_live(subscription: Subscription | None, now: datetime | None = None) -> bool:
    """True only while the subscription is in a paying window."""
    if subscription is None:
        return False
    if subscription.status not in LIVE_STATUSES:
        return False
    now = now or datetime.now(timezone.utc)
    if subscription.status == "trialing" and subscription.trial_ends_at is not None:
        trial_end = subscription.trial_ends_at
        if trial_end.tzinfo is None:
            trial_end = trial_end.replace(tzinfo=timezone.utc)
        if trial_end < now:
            return False
    if subscription.status == "active" and subscription.current_period_end is not None:
        period_end = subscription.current_period_end
        if period_end.tzinfo is None:
            period_end = period_end.replace(tzinfo=timezone.utc)
        if period_end < now:
            return False
    return True


def effective_silos(subscription: Subscription | None, now: datetime | None = None) -> set[str]:
    """Silos the org can use right now. Empty when not live."""
    if not subscription_is_live(subscription, now=now):
        return set()
    granted = {
        silo for silo in SILOS if bool(getattr(subscription, silo, False))
    }
    if subscription.bundle:
        granted.update(BUNDLE_SILOS.get(subscription.bundle.strip().lower(), ()))
    return granted


def get_subscription(db: Session, org_id: uuid.UUID) -> Subscription | None:
    """The org's subscription row, or None (Free)."""
    row = db.execute(
        select(Subscription).where(Subscription.org_id == org_id)
    ).scalar_one_or_none()
    # Defensive: a misconfigured session (test fakes) can return a
    # non-Subscription row; treat anything else as "no subscription".
    return row if isinstance(row, Subscription) else None


def has_silo(db: Session, org_id: uuid.UUID, silo: str) -> bool:
    """True when the org may use ``silo`` right now."""
    if silo not in SILOS:
        return False
    return silo in effective_silos(get_subscription(db, org_id))


def require_silo(silo: str):
    """FastAPI dependency: 402 unless the org has ``silo``.

    Returns the RequestContext so gated handlers keep the same
    signature they have today (``context: RequestContext =
    Depends(require_silo("pro"))``).
    """

    def _require(
        context: RequestContext = Depends(get_request_context),
        db: Session = Depends(get_db),
    ) -> RequestContext:
        if not has_silo(db, context.org_id, silo):
            label = SILO_LABELS.get(silo, silo)
            raise HTTPException(
                status_code=402,
                detail=f"This feature needs {label} — see /pricing",
            )
        return context

    return _require
