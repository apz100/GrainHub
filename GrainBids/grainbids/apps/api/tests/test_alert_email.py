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


# --- Part 2 (2026-12-23): dispatch + evaluator wiring + unsubscribe ---

from datetime import datetime, timezone  # noqa: E402

from app.services.alert_email import dispatch_alert_email  # noqa: E402


class _Result:
    def __init__(self, first=None, scalars=None):
        self._first, self._scalars = first, list(scalars or [])

    def first(self):
        return self._first

    def scalars(self):
        return self

    def all(self):
        return list(self._scalars)


class _DispatchDb:
    """In-memory notification_logs for dispatch tests."""

    def __init__(self):
        self.added, self.commits = [], 0

    def execute(self, stmt):
        text = str(stmt)
        assert "notification_logs" in text, text[:120]
        params = stmt.compile().params.values()
        sent = [o.payload_json for o in self.added
                if o.status == "sent" and o.recipient in params]
        return _Result(scalars=sent)

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        self.commits += 1


def _configured():
    return patch.multiple(
        settings,
        alert_email_enabled=True,
        resend_api_key="re_test_only",
        alert_email_from="alerts@example.invalid",
        alert_unsubscribe_secret="test-secret",
    )


def test_dispatch_sends_once_then_dedupes():
    db, sent = _DispatchDb(), []
    with _configured():
        first = dispatch_alert_email(
            db, alert=_alert(), bid=_bid(),
            recipients=["a@example.invalid", "b@example.invalid"],
            transport=lambda p: sent.append(p) or "msg_1",
        )
        second = dispatch_alert_email(
            db, alert=_alert(), bid=_bid(),
            recipients=["a@example.invalid", "b@example.invalid"],
            transport=lambda p: sent.append(p) or "msg_2",
        )
    assert [r.status for r in first] == ["sent", "sent"]
    assert [r.status for r in second] == ["deduped", "deduped"]
    assert len(sent) == 2  # one per recipient, never repeated
    assert "Wanstead – Wyoming" in sent[0]["subject"]
    assert "$6.74/bu CAD (+2.05/bu basis)" in sent[0]["text"]
    assert "Bid captured: 2026-12-22" in sent[0]["text"]
    assert "Delivery: July 2027" in sent[0]["text"]
    assert [o.status for o in db.added] == ["sent", "sent"]


def test_dispatch_missing_key_or_disabled_sends_nothing_logs_skipped():
    for overrides in (
        dict(resend_api_key=""),
        dict(alert_email_enabled=False),
        dict(alert_email_from=""),
        dict(alert_unsubscribe_secret=""),
    ):
        db, sent = _DispatchDb(), []
        base = dict(alert_email_enabled=True, resend_api_key="re_test_only",
                    alert_email_from="alerts@example.invalid",
                    alert_unsubscribe_secret="test-secret")
        with patch.multiple(settings, **{**base, **overrides}):
            results = dispatch_alert_email(
                db, alert=_alert(), bid=_bid(),
                recipients=["a@example.invalid"],
                transport=lambda p: sent.append(p),
            )
        assert [r.status for r in results] == ["skipped"], overrides
        assert sent == []
        assert [o.status for o in db.added] == ["skipped"]
        # A skipped attempt must not dedupe-block a later real send.
        with _configured():
            retry = dispatch_alert_email(
                db, alert=_alert(), bid=_bid(),
                recipients=["a@example.invalid"],
                transport=lambda p: sent.append(p) or "msg_1",
            )
        assert [r.status for r in retry] == ["sent"]


def test_dispatch_no_recipients_and_transport_failure_never_raise():
    db = _DispatchDb()
    with _configured():
        assert dispatch_alert_email(
            db, alert=_alert(), bid=_bid(), recipients=[]
        )[0].status == "skipped"

        def boom(payload):
            raise RuntimeError("provider down")

        results = dispatch_alert_email(
            db, alert=_alert(), bid=_bid(),
            recipients=["a@example.invalid"], transport=boom,
        )
    assert [r.status for r in results] == ["failed"]
    assert db.added[-1].status == "failed"


