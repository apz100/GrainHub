"""Tests for the daily market-report --send mode.

The send path reuses the weekly delivery dedup (subscriber +
issue_key) and the SMTP sender. The job's report builder is
monkeypatched to canned data (the real build needs Postgres for
best bids) and the SMTP sender is faked — no network, no real
email. Delivery rows are real SQLite rows, so the dedup is
exercised for real.
"""

from __future__ import annotations

import smtplib
import sys
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.jobs import daily_market_report as daily_job  # noqa: E402
from app.models.market_report_delivery import MarketReportDelivery  # noqa: E402
from app.models.newsletter_subscriber import NewsletterSubscriber  # noqa: E402
from app.models.organization import Organization  # noqa: E402
from app.services.daily_market_report import build_daily_market_report  # noqa: E402
from app.services.smtp_sender import send_smtp_message  # noqa: E402

REPORT_DATE = date(2026, 12, 4)
ORG_ID = uuid.uuid4()
UNSUBSCRIBE_URL = "https://grainhub-api.onrender.com/api/newsletter/unsubscribe"


def _settlements_payload() -> dict:
    return {
        "as_of": "2026-12-03",
        "source": "USDA AMS Market News",
        "rows": [
            {
                "exchange": "CBOT",
                "commodity": "Corn",
                "contracts": [
                    {"month": 12, "year": 2026, "price": 449.0},
                    {"month": 3, "year": 2027, "price": 464.5},
                ],
            },
            {
                "exchange": "CBOT",
                "commodity": "Soybeans",
                "contracts": [{"month": 1, "year": 2027, "price": 1244.0}],
            },
        ],
    }


def _regional_payload() -> dict:
    return {
        "groups": [
            {
                "region": "Iowa (AMS state average)",
                "currency": "USD",
                "rows": [
                    {
                        "region": "Iowa (AMS state average)",
                        "commodity_name": "Corn",
                        "price_kind": "regional_average",
                        "price": 4.01,
                        "unit": "bu",
                        "currency": "USD",
                        "quote_date": "2026-12-03",
                        "source": "USDA AMS",
                    }
                ],
            }
        ]
    }


def _price_rows() -> dict[str, list[dict]]:
    return {
        "Corn": [
            {
                "cash_price_bu": 5.45,
                "basis": 1.30,
                "location": "Testville",
                "company_name": "Test Elevator Co.",
                "delivery_label": "December 2026",
                "futures_month": "Dec 2026",
                "captured_at": "2026-12-04T13:00:00+00:00",
            }
        ],
        "Soybeans": [],
        "Wheat": [],
    }


def _canned_data():
    return build_daily_market_report(
        None,
        REPORT_DATE,
        org_id=None,
        settlements_payload=_settlements_payload(),
        regional_payload=_regional_payload(),
        price_rows=_price_rows(),
        research_rows=[],
        upcoming_events=[],
        generated_at=datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc),
    )


def _sqlite_session():
    from sqlalchemy import JSON, create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    Base.metadata.tables["price_snapshots"].c.raw_payload_json.type = JSON()
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    for table in (
        "organizations",
        "sources",
        "commodities",
        "price_snapshots",
        "normalized_prices",
        "daily_market_reports",
        "newsletter_subscribers",
        "market_report_deliveries",
        "subscriptions",
    ):
        Base.metadata.tables[table].create(bind=engine)
    return sessionmaker(bind=engine)()


def _seed_org_and_subscribers(db):
    from app.models.subscription import Subscription

    org = Organization(id=ORG_ID, name="GrainBids Demo Org")
    db.add(org)
    # Paywall: the org holds an active Grower bundle, so the
    # newsletter send gate passes in these tests.
    db.add(
        Subscription(
            org_id=ORG_ID, pro=True, research=True, bundle="grower", status="active"
        )
    )
    subscribers = [
        NewsletterSubscriber(
            email="adam@example.com",
            first_name="Adam",
            status="active",
            unsubscribe_token=uuid.uuid4(),
        ),
        NewsletterSubscriber(
            email="casey@example.com",
            first_name=None,
            status="active",
            unsubscribe_token=uuid.uuid4(),
        ),
        NewsletterSubscriber(
            email="gone@example.com",
            first_name="Gone",
            status="unsubscribed",
            unsubscribe_token=uuid.uuid4(),
        ),
    ]
    db.add_all(subscribers)
    db.commit()
    return subscribers


def _patched_config():
    return (
        patch.object(settings, "market_report_email_enabled", True),
        patch.object(settings, "market_report_email_from", "reports@grainbids.com"),
        patch.object(settings, "market_report_unsubscribe_url", UNSUBSCRIBE_URL),
        patch.object(settings, "alert_smtp_host", "smtp.resend.com"),
    )


