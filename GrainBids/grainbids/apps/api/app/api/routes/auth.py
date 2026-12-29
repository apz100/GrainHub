"""Account provisioning + self-hosted email/password auth.

One account = one org. The web's sign-up / sign-in pages talk to
Supabase Auth (GoTrue) directly; these routes only take a verified
access token and wire it to the API's org model:

- POST /api/auth/ensure-org — verify the token, create the org +
  user row + an empty (Free) subscription row if they do not exist
  yet, and return the account summary. Safe to call on every
  sign-in.
- GET /api/auth/me — the signed-in account's org + subscription
  summary. 404 when the account has never been provisioned.

No password is ever sent here — Supabase Auth owns credentials.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.organization import Organization
from app.models.subscription import Subscription
from app.models.user import User
from app.services.entitlements import effective_silos
from app.services.password_auth import (
    auth_secret,
    hash_password,
    issue_session,
    verify_any_token,
    verify_grainbids_token,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _claims_from_bearer(authorization: str | None) -> dict:
    if not authorization:
        raise HTTPException(status_code=401, detail="Authorization: Bearer <token> is required")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Authorization: Bearer <token> is required")
    claims = verify_any_token(token.strip())
    if claims is None:
        raise HTTPException(status_code=401, detail="Invalid or expired sign-in token")
    return claims


def _account_summary(db: Session, user: User) -> dict:
    sub = db.execute(
        select(Subscription).where(Subscription.org_id == user.org_id)
    ).scalar_one_or_none()
    return {
        "org_id": str(user.org_id),
        "email": user.email,
        "county": user.county,
        "town": user.town,
        "role": user.role,
        "subscription": {
            "status": sub.status if sub else "none",
            "bundle": sub.bundle if sub else None,
            "silos": sorted(effective_silos(sub)),
            "alerts_addon": bool(sub.alerts_addon) if sub else False,
            "trial_ends_at": sub.trial_ends_at.isoformat() if sub and sub.trial_ends_at else None,
            "current_period_end": sub.current_period_end.isoformat()
            if sub and sub.current_period_end
            else None,
        },
    }


@router.post("/ensure-org")
def ensure_org(
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> dict:
    claims = _claims_from_bearer(authorization)
    auth_user_id = str(claims["sub"])
    email = claims.get("email")
    user = db.execute(select(User).where(User.auth_user_id == auth_user_id)).scalar_one_or_none()
    if user is not None:
        return _account_summary(db, user)
    org = Organization(name=email or "GrainBids account", plan="trial")
    db.add(org)
    db.flush()
    user = User(org_id=org.id, email=email, role="owner", auth_user_id=auth_user_id)
    db.add(user)
    db.add(Subscription(org_id=org.id))
    db.commit()
    db.refresh(user)
    return _account_summary(db, user)


@router.get("/me")
def me(
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> dict:
    claims = _claims_from_bearer(authorization)
    user = db.execute(
        select(User).where(User.auth_user_id == str(claims["sub"]))
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=404,
            detail="No account for this sign-in — call POST /api/auth/ensure-org first",
        )
    return _account_summary(db, user)


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    # Optional county at registration (Dec 29), signup only.
    county: str | None = Field(default=None, max_length=120)
    town: str | None = Field(default=None, max_length=120)
    password: str = Field(min_length=8, max_length=256)


class RefreshBody(BaseModel):
    refresh_token: str


def _require_secret() -> None:
    if not auth_secret():
        raise HTTPException(
            status_code=503,
            detail="Sign-in is not set up yet. Check back soon.",
        )


def _user_by_email(db: Session, email: str) -> User | None:
    return db.execute(
        select(User).where(func.lower(User.email) == email)
    ).scalars().first()


@router.post("/signup")
def signup(body: Credentials, db: Session = Depends(get_db)) -> dict:
    """Create a free account (email + password) and sign in."""
    _require_secret()
    # Adam Dec 29: at least town or county at registration.
    if not (body.town or "").strip() and not (body.county or "").strip():
        raise HTTPException(
            status_code=422,
            detail="Add your town or county so we can show bids near you.",
        )
    email = body.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    existing = _user_by_email(db, email)
    if existing is not None and existing.password_hash:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists — sign in instead.",
        )
    if existing is not None:
        # Row provisioned earlier (e.g. Supabase era): attach password.
        existing.password_hash = hash_password(body.password)
        if body.county and body.county.strip():
            existing.county = body.county.strip()
        if body.town and body.town.strip():
            existing.town = body.town.strip()
        if not existing.auth_user_id:
            existing.auth_user_id = str(existing.id)
        db.commit()
        return issue_session(existing.auth_user_id, email)
    org = Organization(name=email, plan="trial")
    db.add(org)
    db.flush()
    user = User(
        org_id=org.id,
        email=email,
        role="owner",
        county=(body.county or "").strip() or None,
        town=(body.town or "").strip() or None,
        password_hash=hash_password(body.password),
    )
    user.auth_user_id = str(user.id) if user.id else None
    db.add(user)
    db.flush()
    if not user.auth_user_id:
        user.auth_user_id = str(user.id)
    db.add(Subscription(org_id=org.id))
    db.commit()
    return issue_session(user.auth_user_id, email)


@router.post("/login")
def login(body: Credentials, db: Session = Depends(get_db)) -> dict:
    _require_secret()
    email = body.email.strip().lower()
    user = _user_by_email(db, email)
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=401, detail="Email or password is incorrect."
        )
    if not user.auth_user_id:
        user.auth_user_id = str(user.id)
        db.commit()
    return issue_session(user.auth_user_id, email)


@router.post("/refresh")
def refresh(body: RefreshBody) -> dict:
    _require_secret()
    claims = verify_grainbids_token(body.refresh_token, token_type="refresh")
    if claims is None:
        raise HTTPException(status_code=401, detail="Session expired — sign in again.")
    return issue_session(str(claims["sub"]), str(claims.get("email") or ""))