def test_unsubscribe_route_no_login_idempotent():
    from types import SimpleNamespace

    from app.api.routes.alerts import unsubscribe_alerts

    rule = SimpleNamespace(id=RULE, org_id=ORG, is_active=True)
    db = _DispatchDb()
    db.execute = lambda stmt: _Result(scalars=[rule])
    with patch.object(settings, "alert_unsubscribe_secret", "test-secret"):
        token = make_unsubscribe_token(org_id=ORG, rule_id=RULE)
        first = unsubscribe_alerts(token=token, db=db)
        second = unsubscribe_alerts(token=token, db=db)  # idempotent
        try:
            unsubscribe_alerts(token=token + "x", db=db)
            raise AssertionError("tampered token accepted")
        except Exception as exc:
            assert getattr(exc, "status_code", None) == 400
    assert first == second == {"unsubscribed": 1, "scope": "one alert"}
    assert rule.is_active is False


def test_evaluator_wires_real_bid_trigger_to_email():
    """End to end: cash target hit on a real CAD bid -> composed email
    via fake transport; a regional-average row and a currency-less
    row create alerts but never email."""
    from app.models.alert_rule import AlertRule
    from app.models.normalized_price import NormalizedPrice
    from app.models.price_snapshot import PriceSnapshot
    from app.models.source import Source
    from app.services.alert_evaluator import evaluate_alert_rules_for_snapshot

    org, snap_id = ORG, uuid.uuid4()
    rule = AlertRule(
        id=RULE, org_id=org, rule_type="cash_price_bu",
        threshold_value=Decimal("6.50"), comparison_operator=">=",
        location=None, delivery_months_json=None, saved_search_id=None,
        commodity_id=None, is_active=True,
    )

    def row(**kw):
        base = dict(snapshot_id=snap_id, location="Wyoming",
                    commodity_name="Corn", source_name="Wanstead",
                    delivery_label="July 2027", basis=Decimal("2.05"),
                    cash_price_bu=Decimal("6.74"), currency="CAD",
                    price_kind="cash_bid", composite_key=uuid.uuid4().hex)
        return NormalizedPrice(**{**base, **kw})

    rows = [
        row(),
        row(price_kind="regional_average", location="Ontario"),
        row(currency=None, location="Nowhere"),
    ]
    snapshot = PriceSnapshot(
        id=snap_id, source_id=uuid.uuid4(), commodity_id=uuid.uuid4(),
        captured_at=datetime(2026, 12, 22, tzinfo=timezone.utc),
    )
    source = Source(id=snapshot.source_id, org_id=org, name="Test")

    class Db(_DispatchDb):
        def execute(self, stmt):
            text = str(stmt)
            if "notification_logs" in text:
                return super().execute(stmt)
            if "users" in text:
                return _Result(scalars=["a@example.invalid"])
            if "price_snapshots" in text:
                return _Result(first=(snapshot, source))
            if "alert_rules" in text:
                return _Result(scalars=[rule])
            if "normalized_prices" in text:
                return _Result(scalars=rows)
            if "alerts" in text:
                return _Result(first=None)
            raise AssertionError(text[:120])

    db, sent = Db(), []
    with _configured():
        result = evaluate_alert_rules_for_snapshot(
            db, snapshot_id=snap_id,
            email_transport=lambda p: sent.append(p) or "msg_1",
        )
    assert result.created_alerts == 3
    assert result.emails_sent == 1 and result.emails_skipped == 0
    assert len(sent) == 1
    assert "Wanstead – Wyoming" in sent[0]["subject"]
    assert "$6.74/bu CAD (+2.05/bu basis)" in sent[0]["text"]
    assert "Bid captured: 2026-12-22" in sent[0]["text"]

    # Unconfigured (today's real state): trigger logs skipped, no send.
    db2, sent2 = Db(), []
    with patch.multiple(settings, alert_email_enabled=False,
                        resend_api_key="", alert_email_from="",
                        alert_unsubscribe_secret=""):
        result2 = evaluate_alert_rules_for_snapshot(
            db2, snapshot_id=snap_id,
            email_transport=lambda p: sent2.append(p),
        )
    assert result2.emails_sent == 0 and result2.emails_skipped == 1
    assert sent2 == []
