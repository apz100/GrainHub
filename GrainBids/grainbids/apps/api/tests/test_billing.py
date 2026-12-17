"""Tests for the paywall: catalog, entitlements, checkout, portal,
webhook, and Supabase Auth account provisioning.

No Stripe call is ever made for real: the secret key is empty by
default (503 paths), and the success path patches the Stripe
client methods. The JWTs are built with the standard library.
"""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import sys
from pathlib import Path
import time
from unittest.mock import patch
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.api.routes.auth import router as auth_router  # noqa: E402
from app.api.routes.billing import router as billing_router  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.models.organization import Organization  # noqa: E402
from app.models.subscription import Subscription  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.entitlements import effective_silos, has_silo, subscription_is_live  # noqa: E402
from app.services.stripe_billing import StripeAPIError, StripeClient  # noqa: E402
from app.services.supabase_auth import verify_supabase_token  # noqa: E402

ORG_ID = uuid.uuid4()
JWT_SECRET = "test-jwt-secret-for-paywall-tests"


def _sqlite_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    for table in ("organizations", "users", "subscriptions"):
        Base.metadata.tables[table].create(bind=engine)
    return Session(bind=engine)


def _client(session: Session) -> TestClient:
    app = FastAPI()
    app.include_router(billing_router)
    app.include_router(auth_router)
    app.dependency_overrides[get_db] = lambda: session
    return TestClient(app)


def _headers(org_id: uuid.UUID = ORG_ID, role: str = "admin", email: str = "owner@example.com") -> dict:
    return {
        "X-Org-Id": str(org_id),
        "X-User-Role": role,
        "X-User-Email": email,
    }


def _seed_org(session: Session, org_id: uuid.UUID = ORG_ID) -> Organization:
    org = Organization(id=org_id, name="Test Org")
    session.add(org)
    session.commit()
    return org


def _seed_subscription(session: Session, org_id: uuid.UUID = ORG_ID, **kwargs) -> Subscription:
    row = Subscription(org_id=org_id, **kwargs)
    session.add(row)
    session.commit()
    return row


def _jwt(secret: str, sub: str, email: str | None = None, exp_offset: int = 3600, alg: str = "HS256") -> str:
    def _b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).decode().rstrip("=")

    header = _b64(json.dumps({"alg": alg, "typ": "JWT"}).encode())
    payload = _b64(
        json.dumps(
            {
                "sub": sub,
                "email": email,
                "aud": "authenticated",
                "exp": int(time.time()) + exp_offset,
            }
        ).encode()
    )
    if alg == "none":
        return f"{header}.{payload}."
    sig = hmac.new(secret.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64(sig)}"


def _webhook_headers(secret: str, payload: bytes) -> dict:
    timestamp = int(time.time())
    signed = f"{timestamp}.{payload.decode('utf-8')}".encode()
    sig = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    return {"Stripe-Signature": f"t={timestamp},v1={sig}"}


# --- catalog -------------------------------------------------------


def test_catalog_lists_four_bundles_with_grower_buyable() -> None:
    session = _sqlite_session()
    client = _client(session)
    res = client.get("/api/billing/catalog")
    assert res.status_code == 200
    data = res.json()
    assert data["currency"] == "CAD"
    bundles = {bundle["key"]: bundle for bundle in data["bundles"]}
    assert set(bundles) == {"grower", "advisor", "elevator", "complete"}
    grower = bundles["grower"]
    assert grower["name"] == "BidsPro"
    assert grower["buyable"] is True
    assert grower["annual_cents"] == 35988
    assert grower["monthly_cents"] == 2999
    assert grower["trial_days"] == 14
    # Founding price $29.99/month (Adam, Dec 16); founding
    # trial 30 days, standard trial stays 14 days.
    assert grower["founding_trial_days"] == 30
    assert grower["silos"] == ["pro", "research"]
    for key in ("advisor", "elevator", "complete"):
        assert bundles[key]["buyable"] is False
        assert bundles[key]["blocked_reason"]
        assert bundles[key]["founding_trial_days"] is None
    assert bundles["advisor"]["annual_cents"] == 225600
    assert bundles["elevator"]["annual_cents"] == 33500
    assert bundles["complete"]["annual_cents"] == 249900
    assert data["alerts_addon"]["monthly_cents"] == 5000


