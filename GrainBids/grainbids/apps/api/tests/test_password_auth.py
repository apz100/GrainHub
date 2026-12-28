"""Self-hosted free auth (Dec 28, 2026): hash, session, dual verify."""

from app.core.config import settings
from app.services.password_auth import (
    hash_password,
    issue_session,
    verify_any_token,
    verify_grainbids_token,
    verify_password,
)


def test_password_hash_roundtrip():
    stored = hash_password("correct horse battery")
    assert stored.startswith("pbkdf2_sha256$")
    assert "correct horse" not in stored
    assert verify_password("correct horse battery", stored)
    assert not verify_password("wrong password", stored)
    assert not verify_password("correct horse battery", None)


def test_session_token_verifies_and_refresh_is_separate(monkeypatch):
    monkeypatch.setattr(settings, "auth_jwt_secret", "test-secret")
    session = issue_session("user-123", "a@example.com")
    claims = verify_any_token(session["access_token"])
    assert claims["sub"] == "user-123"
    assert claims["iss"] == "grainbids"
    # Refresh token must not work as an access token.
    assert verify_any_token(session["refresh_token"]) is None
    refresh_claims = verify_grainbids_token(
        session["refresh_token"], token_type="refresh"
    )
    assert refresh_claims["sub"] == "user-123"


def test_tampered_token_rejected(monkeypatch):
    monkeypatch.setattr(settings, "auth_jwt_secret", "test-secret")
    token = issue_session("user-123", "a@example.com")["access_token"]
    assert verify_any_token(token[:-2] + "xx") is None
