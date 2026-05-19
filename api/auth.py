"""JWT authentication helpers for OCCP API.

Provides token creation/verification and FastAPI dependencies:
- ``get_current_user`` — returns username string (backward compat)
- ``get_current_user_payload`` — returns dict with sub, role (RBAC-aware)

Audit S-01 (THREAT_MODEL.md:83): supports RS256 (default) with PEM
keypair, plus HS256 backward-compat for legacy deployments.  Every
token now carries a ``jti`` UUID claim for future blocklist / revocation.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from config.settings import Settings
from security.jwt_keys import (
    generate_dev_keypair,
    load_private_key,
    load_public_key,
)

logger = logging.getLogger(__name__)

_bearer_scheme = HTTPBearer(auto_error=False)


def _resolve_rsa_keys(settings: Settings) -> tuple[Any, Any]:
    """Return (private_pem_or_key, public_pem_or_key) for RS256.

    Loads from configured paths when set; otherwise falls back to an
    ephemeral dev keypair (forbidden in production by the settings
    validator ``_require_rsa_keys_in_production``).
    """
    if settings.jwt_private_key_path and settings.jwt_public_key_path:
        private_key = load_private_key(settings.jwt_private_key_path)
        public_key = load_public_key(settings.jwt_public_key_path)
        return private_key, public_key

    # Dev/test fallback — ephemeral in-memory pair.
    private_pem, public_pem = generate_dev_keypair()
    return private_pem, public_pem


def create_access_token(
    subject: str,
    settings: Settings,
    *,
    extra: dict[str, Any] | None = None,
) -> str:
    """Mint a new JWT for *subject* (usually the username).

    Adds ``jti`` UUID for audit-trail / future blocklist support and a
    ``kid`` header when signing with RS256 (key rotation friendly).
    """
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
        "jti": str(uuid.uuid4()),
    }
    if extra:
        # Don't let callers clobber the jti we just minted.
        for k, v in extra.items():
            if k == "jti":
                continue
            payload[k] = v

    if settings.jwt_algorithm == "RS256":
        private_key, _ = _resolve_rsa_keys(settings)
        return jwt.encode(
            payload,
            private_key,
            algorithm="RS256",
            headers={"kid": settings.jwt_kid},
        )

    # HS256 backward-compat path.
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_token(token: str, settings: Settings) -> dict[str, Any]:
    """Decode and verify a JWT.  Raises HTTPException on failure."""
    try:
        if settings.jwt_algorithm == "RS256":
            _, public_key = _resolve_rsa_keys(settings)
            return jwt.decode(token, public_key, algorithms=["RS256"])

        # HS256 backward-compat path.
        return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expired",
        )
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {exc}",
        )


def _extract_payload(
    credentials: HTTPAuthorizationCredentials | None,
) -> dict[str, Any]:
    """Shared extraction logic for both dependency variants."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    from api.deps import get_state

    settings = get_state().settings
    payload = decode_token(credentials.credentials, settings)
    sub: str | None = payload.get("sub")
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing 'sub' claim",
        )
    return payload


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> str:
    """FastAPI dependency – returns the username (``sub`` claim).

    Backward-compatible: existing endpoints keep using this.
    """
    payload = _extract_payload(credentials)
    return payload["sub"]


async def get_current_user_payload(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> dict[str, Any]:
    """FastAPI dependency – returns full token payload (sub, role, etc.).

    Use this for RBAC-aware endpoints via ``PermissionChecker``.
    """
    payload = _extract_payload(credentials)
    # Ensure role is always present (default viewer for legacy tokens)
    if "role" not in payload:
        payload["role"] = "viewer"
    return payload