# --- subscription summary ------------------------------------------


def test_subscription_summary_free_org() -> None:
    session = _sqlite_session()
    _seed_org(session)
    client = _client(session)
    res = client.get("/api/billing/subscription", headers=_headers())
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "none"
    assert data["silos"] == []
    assert data["bundle"] is None


def test_subscription_summary_paid_org() -> None:
    session = _sqlite_session()
    _seed_org(session)
    _seed_subscription(session, pro=True, research=True, bundle="grower", status="active")
    client = _client(session)
    res = client.get("/api/billing/subscription", headers=_headers())
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "active"
    assert data["bundle"] == "grower"
    assert sorted(data["silos"]) == ["pro", "research"]


# --- entitlements (pure logic) -------------------------------------


def test_effective_silos_bundle_grants_even_when_flags_unset() -> None:
    sub = Subscription(org_id=uuid.uuid4(), bundle="grower", status="active")
    assert effective_silos(sub) == {"pro", "research"}


def test_trial_expired_grants_nothing() -> None:
    sub = Subscription(
        org_id=uuid.uuid4(),
        pro=True,
        research=True,
        bundle="grower",
        status="trialing",
        trial_ends_at=datetime.now(timezone.utc) - timedelta(days=1),
    )
    assert subscription_is_live(sub) is False
    assert effective_silos(sub) == set()


def test_past_due_grants_nothing() -> None:
    sub = Subscription(org_id=uuid.uuid4(), pro=True, status="past_due")
    assert subscription_is_live(sub) is False
    assert effective_silos(sub) == set()


def test_has_silo_free_org() -> None:
    class _FakeResult:
        def scalar_one_or_none(self):
            return None

    class _FakeDB:
        def execute(self, _query):
            return _FakeResult()

    assert has_silo(_FakeDB(), uuid.uuid4(), "pro") is False


# --- checkout --------------------------------------------------------


def test_checkout_unconfigured_returns_503() -> None:
    session = _sqlite_session()
    _seed_org(session)
    client = _client(session)
    with patch.object(settings, "stripe_secret_key", ""):
        res = client.post(
            "/api/billing/checkout",
            json={"bundle": "grower", "interval": "annual"},
            headers=_headers(),
        )
    assert res.status_code == 503


def test_checkout_coming_soon_bundles_refused() -> None:
    session = _sqlite_session()
    _seed_org(session)
    client = _client(session)
    for bundle in ("advisor", "elevator", "complete"):
        res = client.post(
            "/api/billing/checkout",
            json={"bundle": bundle, "interval": "annual"},
            headers=_headers(),
        )
        assert res.status_code == 409, bundle
        assert "coming soon" in res.json()["detail"].lower()
    res = client.post(
        "/api/billing/checkout", json={"bundle": "nope", "interval": "annual"}, headers=_headers()
    )
    assert res.status_code == 400
    res = client.post(
        "/api/billing/checkout",
        json={"bundle": "grower", "interval": "weekly"},
        headers=_headers(),
    )
    assert res.status_code == 400


def test_checkout_success_returns_url_and_stores_customer() -> None:
    session = _sqlite_session()
    _seed_org(session)
    client = _client(session)
    with (
        patch.object(settings, "stripe_secret_key", "sk_test_x"),
        patch.object(settings, "stripe_price_grower_annual", "price_test_grower_annual"),
        patch.object(
            StripeClient,
            "create_customer",
            return_value={"id": "cus_test"},
        ),
        patch.object(
            StripeClient,
            "create_checkout_session",
            return_value={"url": "https://checkout.stripe.com/pay/cs_test", "id": "cs_test"},
        ),
    ):
        res = client.post(
            "/api/billing/checkout",
            json={"bundle": "grower", "interval": "annual"},
            headers=_headers(),
        )
    assert res.status_code == 200
    assert res.json()["url"] == "https://checkout.stripe.com/pay/cs_test"
    row = session.query(Subscription).filter_by(org_id=ORG_ID).one()
    assert row.stripe_customer_id == "cus_test"


