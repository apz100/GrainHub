"""Stripe billing for the combos/bundles model (plan decision #15).

Catalog (CAD; BidsPro founding price, other bundles 20% off separate annual total):
- grower    Pro + Research        $249.99/yr | $29.99/mo founding, BUYABLE NOW, 14-day trial
- advisor   Advisor + Research + Pro  $1,499.99/yr | $149.99/mo  coming soon (rules-based plan built; checkout not open)
- elevator  Ops + Pro             $799.99/yr | $79.99/mo    coming soon (contracts/tickets built; e-signing not wired)
- complete  all four              $1,999.99/yr | $199.99/mo   coming soon (needs all four live)
- alerts add-on: $49.99/mo real-time upgrade on any bundle.

The catalog is data — it is served by GET /api/billing/catalog
and rendered by /pricing. Nothing here creates a Stripe product
or price: the price ids come from env (STRIPE_PRICE_*), which are
empty until Adam creates the Stripe account and the products.
With no secret key, every Stripe call raises StripeNotConfigured
and the billing routes answer 503 — no Stripe call is ever made
and no money can move.

Stripe's HTTP API is called with ``requests`` (already a
dependency) using Basic auth (secret key as the username). No
Stripe SDK is added.
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import logging
import uuid

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.subscription import Subscription
from app.services.entitlements import BUNDLE_SILOS

log = logging.getLogger(__name__)

STRIPE_API = "https://api.stripe.com/v1"

# Bundle catalog. Prices in CAD cents. trial_days is the free
# trial on Checkout; advisor bundle trial terms are not set yet. buyable=False means the
# bundle contains a silo that is not live yet — checkout refuses
# it and the pricing page shows it as coming soon only.
BUNDLES: dict[str, dict] = {
    "grower": {
        "key": "grower",
        "name": "BidsPro",
        "silos": ("pro", "research"),
        "annual_cents": 24999,
        "monthly_cents": 2999,
        "trial_days": 14,
        # Founding price (Adam, Dec 16): $29.99/month. Founding
        # buyers also get a 30-day trial; the standard
        # BidsPro trial stays 14 days. Length to confirm at merge.
        "founding_trial_days": 30,
        "buyable": True,
        "tagline": "Find the best bid, track basis, and sell with the market in front of you.",
        "includes": [
            "Every live cash bid — best bids by radius, basis and price history",
            "Research depth — WASDE, export sales, crop progress, news & analysis",
            "Watchlists, saved searches and the free Daily Briefing",
        ],
    },
    "elevator": {
        "key": "elevator",
        "name": "Elevator",
        "silos": ("ops", "pro"),
        "annual_cents": 79999,
        "monthly_cents": 7999,
        "trial_days": 14,
        "founding_trial_days": None,
        "buyable": False,
        "blocked_reason": "In build — opens for sale when it is ready. No checkout yet.",
        "tagline": "For elevators — contracts to settlements, with the live bid board beside it.",
        "includes": [
            "Contracts, scale tickets, delivery progress and grower portal",
        "E-signing and settlement payments are not included yet",
            "Every live cash bid — best bids by radius, basis and price history",
        ],
    },
    "advisor": {
        "key": "advisor",
        "name": "Advisor",
        "silos": ("advisor", "research", "pro"),
        "annual_cents": 149999,
        "monthly_cents": 14999,
        "trial_days": 0,
        "founding_trial_days": None,
        "buyable": False,
        "blocked_reason": "In build — opens for sale when it is ready. No checkout yet.",
        "tagline": "A marketing plan built on your numbers — breakeven, percent sold, storage and cash-flow needs.",
        "includes": [
            "Sell / scale-in / hold guidance with a tranche selling plan",
            "Everything in BidsPro",
            "Rules-based plan from your numbers and live bids — not a forecast",
        ],
    },
    "complete": {
        "key": "complete",
        "name": "Complete",
        "silos": ("pro", "research", "advisor", "ops"),
        "annual_cents": 199999,
        "monthly_cents": 19999,
        "trial_days": 14,
        "founding_trial_days": None,
        "buyable": False,
        "blocked_reason": "In build — opens when Advisor and Elevator are live. No checkout yet.",
        "tagline": "Everything GrainBids does, for businesses that market grain and run elevators.",
        "includes": [
            "Everything in BidsPro, Elevator and Advisor",
            "One subscription, one invoice",
        ],
    },
}

ALERTS_ADDON = {
    "key": "alerts",
    "name": "Alerts",
    "monthly_cents": 4999,
    "tagline": "Real-time price alerts as an add-on to any bundle.",
}

# Stripe subscription status -> our status. Only trialing/active
# grant access (see entitlements.subscription_is_live).
STATUS_MAP = {
    "trialing": "trialing",
    "active": "active",
    "past_due": "past_due",
    "canceled": "canceled",
    "unpaid": "canceled",
    "incomplete": "none",
    "incomplete_expired": "none",
    "paused": "canceled",
}


class StripeNotConfigured(Exception):
    """Stripe is not configured (no secret key / no price ids)."""


class StripeAPIError(Exception):
    """Stripe answered with an error or an unreachable API."""


def is_billing_configured(settings: Settings) -> bool:
    return bool(settings.stripe_secret_key)


def price_id_for(settings: Settings, bundle: str, interval: str) -> str:
    """The Stripe price id for a bundle/interval, or '' when unset."""
    attr = f"stripe_price_{bundle}_{interval}"
    return getattr(settings, attr, "") or ""


def alerts_price_id(settings: Settings) -> str:
    return settings.stripe_price_alerts_addon_monthly or ""


def catalog() -> dict:
    """Public catalog: bundles, the alerts add-on, currency."""
    return {
        "currency": "CAD",
        "bundles": [
            {
                "key": bundle["key"],
                "name": bundle["name"],
                "silos": list(bundle["silos"]),
                "annual_cents": bundle["annual_cents"],
                "monthly_cents": bundle["monthly_cents"],
                "trial_days": bundle["trial_days"],
                "founding_trial_days": bundle.get("founding_trial_days"),
                "buyable": bundle["buyable"],
                "blocked_reason": bundle.get("blocked_reason"),
                "tagline": bundle["tagline"],
                "includes": bundle["includes"],
            }
            for bundle in BUNDLES.values()
        ],
        "alerts_addon": dict(ALERTS_ADDON),
    }


class StripeClient:
    """Minimal Stripe HTTP client (Basic auth, form-encoded)."""

    def __init__(self, secret_key: str):
        if not secret_key:
            raise StripeNotConfigured("STRIPE_SECRET_KEY is not set")
        self._secret_key = secret_key

    def _request(self, method: str, path: str, data: dict | None = None) -> dict:
        token = base64.b64encode(f"{self._secret_key}:".encode("utf-8")).decode("ascii")
        try:
            resp = requests.request(
                method,
                f"{STRIPE_API}{path}",
                data=data,
                headers={"Authorization": f"Basic {token}"},
                timeout=30,
            )
        except requests.RequestException as exc:  # network failure
            raise StripeAPIError(f"Stripe request failed: {exc}") from exc
        try:
            body = resp.json()
        except ValueError:
            body = {}
        if resp.status_code >= 400:
            message = ""
            if isinstance(body, dict):
                error = body.get("error") or {}
                message = error.get("message", "") if isinstance(error, dict) else str(error)
            raise StripeAPIError(f"Stripe {resp.status_code}: {message or resp.text[:200]}")
        return body if isinstance(body, dict) else {}

    def create_customer(self, email: str, org_id: uuid.UUID, name: str | None = None) -> dict:
        data: dict[str, str] = {"email": email, "metadata[org_id]": str(org_id)}
        if name:
            data["name"] = name
        return self._request("POST", "/customers", data=data)

    def create_checkout_session(
        self,
        customer_id: str,
        price_id: str,
        org_id: uuid.UUID,
        bundle: str,
        trial_days: int,
        success_url: str,
        cancel_url: str,
    ) -> dict:
        data: dict[str, str] = {
            "mode": "subscription",
            "customer": customer_id,
            "line_items[0][price]": price_id,
            "line_items[0][quantity]": "1",
            "success_url": success_url,
            "cancel_url": cancel_url,
            "client_reference_id": str(org_id),
            "metadata[org_id]": str(org_id),
            "metadata[bundle]": bundle,
        }
        if trial_days > 0:
            data["subscription_data[trial_period_days]"] = str(trial_days)
            # No-card trial: only collect a payment method when one
            # is actually required (the plan's trials need no card).
            data["payment_method_collection"] = "if_required"
        return self._request("POST", "/checkout/sessions", data=data)

    def create_portal_session(self, customer_id: str, return_url: str) -> dict:
        return self._request(
            "POST",
            "/billing_portal/sessions",
            data={"customer": customer_id, "return_url": return_url},
        )

    def get_subscription(self, subscription_id: str) -> dict:
        return self._request("GET", f"/subscriptions/{subscription_id}")


def _to_datetime(value) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc)
    except (TypeError, ValueError):
        return None


def _apply_subscription_object(db: Session, org_id: uuid.UUID, stripe_sub: dict, bundle: str | None) -> Subscription:
    """Upsert the org's Subscription row from a Stripe subscription object."""
    row = db.execute(select(Subscription).where(Subscription.org_id == org_id)).scalar_one_or_none()
    if row is None:
        row = Subscription(org_id=org_id)
        db.add(row)
    if bundle:
        row.bundle = bundle
        for silo in BUNDLE_SILOS.get(bundle, ()):
            setattr(row, silo, True)
    row.status = STATUS_MAP.get(str(stripe_sub.get("status", "")), "none")
    row.trial_ends_at = _to_datetime(stripe_sub.get("trial_end"))
    row.current_period_end = _to_datetime(stripe_sub.get("current_period_end"))
    customer = stripe_sub.get("customer")
    if isinstance(customer, str) and customer:
        row.stripe_customer_id = customer
    stripe_id = stripe_sub.get("id")
    if isinstance(stripe_id, str) and stripe_id:
        row.stripe_subscription_id = stripe_id
    db.flush()
    return row


