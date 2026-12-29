import uuid

from sqlalchemy import DateTime, ForeignKey, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Location(Base):
    __tablename__ = "locations"
    __table_args__ = (
        UniqueConstraint("org_id", "canonical_key", name="uq_locations_org_canonical_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False)
    company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    canonical_key: Mapped[str] = mapped_column(String(200), nullable=False)
    region: Mapped[str | None] = mapped_column(String(120), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Numeric(9, 6), nullable=True)
    longitude: Mapped[float | None] = mapped_column(Numeric(9, 6), nullable=True)
    # Resolved place for radius search (migration 0027). Board name
    # stays in `name`; town/state/country + coords come from
    # app.services.location_geocoding (override at ingestion,
    # Nominatim via backfill job), cached here once resolved.
    town: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # County / regional municipality (migration 0033, Adam Dec 29):
    # from Nominatim address details on forward geocode, or reverse
    # geocode of stored coordinates in the backfill job. Null where
    # none exists (single-tier city) or not yet backfilled.
    county: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state_province: Mapped[str | None] = mapped_column(String(80), nullable=True)
    country: Mapped[str | None] = mapped_column(String(2), nullable=True)
    geocode_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", server_default="pending")
    geocode_source: Mapped[str | None] = mapped_column(String(30), nullable=True)
    geocoded_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Exact facility address layer (migration 0028). coordinate_precision:
    # exact (proven facility) | town_centre (0027 fallback) | pending.
    street_address: Mapped[str | None] = mapped_column(String(200), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    address_source: Mapped[str | None] = mapped_column(String(200), nullable=True)
    address_verified_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    coordinate_precision: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", server_default="pending")
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