def test_checkout_founding_trial_is_30_days_standard_is_14() -> None:
    """Founding offer (Adam, Dec 6 23:06): founding checkouts get
    the 30-day trial; standard checkouts keep 14 days."""
    session = _sqlite_session()
    _seed_org(session)
    client = _client(session)
    for founding, expected_days in ((True, 30), (False, 14)):
        with (
            patch.object(settings, "stripe_secret_key", "sk_test_x"),
            patch.object(settings, "stripe_price_grower_annual", "price_test_grower_annual"),
            patch.object(
                StripeClient,
                "create_customer",
                return_value={"id": "cus_test"},
            ),
            patch.object(
                StripeClient,
                "create_checkout_session",
                return_value={"url": "https://checkout.stripe.com/pay/cs_test", "id": "cs_test"},
            ) as mock_checkout,
        ):
            res = client.post(
                "/api/billing/checkout",
                json={"bundle": "grower", "interval": "annual", "founding": founding},
                headers=_headers(),
            )
        assert res.status_code == 200, founding
        args = mock_checkout.call_args.args
        assert "grower" in args
        assert expected_days in args, f"founding={founding}: {args}"


def test_checkout_stripe_error_returns_502() -> None:
    session = _sqlite_session()
    _seed_org(session)
    client = _client(session)
    with (
        patch.object(settings, "stripe_secret_key", "sk_test_x"),
        patch.object(settings, "stripe_price_grower_annual", "price_test_grower_annual"),
        patch.object(
            StripeClient,
            "create_customer",
            side_effect=StripeAPIError("Stripe 401: invalid key"),
        ),
    ):
        res = client.post(
            "/api/billing/checkout",
            json={"bundle": "grower", "interval": "annual"},
            headers=_headers(),
        )
    assert res.status_code == 502


# --- portal ----------------------------------------------------------


def test_portal_unconfigured_returns_503() -> None:
    session = _sqlite_session()
    _seed_org(session)
    client = _client(session)
    with patch.object(settings, "stripe_secret_key", ""):
        res = client.post("/api/billing/portal", headers=_headers())
    assert res.status_code == 503


def test_portal_no_customer_returns_404() -> None:
    session = _sqlite_session()
    _seed_org(session)
    client = _client(session)
    with patch.object(settings, "stripe_secret_key", "sk_test_x"):
        res = client.post("/api/billing/portal", headers=_headers())
    assert res.status_code == 404


# --- webhook ---------------------------------------------------------


def test_webhook_rejects_bad_signature() -> None:
    session = _sqlite_session()
    client = _client(session)
    payload = json.dumps({"type": "checkout.session.completed", "data": {"object": {}}}).encode()
    with patch.object(settings, "stripe_webhook_secret", "whsec_test"):
        res = client.post(
            "/api/billing/webhook",
            content=payload,
            headers={"Stripe-Signature": "t=123,v1=deadbeef"},
        )
    assert res.status_code == 400


def test_webhook_unconfigured_returns_503() -> None:
    session = _sqlite_session()
    client = _client(session)
    payload = json.dumps({"type": "checkout.session.completed", "data": {"object": {}}}).encode()
    with patch.object(settings, "stripe_webhook_secret", ""):
        res = client.post(
            "/api/billing/webhook",
            content=payload,
            headers=_webhook_headers("whsec_test", payload),
        )
    assert res.status_code == 503