def apply_checkout_completed(
    db: Session,
    session_obj: dict,
    stripe_client: StripeClient | None = None,
) -> Subscription | None:
    """Handle checkout.session.completed: mark the org paid.

    The org id comes from client_reference_id (or metadata.org_id).
    The bundle comes from metadata.bundle. The subscription object
    is fetched from Stripe so trial/period dates are real; when
    the fetch is unavailable the org is marked active with no
    period end and the next subscription.updated event corrects it.
    Returns None when the event names no org we know.
    """
    org_ref = session_obj.get("client_reference_id") or (session_obj.get("metadata") or {}).get("org_id")
    bundle = (session_obj.get("metadata") or {}).get("bundle")
    if not org_ref:
        log.warning("checkout.session.completed with no org reference; ignoring")
        return None
    try:
        org_id = uuid.UUID(str(org_ref))
    except ValueError:
        log.warning("checkout.session.completed with bad org id %r; ignoring", org_ref)
        return None
    stripe_sub: dict = {}
    subscription_id = session_obj.get("subscription")
    if stripe_client is not None and isinstance(subscription_id, str) and subscription_id:
        try:
            stripe_sub = stripe_client.get_subscription(subscription_id)
        except StripeAPIError:
            log.exception("could not fetch Stripe subscription %s", subscription_id)
    if not stripe_sub:
        # Fallback: payment was collected, subscription exists.
        stripe_sub = {"id": subscription_id, "status": "active"}
        customer = session_obj.get("customer")
        if isinstance(customer, str):
            stripe_sub["customer"] = customer
    row = _apply_subscription_object(db, org_id, stripe_sub, bundle)
    db.commit()
    return row


