from __future__ import annotations

from email.message import EmailMessage
import smtplib
import ssl

from app.core.config import settings

# Ports that speak TLS immediately (SMTPS) instead of STARTTLS.
# Resend's SMTP endpoint is smtp.resend.com:465 — a plain SMTP
# connect to an implicit-TLS port fails the handshake, so the
# port decides the client class.
IMPLICIT_TLS_PORTS = frozenset({465, 2465})


def _deliver(client: smtplib.SMTP, message: EmailMessage) -> None:
    if settings.alert_smtp_username and settings.alert_smtp_password:
        client.login(settings.alert_smtp_username, settings.alert_smtp_password)
    client.send_message(message)


def send_smtp_message(message: EmailMessage) -> None:
    """Send one message via the configured SMTP host.

    Ports 465/2465 connect with implicit TLS (``SMTP_SSL``);
    every other port connects plain and upgrades with STARTTLS
    when ``ALERT_SMTP_USE_TLS`` is set (the previous behaviour).
    """
    host = settings.alert_smtp_host
    if not host:
        raise RuntimeError("ALERT_SMTP_HOST is required for outbound email")

    context = ssl.create_default_context()
    port = settings.alert_smtp_port
    if port in IMPLICIT_TLS_PORTS:
        with smtplib.SMTP_SSL(host, port, context=context, timeout=20) as client:
            _deliver(client, message)
        return
    with smtplib.SMTP(host, port, timeout=20) as client:
        if settings.alert_smtp_use_tls:
            client.starttls(context=context)
        _deliver(client, message)
