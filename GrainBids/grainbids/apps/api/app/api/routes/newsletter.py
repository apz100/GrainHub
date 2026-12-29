from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Literal
import uuid

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.newsletter_subscriber import NewsletterSubscriber


router = APIRouter(prefix="/api/newsletter", tags=["newsletter"])

EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class NewsletterSignup(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    first_name: str | None = Field(default=None, max_length=100)
    region: str | None = Field(default="Eastern Ontario", max_length=160)
    audience: Literal["farmer", "grain_business", "ag_professional", "other"] = "farmer"
    signup_source: str = Field(default="homepage", min_length=1, max_length=100)
    # Optional approximate location only (town/postal) for
    # personalized bids near the subscriber. Never required.
    location_label: str | None = Field(default=None, max_length=160)
    county: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=20)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    radius_km: int = Field(default=100, ge=10, le=500)
    edition: Literal["ca", "us"] | None = None
    consent: Literal[True]
    website: str = Field(default="", max_length=200)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = normalize_email(value)
        if not EMAIL_PATTERN.fullmatch(normalized):
            raise ValueError("Enter a valid email address")
        return normalized

    @field_validator("first_name", "region", "location_label", "postal_code", "county")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        normalized = (value or "").strip()
        return normalized or None

    @model_validator(mode="after")
    def validate_town_or_county(self):
        # Adam Dec 29: at least town or county at registration, for
        # regional curation. Either one alone is fine.
        if not self.location_label and not self.county:
            raise ValueError("Add your town or county so we can show bids near you.")
        return self

    @model_validator(mode="after")
    def validate_approx_coords(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be supplied together")
        if self.latitude is not None:
            # Approximate by design: ~11 km grid, never exact.
            self.latitude = round(self.latitude, 1)
            self.longitude = round(self.longitude, 1)
        if self.postal_code:
            self.postal_code = self.postal_code.upper().replace(" ", "")
        return self

    @field_validator("signup_source")
    @classmethod
    def normalize_source(cls, value: str) -> str:
        return value.strip().lower()


class NewsletterSignupResponse(BaseModel):
    status: Literal["subscribed"] = "subscribed"
    message: str = "You're on the GrainBids market report list."


@router.post("/subscribers", response_model=NewsletterSignupResponse, status_code=status.HTTP_201_CREATED)
def create_newsletter_subscriber(
    payload: NewsletterSignup,
    db: Session = Depends(get_db),
) -> NewsletterSignupResponse:
    # A filled hidden field is treated as a bot submission. Return the same response
    # without storing anything so the endpoint does not help bots tune their requests.
    if payload.website:
        return NewsletterSignupResponse()

    existing = db.execute(
        select(NewsletterSubscriber).where(NewsletterSubscriber.email == payload.email)
    ).scalar_one_or_none()
    if existing is not None:
        existing.first_name = payload.first_name or existing.first_name
        existing.region = payload.region or existing.region
        existing.audience = payload.audience
        existing.signup_source = payload.signup_source
        existing.location_label = payload.location_label or existing.location_label
        existing.county = payload.county or county_from_label(payload.location_label) or existing.county
        existing.postal_code = payload.postal_code or existing.postal_code
        if payload.latitude is not None:
            existing.latitude = payload.latitude
            existing.longitude = payload.longitude
        existing.radius_km = payload.radius_km
        existing.edition = payload.edition or existing.edition
        existing.consent_version = "daily-email-v2"
        existing.status = "active"
        existing.updated_at = datetime.now(timezone.utc)
        db.commit()
        return NewsletterSignupResponse()

    row = NewsletterSubscriber(
        email=payload.email,
        first_name=payload.first_name,
        region=payload.region,
        audience=payload.audience,
        signup_source=payload.signup_source,
        location_label=payload.location_label,
        county=payload.county or county_from_label(payload.location_label),
        postal_code=payload.postal_code,
        latitude=payload.latitude,
        longitude=payload.longitude,
        radius_km=payload.radius_km,
        edition=payload.edition,
        consent_version="daily-email-v2",
        status="active",
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        # A concurrent duplicate signup is still a successful, idempotent request.
        db.rollback()
    return NewsletterSignupResponse()


def county_from_label(label: str | None) -> str | None:
    """County embedded in a confirmed town label, e.g.
    "Russell, Prescott and Russell Counties, Eastern Ontario"
    (the confirm dropdown's geocoder label) -> that county.
    Explicit county field wins; this is only a fallback."""
    if not label:
        return None
    match = re.search(r",\s*([^,]+?\bCount(?:y|ies))\b", label)
    return match.group(1).strip() if match else None


def normalize_email(value: str) -> str:
    return value.strip().lower()


@router.get("/unsubscribe", response_class=HTMLResponse)
def unsubscribe_newsletter_confirmation(
    token: str = Query(min_length=32, max_length=36),
) -> HTMLResponse:
    safe_token = escape_html(token)
    return HTMLResponse(
        "<!doctype html><html><body style='font-family:Arial,sans-serif;max-width:620px;margin:64px auto;padding:24px'>"
        "<h1>Unsubscribe from GrainBids?</h1><p>You will stop receiving the daily GrainBids email.</p>"
        f"<form method='post' action='/api/newsletter/unsubscribe?token={safe_token}'>"
        "<button type='submit' style='padding:12px 18px'>Unsubscribe</button></form>"
        "</body></html>"
    )


@router.post("/unsubscribe", response_class=HTMLResponse)
def unsubscribe_newsletter(
    token: str = Query(min_length=32, max_length=36),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    try:
        parsed_token = uuid.UUID(token)
    except ValueError:
        parsed_token = None
    subscriber = None
    if parsed_token is not None:
        subscriber = db.execute(
            select(NewsletterSubscriber).where(NewsletterSubscriber.unsubscribe_token == parsed_token)
        ).scalar_one_or_none()
    if subscriber is not None:
        subscriber.status = "unsubscribed"
        subscriber.updated_at = datetime.now(timezone.utc)
        db.commit()
    return HTMLResponse(
        "<!doctype html><html><body style='font-family:Arial,sans-serif;max-width:620px;margin:64px auto;padding:24px'>"
        "<h1>You're unsubscribed.</h1><p>GrainBids will no longer send the daily email to this address.</p>"
        "</body></html>"
    )


def escape_html(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("'", "&#x27;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