def apply_subscription_updated(db: Session, stripe_sub: dict) -> Subscription | None:
    """Handle customer.subscription.updated: sync status/dates."""
    metadata = stripe_sub.get("metadata") or {}
    bundle = metadata.get("bundle")
    org_ref = metadata.get("org_id")
    row: Subscription | None = None
    stripe_id = stripe_sub.get("id")
    if isinstance(stripe_id, str) and stripe_id:
        row = db.execute(
            select(Subscription).where(Subscription.stripe_subscription_id == stripe_id)
        ).scalar_one_or_none()
    if row is None and org_ref:
        try:
            org_id = uuid.UUID(str(org_ref))
        except ValueError:
            return None
        row = _apply_subscription_object(db, org_id, stripe_sub, bundle)
    if row is None:
        log.warning("subscription.updated for unknown subscription %r; ignoring", stripe_id)
        return None
    if bundle:
        row.bundle = bundle
        for silo in BUNDLE_SILOS.get(bundle, ()):
            setattr(row, silo, True)
    row.status = STATUS_MAP.get(str(stripe_sub.get("status", "")), "none")
    row.trial_ends_at = _to_datetime(stripe_sub.get("trial_end"))
    row.current_period_end = _to_datetime(stripe_sub.get("current_period_end"))
    db.commit()
    return row


def apply_subscription_deleted(db: Session, stripe_sub: dict) -> Subscription | None:
    """Handle customer.subscription.deleted: revoke access."""
    stripe_id = stripe_sub.get("id")
    row: Subscription | None = None
    if isinstance(stripe_id, str) and stripe_id:
        row = db.execute(
            select(Subscription).where(Subscription.stripe_subscription_id == stripe_id)
        ).scalar_one_or_none()
    if row is None:
        return None
    row.status = "canceled"
    row.current_period_end = _to_datetime(stripe_sub.get("current_period_end"))
    db.commit()
    return row
