"""RSA keypair loader & dev-fallback generator for JWT RS256 signing.

Loads PEM-encoded RSA private/public keys from disk (typically Docker
secret mounts at ``/run/secrets/jwt_*.pem``).  When no key path is
configured (development/test), :func:`generate_dev_keypair` produces an
ephemeral in-memory pair so the API still boots — production refuses to
start without explicit keys (see ``config.settings.Settings``).

References
----------
- Audit S-01 (THREAT_MODEL.md:83): HS256 → RS256 migration.
- ``cryptography>=44`` already declared in ``pyproject.toml:41``.
"""

from __future__ import annotations

import logging
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

logger = logging.getLogger(__name__)

# Module-level dev keypair cache so the same key is reused across calls
# within one process (avoids "token signed by previous run" rejections).
_DEV_KEYPAIR_CACHE: tuple[str, str] | None = None

_RSA_KEY_SIZE = 2048
_RSA_PUBLIC_EXPONENT = 65537


def load_private_key(path: str | None) -> rsa.RSAPrivateKey | None:
    """Load a PEM-encoded RSA private key from *path*.

    Returns ``None`` if *path* is falsy (caller decides whether that is an
    error or a dev-fallback trigger).  Raises ``FileNotFoundError`` /
    ``ValueError`` if the path is provided but unreadable / malformed.
    """
    if not path:
        return None
    key_path = Path(path)
    if not key_path.is_file():
        raise FileNotFoundError(f"JWT private key not found: {path}")

    pem_bytes = key_path.read_bytes()
    private_key = serialization.load_pem_private_key(pem_bytes, password=None)
    if not isinstance(private_key, rsa.RSAPrivateKey):
        raise ValueError(
            f"JWT private key at {path} is not an RSA key "
            f"(got {type(private_key).__name__})"
        )
    return private_key


def load_public_key(path: str | None) -> rsa.RSAPublicKey | None:
    """Load a PEM-encoded RSA public key from *path*.

    Accepts both ``PUBLIC KEY`` (SubjectPublicKeyInfo) and
    ``RSA PUBLIC KEY`` (PKCS#1) framings via
    :func:`serialization.load_pem_public_key`.
    """
    if not path:
        return None
    key_path = Path(path)
    if not key_path.is_file():
        raise FileNotFoundError(f"JWT public key not found: {path}")

    pem_bytes = key_path.read_bytes()
    public_key = serialization.load_pem_public_key(pem_bytes)
    if not isinstance(public_key, rsa.RSAPublicKey):
        raise ValueError(
            f"JWT public key at {path} is not an RSA key "
            f"(got {type(public_key).__name__})"
        )
    return public_key


def generate_dev_keypair() -> tuple[str, str]:
    """Generate an ephemeral RSA-2048 keypair for development / tests.

    Cached at module level so repeated calls within one process return the
    same PEM strings — tokens minted earlier in the run remain verifiable.

    Returns
    -------
    tuple[str, str]
        ``(private_pem, public_pem)`` — both PEM-encoded UTF-8 strings.

    Warnings
    --------
    NEVER use in production.  ``config.settings.Settings`` raises in
    production when ``jwt_algorithm == "RS256"`` and no key path is set.
    """
    global _DEV_KEYPAIR_CACHE
    if _DEV_KEYPAIR_CACHE is not None:
        return _DEV_KEYPAIR_CACHE

    private_key = rsa.generate_private_key(
        public_exponent=_RSA_PUBLIC_EXPONENT,
        key_size=_RSA_KEY_SIZE,
    )

    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")

    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")

    logger.warning(
        "jwt_keys: generated EPHEMERAL dev keypair — tokens reset on process restart"
    )
    _DEV_KEYPAIR_CACHE = (private_pem, public_pem)
    return _DEV_KEYPAIR_CACHE


def reset_dev_keypair_cache() -> None:
    """Test helper — clear the dev keypair cache between test cases."""
    global _DEV_KEYPAIR_CACHE
    _DEV_KEYPAIR_CACHE = None
