"""HMAC-SHA256 signed dispatch flag for Brain identity proof.

Closes the prompt-injection bypass at ``policy_engine/guards.py:122-138``
where any payload with ``metadata.brain_dispatched=True`` would skip the
PromptInjection scan on ``metadata/plan/capabilities``. With this module
the flag becomes cryptographically authenticated:

  - ``sign_dispatch`` produces a hex HMAC over ``task_id:agent:timestamp``.
  - ``verify_dispatch`` checks the signature with constant-time compare
    (``hmac.compare_digest``) and enforces a replay window.
  - ``build_dispatch_metadata`` returns the full metadata dict that the
    Brain orchestrator embeds into ``Task.metadata``.

Secret source: ``config.settings.settings.dispatch_hmac_secret``.
Behaviour when secret is missing:
  - Development (``settings.is_production == False``): logs a warning and
    degrades to signature=``"dev-no-secret"``. The guard treats this as
    *no signature* and falls back to the dev-mode skip (with warning).
  - Production: ``raise RuntimeError`` — startup misconfiguration.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
from typing import Any

logger = logging.getLogger(__name__)

# Sentinel returned by sign_dispatch when running in dev mode without a
# configured secret. verify_dispatch always rejects this value.
DEV_NO_SECRET_SENTINEL = "dev-no-secret"

# Default replay window for verify_dispatch (seconds).
DEFAULT_MAX_AGE_SECONDS = 300


def _get_secret() -> tuple[str | None, bool]:
    """Return ``(secret, is_production)`` from settings.

    Uses a defensive ``getattr`` so we do not crash if settings has not
    yet been migrated to expose ``dispatch_hmac_secret`` (Agent A's task).
    """
    try:
        from config.settings import get_settings

        settings = get_settings()
    except Exception as exc:  # pragma: no cover - settings always importable
        logger.error("dispatch_signer: failed to load settings: %s", exc)
        return None, False

    secret = getattr(settings, "dispatch_hmac_secret", None)
    is_prod = bool(getattr(settings, "is_production", False))
    if isinstance(secret, str) and secret.strip() == "":
        secret = None
    return secret, is_prod


def _compute_hmac(secret: str, task_id: str, agent: str, timestamp: int) -> str:
    """Compute the HMAC-SHA256 hex digest over the canonical payload."""
    msg = f"{task_id}:{agent}:{timestamp}".encode("utf-8")
    key = secret.encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def sign_dispatch(task_id: str, agent: str, timestamp: int) -> str:
    """Sign a dispatch tuple and return the hex HMAC-SHA256 signature.

    Args:
        task_id: unique task identifier (e.g. ``Task.id``).
        agent: dispatcher identity (typically ``"brain"``).
        timestamp: Unix seconds at signing time.

    Returns:
        Hex digest signature, or the dev sentinel if no secret is set
        and the environment is non-production.

    Raises:
        RuntimeError: in production when ``dispatch_hmac_secret`` is unset.
    """
    secret, is_prod = _get_secret()
    if not secret:
        if is_prod:
            raise RuntimeError(
                "dispatch_signer: OCCP_DISPATCH_HMAC_SECRET is unset in "
                "production. Refusing to sign dispatch flag — fix config."
            )
        logger.warning(
            "dispatch_signer: dispatch_hmac_secret is unset (dev mode). "
            "Using dev sentinel; guard will fall back to dev-skip behavior."
        )
        return DEV_NO_SECRET_SENTINEL
    return _compute_hmac(secret, task_id, agent, timestamp)


def verify_dispatch(
    signature: str,
    task_id: str,
    agent: str,
    timestamp: int,
    max_age_seconds: int = DEFAULT_MAX_AGE_SECONDS,
) -> bool:
    """Verify an HMAC dispatch signature with replay protection.

    Returns ``False`` (never raises) on any failure mode:
      - signature missing / dev sentinel / wrong type
      - secret unset (we cannot verify, so deny)
      - HMAC mismatch (constant-time compare)
      - timestamp outside the replay window ``[now-max_age, now+max_age]``

    Args:
        signature: hex digest produced by :func:`sign_dispatch`.
        task_id: same ``task_id`` used at signing time.
        agent: same ``agent`` used at signing time.
        timestamp: same Unix seconds used at signing time.
        max_age_seconds: max accepted age (also bounds future-skew). Default 300s.
    """
    if not isinstance(signature, str) or not signature:
        return False
    if signature == DEV_NO_SECRET_SENTINEL:
        return False
    if not isinstance(task_id, str) or not isinstance(agent, str):
        return False
    if not isinstance(timestamp, int):
        return False

    secret, _ = _get_secret()
    if not secret:
        # No secret → cannot verify; refuse rather than allow bypass.
        logger.warning(
            "dispatch_signer.verify_dispatch: no secret configured; "
            "rejecting signature verification."
        )
        return False

    # Replay-protection: reject too-old or too-far-future timestamps.
    now = int(time.time())
    age = now - timestamp
    if age > max_age_seconds or age < -max_age_seconds:
        return False

    expected = _compute_hmac(secret, task_id, agent, timestamp)
    # Constant-time compare to avoid HMAC timing leaks.
    return hmac.compare_digest(expected, signature)


def build_dispatch_metadata(task_id: str, agent: str) -> dict[str, Any]:
    """Build the ``Task.metadata`` fragment proving Brain identity.

    The returned dict is intended to be merged into existing metadata::

        task.metadata = {**existing, **build_dispatch_metadata(task_id, "brain")}

    Keys:
        - ``brain_dispatched``: ``True`` — legacy flag for log/UX use.
        - ``dispatch_signature``: hex HMAC (or dev sentinel).
        - ``dispatch_timestamp``: Unix seconds (int).
        - ``dispatch_agent``: signer identity.
    """
    timestamp = int(time.time())
    signature = sign_dispatch(task_id=task_id, agent=agent, timestamp=timestamp)
    return {
        "brain_dispatched": True,
        "dispatch_signature": signature,
        "dispatch_timestamp": timestamp,
        "dispatch_agent": agent,
    }


__all__ = [
    "DEV_NO_SECRET_SENTINEL",
    "DEFAULT_MAX_AGE_SECONDS",
    "sign_dispatch",
    "verify_dispatch",
    "build_dispatch_metadata",
]
