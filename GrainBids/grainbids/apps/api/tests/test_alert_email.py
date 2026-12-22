"""Alerts email wiring part 1 (2026-12-22): trigger matching,
composition, unsubscribe token, missing-key fail-closed, dedupe.
No real send anywhere in here -- transport is faked."""
import uuid
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from app.core.config import settings
from app.services import alert_email
from app.services.alert_email import (
    CompanyBid,
    TargetAlert,
    compose_alert_email,
    dedupe_key,
    make_unsubscribe_token,
    send_alert_email,
    target_hit,
    verify_unsubscribe_token,
)

ORG = uuid.uuid4()
RULE = uuid.uuid4()


def _alert(**kw):
    base = dict(rule_id=RULE, org_id=ORG, commodity="Corn",
                target_cash_bu=Decimal("6.50"), currency="CAD")
    return TargetAlert(**{**base, **kw})


def _bid(**kw):
    base = dict(company="Wanstead", town="Wyoming", commodity="Corn",
                cash_bu=Decimal("6.74"), basis_bu=Decimal("2.05"),
                currency="CAD", capture_date=date(2026, 12, 22),
                delivery_month="July 2027")
    return CompanyBid(**{**base, **kw})


def test_trigger_matching_same_currency_only():
    assert target_hit(_alert(), _bid())
    assert not target_hit(_alert(), _bid(cash_bu=Decimal("6.49")))
    # CAD target never fires on a USD bid, however high (never blended)
    assert not target_hit(_alert(), _bid(currency="USD", cash_bu=Decimal("9.99")))
    assert not target_hit(_alert(), _bid(commodity="Soybeans"))
    assert target_hit(_alert(operator="<=", target_cash_bu=Decimal("7.00")), _bid())


def test_composition_company_town_dollars_capture_delivery():
    with patch.object(settings, "alert_unsubscribe_secret", "test-secret"):
        subject, body = compose_alert_email(_alert(), _bid())
    assert "Wanstead – Wyoming" in subject
    assert "6.74 CAD/bu" in subject
    assert "$6.74/bu CAD (+2.05/bu basis)" in body
    assert "Delivery: July 2027" in body
    assert "Bid captured: 2026-12-22" in body
    assert "Turn off this alert:" in body
    assert "Turn off all GrainBids price alerts:" in body
    assert "cents" not in body.casefold()


def test_unsubscribe_token_roundtrip_and_tamper():
    with patch.object(settings, "alert_unsubscribe_secret", "test-secret"):
        token = make_unsubscribe_token(org_id=ORG, rule_id=RULE)
        payload = verify_unsubscribe_token(token)
        assert payload == {"org": str(ORG), "rule": str(RULE)}
        all_token = make_unsubscribe_token(org_id=ORG, rule_id=None)
        assert verify_unsubscribe_token(all_token)["rule"] is None
        assert verify_unsubscribe_token(token + "x") is None
        assert verify_unsubscribe_token("not-a-token") is None
    # No secret configured: fail closed, no token minted or accepted
    with patch.object(settings, "alert_unsubscribe_secret", ""):
        assert make_unsubscribe_token(org_id=ORG, rule_id=RULE) is None
        assert verify_unsubscribe_token(token) is None


def test_missing_key_fails_closed_never_sends():
    sent = []
    with patch.object(settings, "alert_email_enabled", True), \
         patch.object(settings, "resend_api_key", ""), \
         patch.object(settings, "alert_email_from", "alerts@example.invalid"), \
         patch.object(settings, "alert_unsubscribe_secret", "test-secret"):
        result = send_alert_email(
            to="nobody@example.invalid", subject="s", body="b",
            transport=lambda payload: sent.append(payload),
        )
    assert result.status == "skipped"
    assert "RESEND_API_KEY" in result.reason
    assert sent == []


def test_send_only_when_fully_configured():
    sent = []
    with patch.object(settings, "alert_email_enabled", True), \
         patch.object(settings, "resend_api_key", "re_test_only"), \
         patch.object(settings, "alert_email_from", "alerts@example.invalid"), \
         patch.object(settings, "alert_unsubscribe_secret", "test-secret"):
        result = send_alert_email(
            to="nobody@example.invalid", subject="s", body="b",
            transport=lambda payload: sent.append(payload) or "msg_1",
        )
    assert result.status == "sent"
    assert result.provider_message_id == "msg_1"
    assert sent[0]["from"] == "alerts@example.invalid"
    assert sent[0]["to"] == ["nobody@example.invalid"]


def test_dedupe_key_stable_per_bid_capture():
    assert dedupe_key(_alert(), _bid()) == dedupe_key(_alert(), _bid())
    # New capture date or new cash price is a new email; same is not
    assert dedupe_key(_alert(), _bid()) != dedupe_key(
        _alert(), _bid(capture_date=date(2026, 12, 23)))
    assert dedupe_key(_alert(), _bid()) != dedupe_key(
        _alert(), _bid(cash_bu=Decimal("6.80")))
    assert dedupe_key(_alert(), _bid()) != dedupe_key(
        _alert(rule_id=uuid.uuid4()), _bid())