def _run_job(db, data, argv, sender):
    """Run the daily job with the builder + session faked."""
    with (
        patch.object(daily_job, "get_sessionmaker", lambda: (lambda: db)),
        patch.object(
            daily_job,
            "build_daily_market_report",
            lambda _db, _date, **kwargs: data,
        ),
        patch("app.services.market_report.send_smtp_message", sender),
    ):
        return daily_job.main(argv)


def test_send_delivers_newsletter_once_per_active_subscriber() -> None:
    db = _sqlite_session()
    try:
        _seed_org_and_subscribers(db)
        data = _canned_data()
        sent: list = []

        def fake_sender(message):
            sent.append(message)

        config = _patched_config()
        with config[0], config[1], config[2], config[3]:
            code = _run_job(db, data, ["--send"], fake_sender)

        assert code == 0
        assert len(sent) == 2
        recipients = sorted(message["To"] for message in sent)
        assert recipients == ["adam@example.com", "casey@example.com"]
        for message in sent:
            assert message["Subject"] == "GrainBids Daily Newsletter — December 4, 2026"
            assert message["From"] == "reports@grainbids.com"
            plain = message.get_body(preferencelist=("plain",)).get_content()
            html = message.get_body(preferencelist=("html",)).get_content()
            # The sent email is the newsletter draft — with its
            # preview markers stripped, never sent as a preview.
            assert "449.00" in plain
            assert "Preview only" not in plain
            assert "Preview only" not in html
            assert "Unsubscribe:" in plain
            assert UNSUBSCRIBE_URL in plain
            assert message["List-Unsubscribe"] is not None
            assert UNSUBSCRIBE_URL in message["List-Unsubscribe"]
            assert message["List-Unsubscribe-Post"] == "List-Unsubscribe, One-Click"
        adam_message = next(m for m in sent if m["To"] == "adam@example.com")
        assert "Hi Adam" in adam_message.get_body(preferencelist=("plain",)).get_content()
        rows = db.query(MarketReportDelivery).all()
        assert len(rows) == 2
        assert {row.status for row in rows} == {"sent"}
        assert {row.issue_key for row in rows} == {"daily-2026-12-04"}
    finally:
        db.close()


def test_send_second_run_skips_already_sent() -> None:
    db = _sqlite_session()
    try:
        _seed_org_and_subscribers(db)
        data = _canned_data()
        sent: list = []

        def fake_sender(message):
            sent.append(message)

        config = _patched_config()
        with config[0], config[1], config[2], config[3]:
            first = _run_job(db, data, ["--send"], fake_sender)
            second = _run_job(db, data, ["--send"], fake_sender)

        assert first == 0
        assert second == 0
        # Dedup: the second run sends nothing new.
        assert len(sent) == 2
        rows = db.query(MarketReportDelivery).all()
        assert len(rows) == 2
    finally:
        db.close()


def test_send_without_provider_config_fails_loudly(capsys) -> None:
    db = _sqlite_session()
    try:
        _seed_org_and_subscribers(db)
        data = _canned_data()
        sent: list = []

        def fake_sender(message):
            sent.append(message)

        # No config patched: MARKET_REPORT_EMAIL_ENABLED defaults
        # False and no SMTP host is configured.
        code = _run_job(db, data, ["--send"], fake_sender)

        assert code == 1
        assert sent == []
        assert db.query(MarketReportDelivery).count() == 0
        assert "delivery is disabled or incomplete" in capsys.readouterr().out
    finally:
        db.close()


def test_send_empty_draft_fails_loudly(capsys) -> None:
    db = _sqlite_session()
    try:
        _seed_org_and_subscribers(db)
        data = replace(_canned_data(), newsletter={"text": "", "html": ""})
        sent: list = []

        def fake_sender(message):
            sent.append(message)

        config = _patched_config()
        with config[0], config[1], config[2], config[3]:
            code = _run_job(db, data, ["--send"], fake_sender)

        assert code == 1
        assert sent == []
        assert db.query(MarketReportDelivery).count() == 0
        assert "empty" in capsys.readouterr().out
    finally:
        db.close()


def test_send_no_subscribers_is_a_clean_noop() -> None:
    from app.models.subscription import Subscription

    db = _sqlite_session()
    try:
        org = Organization(id=ORG_ID, name="GrainBids Demo Org")
        db.add(org)
        db.add(
            Subscription(
                org_id=ORG_ID, pro=True, research=True, bundle="grower", status="active"
            )
        )
        db.commit()
        data = _canned_data()
        sent: list = []

        def fake_sender(message):
            sent.append(message)

        config = _patched_config()
        with config[0], config[1], config[2], config[3]:
            code = _run_job(db, data, ["--send"], fake_sender)

        assert code == 0
        assert sent == []
    finally:
        db.close()