def test_webhook_checkout_completed_marks_org_paid() -> None:
    session = _sqlite_session()
    _seed_org(session)
    client = _client(session)
    event = {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_test",
                "client_reference_id": str(ORG_ID),
                "customer": "cus_test",
                "subscription": "sub_test",
                "metadata": {"org_id": str(ORG_ID), "bundle": "grower"},
            }
        },
    }
    payload = json.dumps(event).encode()
    with patch.object(settings, "stripe_webhook_secret", "whsec_test"):
        res = client.post(
            "/api/billing/webhook",
            content=payload,
            headers=_webhook_headers("whsec_test", payload),
        )
    assert res.status_code == 200
    assert res.json() == {"received": True, "type": "checkout.session.completed"}
    row = session.query(Subscription).filter_by(org_id=ORG_ID).one()
    assert row.bundle == "grower"
    assert row.status == "active"
    assert row.pro is True and row.research is True
    assert row.stripe_customer_id == "cus_test"
    assert row.stripe_subscription_id == "sub_test"


def test_webhook_subscription_deleted_revokes() -> None:
    session = _sqlite_session()
    _seed_org(session)
    _seed_subscription(
        session,
        pro=True,
        research=True,
        bundle="grower",
        status="active",
        stripe_subscription_id="sub_test",
        stripe_customer_id="cus_test",
    )
    client = _client(session)
    event = {
        "type": "customer.subscription.deleted",
        "data": {"object": {"id": "sub_test", "status": "canceled"}},
    }
    payload = json.dumps(event).encode()
    with patch.object(settings, "stripe_webhook_secret", "whsec_test"):
        res = client.post(
            "/api/billing/webhook",
            content=payload,
            headers=_webhook_headers("whsec_test", payload),
        )
    assert res.status_code == 200
    row = session.query(Subscription).filter_by(org_id=ORG_ID).one()
    assert row.status == "canceled"
    assert effective_silos(row) == set()


# --- Supabase Auth ---------------------------------------------------


def test_verify_supabase_token() -> None:
    good = _jwt(JWT_SECRET, "user-1", "a@example.com")
    claims = verify_supabase_token(good, JWT_SECRET)
    assert claims is not None
    assert claims["sub"] == "user-1"
    assert verify_supabase_token(good, "wrong-secret") is None
    assert verify_supabase_token(_jwt(JWT_SECRET, "user-1", exp_offset=-60), JWT_SECRET) is None
    assert verify_supabase_token(_jwt(JWT_SECRET, "user-1", alg="none"), JWT_SECRET) is None
    # Tampered payload.
    parts = good.split(".")
    tampered = f"{parts[0]}.{parts[1][:-2]}AA.{parts[2]}"
    assert verify_supabase_token(tampered, JWT_SECRET) is None


def test_ensure_org_requires_bearer() -> None:
    session = _sqlite_session()
    client = _client(session)
    assert client.post("/api/auth/ensure-org").status_code == 401
    assert (
        client.post("/api/auth/ensure-org", headers={"Authorization": "Bearer not-a-token"}).status_code
        == 401
    )


def test_ensure_org_creates_account_and_is_idempotent() -> None:
    session = _sqlite_session()
    client = _client(session)
    token = _jwt(JWT_SECRET, "user-1", "a@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    with patch.object(settings, "supabase_jwt_secret", JWT_SECRET):
        first = client.post("/api/auth/ensure-org", headers=headers)
        assert first.status_code == 200
        org_id = first.json()["org_id"]
        assert first.json()["email"] == "a@example.com"
        assert first.json()["subscription"]["status"] == "none"
        second = client.post("/api/auth/ensure-org", headers=headers)
    assert second.status_code == 200
    assert second.json()["org_id"] == org_id
    user = session.query(User).filter_by(auth_user_id="user-1").one()
    assert str(user.org_id) == org_id
    assert user.role == "owner"
    assert session.query(Organization).filter_by(id=uuid.UUID(org_id)).count() == 1
    assert session.query(Subscription).filter_by(org_id=uuid.UUID(org_id)).count() == 1


def test_me_returns_404_before_provisioning_then_200() -> None:
    session = _sqlite_session()
    client = _client(session)
    token = _jwt(JWT_SECRET, "user-2", "b@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    with patch.object(settings, "supabase_jwt_secret", JWT_SECRET):
        assert client.get("/api/auth/me", headers=headers).status_code == 404
        assert client.post("/api/auth/ensure-org", headers=headers).status_code == 200
        me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "b@example.com"
