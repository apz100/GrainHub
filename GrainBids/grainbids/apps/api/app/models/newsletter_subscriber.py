import uuid

from sqlalchemy import DateTime, Integer, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class NewsletterSubscriber(Base):
    __tablename__ = "newsletter_subscribers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True, index=True)
    first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    region: Mapped[str | None] = mapped_column(String(160), nullable=True)
    audience: Mapped[str] = mapped_column(String(40), nullable=False, default="farmer")
    signup_source: Mapped[str] = mapped_column(String(100), nullable=False, default="homepage")
    # Optional approximate location for personalized daily bids.
    # Town/postal only in the web form; coordinates, when present,
    # are approximate (rounded by the signup route) — never a street address.
    location_label: Mapped[str | None] = mapped_column(String(160), nullable=True)
    # Optional county at registration (Dec 29) for regional curation.
    county: Mapped[str | None] = mapped_column(String(120), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Numeric(9, 6), nullable=True)
    longitude: Mapped[float | None] = mapped_column(Numeric(9, 6), nullable=True)
    radius_km: Mapped[int] = mapped_column(Integer, nullable=False, default=100, server_default="100")
    # Explicit daily-email edition ('ca'/'us'); NULL = infer from
    # postal/ZIP -> location -> coordinates (Canada default).
    edition: Mapped[str | None] = mapped_column(String(2), nullable=True)
    consent_version: Mapped[str] = mapped_column(String(40), nullable=False, default="market-report-v1")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    unsubscribe_token: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, unique=True, index=True, default=uuid.uuid4
    )
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