def test_send_free_org_refuses_loudly(capsys) -> None:
    """Paywall: a Free org's --send fails before any email goes out."""
    from app.models.subscription import Subscription  # noqa: F401  (table registered)

    db = _sqlite_session()
    try:
        # Org + subscribers, but NO subscription row (Free org).
        org = Organization(id=ORG_ID, name="GrainBids Demo Org")
        db.add(org)
        db.add_all(
            [
                NewsletterSubscriber(
                    email="adam@example.com",
                    first_name="Adam",
                    status="active",
                    unsubscribe_token=uuid.uuid4(),
                ),
            ]
        )
        db.commit()
        data = _canned_data()
        sent: list = []

        def fake_sender(message):
            sent.append(message)

        config = _patched_config()
        with config[0], config[1], config[2], config[3]:
            code = _run_job(db, data, ["--send"], fake_sender)

        assert code == 1
        assert sent == []
        assert db.query(MarketReportDelivery).count() == 0
        assert "Price Finder Pro" in capsys.readouterr().out
    finally:
        db.close()


def test_no_send_flag_sends_nothing() -> None:
    db = _sqlite_session()
    try:
        _seed_org_and_subscribers(db)
        data = _canned_data()
        sent: list = []

        def fake_sender(message):
            sent.append(message)

        config = _patched_config()
        with config[0], config[1], config[2], config[3]:
            code = _run_job(db, data, [], fake_sender)

        assert code == 0
        assert sent == []
        assert db.query(MarketReportDelivery).count() == 0
    finally:
        db.close()


class _FakeSMTP:
    instances: list["_FakeSMTP"] = []

    def __init__(self, host, port, timeout=None):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.starttls_called = False
        self.login_args = None
        self.sent: list = []
        _FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        self.starttls_called = True

    def login(self, user, password):
        self.login_args = (user, password)

    def send_message(self, message):
        self.sent.append(message)


class _FakeSMTPSSL(_FakeSMTP):
    def __init__(self, host, port, context=None, timeout=None):
        super().__init__(host, port, timeout=timeout)
        self.context = context


def _smtp_settings(port, use_tls=True):
    return (
        patch.object(settings, "alert_smtp_host", "smtp.resend.com"),
        patch.object(settings, "alert_smtp_port", port),
        patch.object(settings, "alert_smtp_username", "resend"),
        patch.object(settings, "alert_smtp_password", "re_test_key"),
        patch.object(settings, "alert_smtp_use_tls", use_tls),
    )


def test_smtp_sender_uses_ssl_for_port_465() -> None:
    from email.message import EmailMessage

    _FakeSMTP.instances.clear()
    message = EmailMessage()
    message["Subject"] = "test"
    config = _smtp_settings(465)
    with (
        config[0],
        config[1],
        config[2],
        config[3],
        config[4],
        patch.object(smtplib, "SMTP", _FakeSMTP),
        patch.object(smtplib, "SMTP_SSL", _FakeSMTPSSL),
    ):
        send_smtp_message(message)

    ssl_clients = [c for c in _FakeSMTP.instances if isinstance(c, _FakeSMTPSSL)]
    plain_clients = [c for c in _FakeSMTP.instances if type(c) is _FakeSMTP]
    assert len(ssl_clients) == 1
    assert ssl_clients[0].host == "smtp.resend.com"
    assert ssl_clients[0].port == 465
    assert ssl_clients[0].login_args == ("resend", "re_test_key")
    assert len(ssl_clients[0].sent) == 1
    assert plain_clients == []


def test_smtp_sender_uses_starttls_for_port_587() -> None:
    from email.message import EmailMessage

    _FakeSMTP.instances.clear()
    message = EmailMessage()
    message["Subject"] = "test"
    config = _smtp_settings(587)
    with (
        config[0],
        config[1],
        config[2],
        config[3],
        config[4],
        patch.object(smtplib, "SMTP", _FakeSMTP),
        patch.object(smtplib, "SMTP_SSL", _FakeSMTPSSL),
    ):
        send_smtp_message(message)

    ssl_clients = [c for c in _FakeSMTP.instances if isinstance(c, _FakeSMTPSSL)]
    plain_clients = [c for c in _FakeSMTP.instances if type(c) is _FakeSMTP]
    assert ssl_clients == []
    assert len(plain_clients) == 1
    assert plain_clients[0].host == "smtp.resend.com"
    assert plain_clients[0].port == 587
    assert plain_clients[0].starttls_called is True
    assert plain_clients[0].login_args == ("resend", "re_test_key")
    assert len(plain_clients[0].sent) == 1
