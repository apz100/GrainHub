"""Target-alert email path, Resend-ready and fail-closed (2026-12-22).

Part 1 of alerts email wiring. Nothing here can send today: there is
no Resend account or key yet (Adam's steps), and ``send_alert_email``
no-ops with a clear log line unless every required setting is present:

- ``RESEND_API_KEY``        -- Resend API key (env/vault only, never git)
- ``ALERT_EMAIL_FROM``      -- sender identity Adam must confirm
                               (reports@grainbids.com was proposed for
                               the daily report; alerts may want the
                               same sender or a different one -- that
                               choice is Adam's, not made here)
- ``ALERT_EMAIL_ENABLED``   -- master switch, default off
- ``ALERT_UNSUBSCRIBE_SECRET`` -- HMAC secret for unsubscribe tokens
- ``ALERT_PUBLIC_BASE_URL`` -- base for unsubscribe links

Every price in an alert email is a real company bid shown as
Company – Town, dollars per bushel, one currency (CAD/USD never
blended -- a bid in a different currency than the target never
fires), with capture date and delivery month. Dedupe is by
(rule, company, town, commodity, delivery, capture date, cash) so
the same alert does not email repeatedly for the same bid/capture.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.core.config import settings

logger = logging.getLogger(__name__)

RESEND_API_URL = "https://api.resend.com/emails"


@dataclass(frozen=True)
class TargetAlert:
    rule_id: uuid.UUID
    org_id: uuid.UUID
    commodity: str
    target_cash_bu: Decimal
    currency: str  # CAD | USD -- the target's currency, never blended
    operator: str = ">="


@dataclass(frozen=True)
class CompanyBid:
    company: str
    town: str
    commodity: str
    cash_bu: Decimal
    basis_bu: Decimal | None
    currency: str  # CAD | USD
    capture_date: date
    delivery_month: str


def target_hit(alert: TargetAlert, bid: CompanyBid) -> bool:
    """True only when the bid is the same commodity AND same currency
    as the target and the cash price crosses the target."""
    if alert.commodity.strip().casefold() != bid.commodity.strip().casefold():
        return False
    if alert.currency.strip().upper() != bid.currency.strip().upper():
        return False  # CAD/USD never blended
    if alert.operator == ">=":
        return bid.cash_bu >= alert.target_cash_bu
    if alert.operator == ">":
        return bid.cash_bu > alert.target_cash_bu
    if alert.operator == "<=":
        return bid.cash_bu <= alert.target_cash_bu
    if alert.operator == "<":
        return bid.cash_bu < alert.target_cash_bu
    return False


def dedupe_key(alert: TargetAlert, bid: CompanyBid) -> str:
    """Stable key for one (rule, bid, capture) -- re-running ingestion
    for the same capture produces the same key, so no repeat email."""
    raw = "|".join(
        [
            str(alert.rule_id),
            bid.company.strip().casefold(),
            bid.town.strip().casefold(),
            bid.commodity.strip().casefold(),
            bid.delivery_month.strip().casefold(),
            bid.capture_date.isoformat(),
            f"{bid.cash_bu:.4f}",
            bid.currency.strip().upper(),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------
# Unsubscribe tokens (signed, no login required)
# ------------------------------------------------------------------

def _secret() -> bytes | None:
    secret = (settings.alert_unsubscribe_secret or "").strip()
    return secret.encode("utf-8") if secret else None


def make_unsubscribe_token(*, org_id: uuid.UUID, rule_id: uuid.UUID | None) -> str | None:
    """Signed token disabling one rule (rule_id set) or all of the
    org's alerts (rule_id None). None when no secret is configured --
    fail closed rather than mint an unsigned link."""
    secret = _secret()
    if secret is None:
        logger.warning("alert email: ALERT_UNSUBSCRIBE_SECRET unset; no unsubscribe token minted")
        return None
    payload = {"org": str(org_id), "rule": str(rule_id) if rule_id else None}
    body = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ).decode("ascii").rstrip("=")
    sig = hmac.new(secret, body.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def verify_unsubscribe_token(token: str) -> dict | None:
    """Payload dict for a valid token, else None (tampered/unsigned/
    no secret configured)."""
    secret = _secret()
    if secret is None or not token or "." not in token:
        return None
    body, _, sig = token.partition(".")
    expected = hmac.new(secret, body.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        padded = body + "=" * (-len(body) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
        uuid.UUID(payload["org"])
        if payload.get("rule"):
            uuid.UUID(payload["rule"])
    except (ValueError, KeyError, TypeError):
        return None
    return payload


def unsubscribe_url(*, org_id: uuid.UUID, rule_id: uuid.UUID | None) -> str | None:
    token = make_unsubscribe_token(org_id=org_id, rule_id=rule_id)
    if token is None:
        return None
    base = (settings.alert_public_base_url or "https://grainbids.com").rstrip("/")
    return f"{base}/api/alerts/unsubscribe?token={token}"


# ------------------------------------------------------------------
# Composition
# ------------------------------------------------------------------

def compose_alert_email(alert: TargetAlert, bid: CompanyBid) -> tuple[str, str]:
    """(subject, plain-text body). Draft copy for Adam's approval
    before this ever sends; sender identity/footer flagged in the
    branch report, not silently decided."""
    basis = (
        f"{bid.basis_bu:+.2f}/bu basis" if bid.basis_bu is not None else "basis not shown"
    )
    subject = (
        f"GrainBids alert: {bid.commodity} {bid.cash_bu:.2f} {bid.currency}/bu "
        f"at {bid.company} – {bid.town}"
    )
    one = unsubscribe_url(org_id=alert.org_id, rule_id=alert.rule_id)
    all_ = unsubscribe_url(org_id=alert.org_id, rule_id=None)
    lines = [
        f"Your {bid.commodity} target of {alert.target_cash_bu:.2f} "
        f"{alert.currency}/bu was hit.",
        "",
        f"{bid.company} – {bid.town}",
        f"Cash bid: ${bid.cash_bu:.2f}/bu {bid.currency} ({basis})",
        f"Delivery: {bid.delivery_month}",
        f"Bid captured: {bid.capture_date.isoformat()}",
        "",
        "Confirm the bid with the buyer before hauling -- bids change.",
        "",
        "— GrainBids (grainbids.com)",
    ]
    if one:
        lines.append(f"Turn off this alert: {one}")
    if all_:
        lines.append(f"Turn off all GrainBids price alerts: {all_}")
    return subject, "\n".join(lines)


# ------------------------------------------------------------------
# Send (Resend-ready, fail-closed)
# ------------------------------------------------------------------

@dataclass(frozen=True)
class SendResult:
    status: str  # "sent" | "skipped"
    reason: str | None = None
    provider_message_id: str | None = None


def missing_send_config() -> list[str]:
    missing = []
    if not settings.alert_email_enabled:
        missing.append("ALERT_EMAIL_ENABLED")
    if not (settings.resend_api_key or "").strip():
        missing.append("RESEND_API_KEY")
    if not (settings.alert_email_from or "").strip():
        missing.append("ALERT_EMAIL_FROM")
    if not (settings.alert_unsubscribe_secret or "").strip():
        missing.append("ALERT_UNSUBSCRIBE_SECRET")
    return missing


def send_alert_email(
    *, to: str, subject: str, body: str, transport=None
) -> SendResult:
    """Send via Resend, or skip with a clear log when unconfigured.

    Never raises for missing config and never sends without a key,
    a confirmed sender, the master switch, and an unsubscribe
    secret. ``transport`` is injectable for tests; the default posts
    to the Resend API with the env key (never hardcoded)."""
    missing = missing_send_config()
    if missing:
        reason = f"alert email not configured (missing {', '.join(missing)}); not sent"
        logger.warning("alert email skipped: %s", reason)
        return SendResult(status="skipped", reason=reason)
    payload = {
        "from": settings.alert_email_from,
        "to": [to],
        "subject": subject,
        "text": body,
    }
    if transport is None:
        transport = _resend_transport
    message_id = transport(payload)
    return SendResult(status="sent", provider_message_id=message_id)


def _resend_transport(payload: dict) -> str | None:  # pragma: no cover - live only
    import requests

    response = requests.post(
        RESEND_API_URL,
        json=payload,
        headers={"Authorization": f"Bearer {settings.resend_api_key}"},
        timeout=20,
    )
    response.raise_for_status()
    return response.json().get("id")


def already_emailed(
    db, *, org_id: uuid.UUID, key: str, recipient: str | None = None
) -> bool:
    """Dedupe against notification_logs payloads written by
    ``dispatch_alert_email`` (payload_json={'dedupe_key': key, ...}).
    Only ``sent`` rows count, so a skipped (unconfigured) attempt
    never blocks a later real send. Per-recipient when given."""
    from sqlalchemy import select

    from app.models.notification_log import NotificationLog

    query = select(NotificationLog.payload_json).where(
        NotificationLog.org_id == org_id,
        NotificationLog.channel == "email",
        NotificationLog.status == "sent",
    )
    if recipient is not None:
        query = query.where(NotificationLog.recipient == recipient)
    rows = db.execute(query).scalars().all()
    return any((row or {}).get("dedupe_key") == key for row in rows)


@dataclass(frozen=True)
class DispatchResult:
    status: str  # "sent" | "skipped" | "deduped" | "failed"
    reason: str | None = None
    dedupe_key: str | None = None


def dispatch_alert_email(
    db,
    *,
    alert: TargetAlert,
    bid: CompanyBid,
    recipients: list[str],
    alert_id: uuid.UUID | None = None,
    transport=None,
) -> list[DispatchResult]:
    """Evaluator entry point (part 2, 2026-12-23): compose + send one
    triggered target alert to each recipient, deduped per recipient,
    every outcome logged to notification_logs.

    Fail-closed: with Resend unconfigured/disabled (today's state --
    no account/key/sender confirmed yet) ``send_alert_email`` skips,
    a ``skipped`` log row records why, and nothing is sent. A
    transport exception is logged ``failed`` per recipient and never
    raised, so email can never fail an ingestion run.
    """
    from app.models.notification_log import NotificationLog

    key = dedupe_key(alert, bid)
    subject, body = compose_alert_email(alert, bid)
    results: list[DispatchResult] = []
    clean = sorted({r.strip() for r in recipients if r and r.strip()})
    if not clean:
        logger.warning("alert email: no recipients for org %s; not sent", alert.org_id)
        return [DispatchResult(status="skipped", reason="no recipients", dedupe_key=key)]
    for recipient in clean:
        if already_emailed(db, org_id=alert.org_id, key=key, recipient=recipient):
            results.append(DispatchResult(status="deduped", dedupe_key=key))
            continue
        try:
            sent = send_alert_email(
                to=recipient, subject=subject, body=body, transport=transport
            )
        except Exception as exc:  # transport/provider failure: log, never raise
            logger.warning("alert email failed for %s: %s", recipient, exc)
            db.add(
                NotificationLog(
                    org_id=alert.org_id,
                    alert_id=alert_id,
                    channel="email",
                    recipient=recipient,
                    status="failed",
                    error_message=str(exc)[:2000],
                    payload_json={"dedupe_key": key, "subject": subject},
                )
            )
            results.append(
                DispatchResult(status="failed", reason=str(exc), dedupe_key=key)
            )
            continue
        db.add(
            NotificationLog(
                org_id=alert.org_id,
                alert_id=alert_id,
                channel="email",
                recipient=recipient,
                status=sent.status,
                provider_message_id=sent.provider_message_id,
                error_message=sent.reason,
                payload_json={"dedupe_key": key, "subject": subject},
            )
        )
        results.append(
            DispatchResult(status=sent.status, reason=sent.reason, dedupe_key=key)
        )
    db.commit()
    return results
