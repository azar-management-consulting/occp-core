"""RS256 JWT migration tests (audit S-01 / THREAT_MODEL.md:83).

Covers:
- RS256 sign + verify round-trip
- Token expiry enforcement under RS256
- Wrong public key rejects token (key separation guarantee)
- HS256 backward-compatibility when no RSA keys configured
- Algorithm switch logic (HS256 ↔ RS256) via settings
- Loading keys from disk paths (PEM files)
"""

from __future__ import annotations

import time
from pathlib import Path

import jwt
import pytest

from api.auth import create_access_token, decode_token
from config.settings import Settings
from security.jwt_keys import (
    generate_dev_keypair,
    load_private_key,
    load_public_key,
    reset_dev_keypair_cache,
)


@pytest.fixture(autouse=True)
def _clear_dev_keypair_cache() -> None:
    """Each test gets a fresh dev keypair where applicable."""
    reset_dev_keypair_cache()
    yield
    reset_dev_keypair_cache()


@pytest.fixture
def keypair_files(tmp_path: Path) -> tuple[Path, Path]:
    """Write a fresh RSA-2048 keypair to ``tmp_path`` and return paths."""
    private_pem, public_pem = generate_dev_keypair()
    priv_path = tmp_path / "jwt_private.pem"
    pub_path = tmp_path / "jwt_public.pem"
    priv_path.write_text(private_pem)
    pub_path.write_text(public_pem)
    # Reset cache so subsequent generate_dev_keypair() calls inside the
    # tested code path don't reuse this fixture's pair unintentionally.
    reset_dev_keypair_cache()
    return priv_path, pub_path


@pytest.fixture
def rs256_settings(keypair_files: tuple[Path, Path]) -> Settings:
    priv_path, pub_path = keypair_files
    return Settings(
        jwt_algorithm="RS256",
        jwt_private_key_path=str(priv_path),
        jwt_public_key_path=str(pub_path),
        jwt_kid="occp-test-kid",
        jwt_expire_minutes=60,
        occp_env="development",
    )


@pytest.fixture
def hs256_settings() -> Settings:
    return Settings(
        jwt_algorithm="HS256",
        jwt_secret="test-secret-key-for-unit-tests!!",
        jwt_expire_minutes=60,
        occp_env="development",
    )


def test_rs256_sign_and_verify_roundtrip(rs256_settings: Settings) -> None:
    """A token signed with RS256 decodes correctly via the configured public key."""
    token = create_access_token("alice", rs256_settings, extra={"role": "admin"})

    # Header must declare RS256 + the kid for rotation support
    header = jwt.get_unverified_header(token)
    assert header["alg"] == "RS256"
    assert header["kid"] == "occp-test-kid"

    payload = decode_token(token, rs256_settings)
    assert payload["sub"] == "alice"
    assert payload["role"] == "admin"
    assert "jti" in payload  # audit-trail UUID
    assert "exp" in payload and "iat" in payload


def test_rs256_token_expiry(rs256_settings: Settings, keypair_files: tuple[Path, Path]) -> None:
    """Expired RS256 tokens raise 401 via decode_token."""
    from fastapi import HTTPException

    priv_path, _ = keypair_files
    private_pem = priv_path.read_text()

    expired_payload = {
        "sub": "eve",
        "iat": int(time.time()) - 120,
        "exp": int(time.time()) - 60,
        "jti": "expired-token-jti",
    }
    expired_token = jwt.encode(
        expired_payload,
        private_pem,
        algorithm="RS256",
        headers={"kid": rs256_settings.jwt_kid},
    )

    with pytest.raises(HTTPException) as exc_info:
        decode_token(expired_token, rs256_settings)
    assert exc_info.value.status_code == 401
    assert "expired" in str(exc_info.value.detail).lower()


def test_rs256_wrong_public_key_rejects(
    rs256_settings: Settings, tmp_path: Path
) -> None:
    """A token signed with key A must NOT verify against key B."""
    from fastapi import HTTPException

    token = create_access_token("mallory", rs256_settings)

    # Generate a completely independent keypair and point settings at it
    reset_dev_keypair_cache()
    other_priv_pem, other_pub_pem = generate_dev_keypair()
    other_priv = tmp_path / "other_private.pem"
    other_pub = tmp_path / "other_public.pem"
    other_priv.write_text(other_priv_pem)
    other_pub.write_text(other_pub_pem)

    attacker_settings = Settings(
        jwt_algorithm="RS256",
        jwt_private_key_path=str(other_priv),
        jwt_public_key_path=str(other_pub),
        jwt_kid=rs256_settings.jwt_kid,
        jwt_expire_minutes=60,
        occp_env="development",
    )

    with pytest.raises(HTTPException) as exc_info:
        decode_token(token, attacker_settings)
    assert exc_info.value.status_code == 401


def test_hs256_backward_compat_when_no_rsa_keys(hs256_settings: Settings) -> None:
    """HS256 keeps working unchanged for existing deployments."""
    token = create_access_token("legacy_user", hs256_settings)

    header = jwt.get_unverified_header(token)
    assert header["alg"] == "HS256"

    payload = decode_token(token, hs256_settings)
    assert payload["sub"] == "legacy_user"
    assert "jti" in payload  # jti must be present under HS256 too


def test_jwt_algorithm_switches_correctly(
    rs256_settings: Settings, hs256_settings: Settings
) -> None:
    """Switching jwt_algorithm changes the signing path; cross-verify fails."""
    from fastapi import HTTPException

    rs_token = create_access_token("rs_user", rs256_settings)
    hs_token = create_access_token("hs_user", hs256_settings)

    assert jwt.get_unverified_header(rs_token)["alg"] == "RS256"
    assert jwt.get_unverified_header(hs_token)["alg"] == "HS256"

    # Trying to verify an RS256 token under HS256 settings must fail
    with pytest.raises(HTTPException):
        decode_token(rs_token, hs256_settings)

    # And vice-versa: HS256 token under RS256 settings must fail
    with pytest.raises(HTTPException):
        decode_token(hs_token, rs256_settings)


def test_jwt_keys_load_from_path(keypair_files: tuple[Path, Path]) -> None:
    """``load_private_key`` / ``load_public_key`` parse PEM files correctly."""
    from cryptography.hazmat.primitives.asymmetric import rsa

    priv_path, pub_path = keypair_files

    priv = load_private_key(str(priv_path))
    pub = load_public_key(str(pub_path))

    assert isinstance(priv, rsa.RSAPrivateKey)
    assert isinstance(pub, rsa.RSAPublicKey)
    assert priv.key_size == 2048

    # Falsy / None paths return None instead of raising
    assert load_private_key(None) is None
    assert load_public_key("") is None

    # Missing file raises FileNotFoundError
    with pytest.raises(FileNotFoundError):
        load_private_key("/nonexistent/path/jwt.pem")
