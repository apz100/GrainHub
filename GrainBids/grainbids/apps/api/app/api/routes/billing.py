"""Billing routes: public catalog, subscription summary, Checkout,
customer portal, and the Stripe webhook.

No route here creates a Stripe product or price — the price ids
come from env (STRIPE_PRICE_*), which stay empty until Adam
creates the Stripe account and the products. Checkout and portal
answer 503 while Stripe is unconfigured, and checkout refuses
any bundle that is not buyable yet: a bundle that contains a
silo that is not live is coming soon only, never sold.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.request_context import RequestContext, get_request_context, require_admin
from app.db.session import get_db
from app.models.subscription import Subscription
from app.services import stripe_billing
from app.services.entitlements import effective_silos
from app.services.stripe_billing import StripeAPIError, StripeClient, StripeNotConfigured

router = APIRouter(prefix="/api/billing", tags=["billing"])


class CheckoutRequest(BaseModel):
    bundle: str
    interval: str = "annual"  # annual | monthly
    # Founding offer: when true and the bundle has a founding trial,
    # checkout uses the founding trial length (Grower: 30 days)
    # instead of the standard trial (Grower: 14 days).
    founding: bool = False


def _subscription_summary(db: Session, context: RequestContext) -> dict:
    sub = db.execute(
        select(Subscription).where(Subscription.org_id == context.org_id)
    ).scalar_one_or_none()
    return {
        "org_id": str(context.org_id),
        "status": sub.status if sub else "none",
        "bundle": sub.bundle if sub else None,
        "silos": sorted(effective_silos(sub)),
        "alerts_addon": bool(sub.alerts_addon) if sub else False,
        "trial_ends_at": sub.trial_ends_at.isoformat() if sub and sub.trial_ends_at else None,
        "current_period_end": sub.current_period_end.isoformat()
        if sub and sub.current_period_end
        else None,
        "stripe_configured": stripe_billing.is_billing_configured(settings),
    }


@router.get("/catalog")
def get_catalog() -> dict:
    """Public bundle catalog (prices in CAD). No auth needed."""
    return stripe_billing.catalog()


@router.get("/subscription")
def get_subscription(
    context: RequestContext = Depends(get_request_context),
    db: Session = Depends(get_db),
) -> dict:
    return _subscription_summary(db, context)


@router.post("/checkout")
def create_checkout(
    payload: CheckoutRequest,
    context: RequestContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    bundle = stripe_billing.BUNDLES.get(payload.bundle.strip().lower())
    if bundle is None:
        raise HTTPException(status_code=400, detail=f"Unknown bundle: {payload.bundle}")
    interval = payload.interval.strip().lower()
    if interval not in {"annual", "monthly"}:
        raise HTTPException(status_code=400, detail="interval must be 'annual' or 'monthly'")
    if not bundle["buyable"]:
        raise HTTPException(
            status_code=409,
            detail=f"{bundle['name']} is coming soon — {bundle.get('blocked_reason', '')}",
        )
    if not stripe_billing.is_billing_configured(settings):
        raise HTTPException(
            status_code=503, detail="Billing is not set up yet — Stripe is not connected"
        )
    price_id = stripe_billing.price_id_for(settings, bundle["key"], interval)
    if not price_id:
        raise HTTPException(
            status_code=503,
            detail=f"No Stripe price is configured for {bundle['name']} ({interval})",
        )
    if not context.user_email:
        raise HTTPException(
            status_code=400,
            detail="An email is required to check out — sign in with an email account first",
        )
    trial_days = bundle["trial_days"]
    if payload.founding and bundle.get("founding_trial_days"):
        trial_days = bundle["founding_trial_days"]
    try:
        client = StripeClient(settings.stripe_secret_key)
        sub = db.execute(
            select(Subscription).where(Subscription.org_id == context.org_id)
        ).scalar_one_or_none()
        customer_id = sub.stripe_customer_id if sub and sub.stripe_customer_id else None
        if not customer_id:
            customer = client.create_customer(context.user_email, context.org_id)
            customer_id = customer["id"]
            if sub is None:
                sub = Subscription(org_id=context.org_id)
                db.add(sub)
            sub.stripe_customer_id = customer_id
            db.commit()
        session = client.create_checkout_session(
            customer_id,
            price_id,
            context.org_id,
            bundle["key"],
            trial_days,
            settings.billing_success_url,
            settings.billing_cancel_url,
        )
    except StripeNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except StripeAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"url": session.get("url"), "session_id": session.get("id")}


@router.post("/portal")
def create_portal(
    context: RequestContext = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    if not stripe_billing.is_billing_configured(settings):
        raise HTTPException(
            status_code=503, detail="Billing is not set up yet — Stripe is not connected"
        )
    sub = db.execute(
        select(Subscription).where(Subscription.org_id == context.org_id)
    ).scalar_one_or_none()
    if not sub or not sub.stripe_customer_id:
        raise HTTPException(
            status_code=404,
            detail="No Stripe customer for this org yet — buy a bundle first",
        )
    try:
        client = StripeClient(settings.stripe_secret_key)
        session = client.create_portal_session(sub.stripe_customer_id, settings.billing_success_url)
    except StripeNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except StripeAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"url": session.get("url")}


def _verify_webhook_signature(payload: bytes, header: str, secret: str, tolerance: int = 300) -> bool:
    """Verify a Stripe webhook signature header (``t=...,v1=...``)."""
    try:
        parts: dict[str, list[str]] = {}
        for item in header.split(","):
            key, _, value = item.strip().partition("=")
            if key and value:
                parts.setdefault(key, []).append(value)
        timestamp = int(parts["t"][0])
        signatures = parts.get("v1", [])
        if abs(int(time.time()) - timestamp) > tolerance:
            return False
        signed = f"{timestamp}.{payload.decode('utf-8')}".encode("utf-8")
        expected = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
        return any(hmac.compare_digest(expected, sig) for sig in signatures)
    except (KeyError, ValueError, IndexError, UnicodeDecodeError):
        return False


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    db: Session = Depends(get_db),
) -> dict:
    """Stripe webhook. Auth is the signature header only."""
    payload = await request.body()
    if not settings.stripe_webhook_secret:
        raise HTTPException(status_code=503, detail="Stripe webhook secret is not configured")
    if not _verify_webhook_signature(payload, stripe_signature or "", settings.stripe_webhook_secret):
        raise HTTPException(status_code=400, detail="Invalid Stripe signature")
    try:
        event = json.loads(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc
    event_type = event.get("type", "")
    data_object = (event.get("data") or {}).get("object") or {}
    if event_type == "checkout.session.completed":
        client = (
            StripeClient(settings.stripe_secret_key)
            if stripe_billing.is_billing_configured(settings)
            else None
        )
        stripe_billing.apply_checkout_completed(db, data_object, stripe_client=client)
    elif event_type == "customer.subscription.updated":
        stripe_billing.apply_subscription_updated(db, data_object)
    elif event_type == "customer.subscription.deleted":
        stripe_billing.apply_subscription_deleted(db, data_object)
    return {"received": True, "type": event_type}
