import uuid

from sqlalchemy import Date, DateTime, Index, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DailyMarketReport(Base):
    """One stored daily market report (content, not delivery).

    A daily report is generated once per day by the daily job
    (``app.jobs.daily_market_report``) from live data — futures
    settlements, regional prices, best bids, USDA research — and
    stored here as the record of what that day's report said. The
    same record also carries the day's newsletter draft (HTML +
    text, send-ready but NOT sent) and the staged social-post
    drafts (review-only, never posted by this app).

    Sending is a separate, unwired step: there is no send path for
    a daily report. See ``docs/daily-newsletter-reports.md`` for
    the two gates (email provider, social accounts).

    ``issue_key`` is ``daily-YYYY-MM-DD``; one row per org per day
    (re-running the job for the same day upserts instead of
    duplicating). ``payload`` holds the structured sections
    (futures, regional, best bids, research, social posts,
    newsletter) exactly as generated — no number is ever invented.
    """

    __tablename__ = "daily_market_reports"
    __table_args__ = (
        UniqueConstraint("org_id", "issue_key", name="uq_daily_market_reports_org_issue"),
        Index("ix_daily_market_reports_org_date", "org_id", "report_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    issue_key: Mapped[str] = mapped_column(String(20), nullable=False)
    report_date: Mapped[object] = mapped_column(Date, nullable=False)
    subject: Mapped[str] = mapped_column(String(250), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    html: Mapped[str] = mapped_column(Text, nullable=False, default="")
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    generated_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
