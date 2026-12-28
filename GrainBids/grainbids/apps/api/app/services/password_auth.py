"""Self-hosted email+password auth ($0, no third party).

Built Dec 28, 2026 because Supabase Auth is quota-blocked until
Jan 17, 2027 and Adam declined spend. Credentials live in the
existing ``users`` table (``password_hash``, PBKDF2-HMAC-SHA256,
stdlib only); sessions are HS256 JWTs signed with
``AUTH_JWT_SECRET`` (falls back to the existing Supabase JWT
secret env so production works without a new secret, though
setting a dedicated one on Render is recommended).

Migration back to Supabase later: tokens carry ``iss=grainbids``
so they are distinguishable from GoTrue tokens forever; user rows
keep ``auth_user_id`` = the same UUID used as JWT ``sub``, so a
future Supabase user can be linked by email and ``auth_user_id``
repointed without touching org/subscription/alerts rows.
Password hashes cannot move to GoTrue — users would reset their
password once on migration (standard, honest path).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

from app.core.config import settings
from app.services.supabase_auth import verify_supabase_token

_ISSUER = "grainbids"
_PBKDF2_ITERATIONS = 600_000
ACCESS_TTL_SECONDS = 7 * 24 * 3600
REFRESH_TTL_SECONDS = 30 * 24 * 3600


def auth_secret() -> str:
    return settings.auth_jwt_secret or settings.supabase_jwt_secret


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS
    )
    return "pbkdf2_sha256${}${}${}".format(
        _PBKDF2_ITERATIONS,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        scheme, iterations, salt_b64, digest_b64 = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        expected = base64.b64decode(digest_b64)
        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            base64.b64decode(salt_b64),
            int(iterations),
        )
        return hmac.compare_digest(expected, actual)
    except Exception:
        return False


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _issue_token(user_id: str, email: str, token_type: str, ttl: int) -> str:
    now = int(time.time())
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = _b64url(
        json.dumps(
            {
                "iss": _ISSUER,
                "aud": "authenticated",
                "sub": user_id,
                "email": email,
                "type": token_type,
                "iat": now,
                "exp": now + ttl,
            }
        ).encode()
    )
    signature = hmac.new(
        auth_secret().encode("utf-8"),
        f"{header}.{payload}".encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{header}.{payload}.{_b64url(signature)}"


def issue_session(user_id: str, email: str) -> dict:
    """Session body in the same shape the web already consumes."""
    return {
        "access_token": _issue_token(user_id, email, "access", ACCESS_TTL_SECONDS),
        "refresh_token": _issue_token(user_id, email, "refresh", REFRESH_TTL_SECONDS),
        "expires_in": ACCESS_TTL_SECONDS,
        "user": {"id": user_id, "email": email},
    }


def verify_grainbids_token(token: str, token_type: str = "access") -> dict | None:
    secret = auth_secret()
    if not token or not secret:
        return None
    claims = verify_supabase_token(token, secret)
    if claims is None:
        return None
    if claims.get("iss") != _ISSUER or claims.get("type") != token_type:
        return None
    return claims


def verify_any_token(token: str) -> dict | None:
    """GrainBids self-hosted token first, then legacy Supabase."""
    claims = verify_grainbids_token(token)
    if claims is not None:
        return claims
    if settings.supabase_jwt_secret:
        return verify_supabase_token(token, settings.supabase_jwt_secret)
    return None
