"""Verify Supabase Auth (GoTrue) access tokens.

Supabase Auth issues HS256 JWTs signed with the project's JWT
secret. Verification is done here with the standard library only
(``hmac`` / ``hashlib`` / ``base64`` / ``json``) — no new
dependency — so the API can trust a Bearer token without ever
calling Supabase.

Rules:
- ``alg`` must be ``HS256``; anything else (including ``none``)
  is rejected.
- The signature must match HMAC-SHA256(secret, ``header.payload``).
- ``exp`` must be in the future (30s leeway for clock skew).
- ``aud`` must be ``authenticated`` when present (GoTrue sets it).
- ``sub`` (the Supabase user id) is required; it is the key that
  links the token to a ``users.auth_user_id`` row.

Returns the claims dict on success, None on any failure. Nothing
here ever raises for a bad token — callers map None to 401.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time


def _b64url_decode(segment: str) -> bytes:
    padded = segment + "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def verify_supabase_token(token: str, secret: str) -> dict | None:
    """Verify a Supabase GoTrue access token. None when unverifiable."""
    if not token or not secret:
        return None
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header_b64, payload_b64, signature_b64 = parts
        header = json.loads(_b64url_decode(header_b64))
        if header.get("alg") != "HS256":
            return None
        expected = hmac.new(
            secret.encode("utf-8"),
            f"{header_b64}.{payload_b64}".encode("ascii"),
            hashlib.sha256,
        ).digest()
        try:
            provided = _b64url_decode(signature_b64)
        except Exception:
            return None
        if not hmac.compare_digest(expected, provided):
            return None
        claims = json.loads(_b64url_decode(payload_b64))
        if not isinstance(claims, dict):
            return None
        if not claims.get("sub"):
            return None
        exp = claims.get("exp")
        if exp is not None and int(exp) < int(time.time()) - 30:
            return None
        aud = claims.get("aud")
        if aud is not None and aud != "authenticated":
            return None
        return claims
    except Exception:
        return None
