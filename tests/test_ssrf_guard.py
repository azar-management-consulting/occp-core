"""SSRF guard unit tests.

Covers ``security.ssrf_guard``:
- blocks loopback, private RFC1918, link-local (incl. IMDS 169.254.169.254)
- blocks IPv6 loopback / unique-local / link-local
- allows public IPs (8.8.8.8, 1.1.1.1, google.com)
- rejects non-http(s) schemes (file://, javascript:, gopher://)
- DNS resolution gating (hostname → blocked IP must raise)
- mcp_bridge http.get/post returns structured error on SSRFBlocked
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from security.ssrf_guard import SSRFBlocked, is_blocked_ip, validate_url


# ── Loopback / private / link-local IPv4 ─────────────────────────────


def test_validate_url_blocks_loopback_127() -> None:
    with pytest.raises(SSRFBlocked):
        validate_url("https://127.0.0.1/secret")


def test_validate_url_blocks_imds_169_254_169_254() -> None:
    with pytest.raises(SSRFBlocked):
        validate_url("http://169.254.169.254/latest/meta-data/", allow_http=True)


def test_validate_url_blocks_private_10_0() -> None:
    with pytest.raises(SSRFBlocked):
        validate_url("https://10.0.0.5/api")


def test_validate_url_blocks_private_172_16() -> None:
    with pytest.raises(SSRFBlocked):
        validate_url("https://172.16.0.1/")


def test_validate_url_blocks_private_192_168() -> None:
    with pytest.raises(SSRFBlocked):
        validate_url("https://192.168.0.1/router")


def test_validate_url_blocks_zero_network() -> None:
    with pytest.raises(SSRFBlocked):
        validate_url("https://0.0.0.0/")


# ── IPv6 ──────────────────────────────────────────────────────────────


def test_validate_url_blocks_ipv6_loopback() -> None:
    with pytest.raises(SSRFBlocked):
        validate_url("https://[::1]/")


def test_validate_url_blocks_ipv6_unique_local() -> None:
    with pytest.raises(SSRFBlocked):
        validate_url("https://[fc00::1]/")


# ── Public IPs allowed ───────────────────────────────────────────────


def test_validate_url_allows_public_8_8_8_8() -> None:
    # Must not raise. Pin DNS resolution to 8.8.8.8 to avoid network flakiness.
    with patch("security.ssrf_guard.socket.getaddrinfo") as mock:
        mock.return_value = [(2, 1, 6, "", ("8.8.8.8", 0))]
        validate_url("https://dns.google/resolve")


def test_validate_url_allows_public_1_1_1_1() -> None:
    with patch("security.ssrf_guard.socket.getaddrinfo") as mock:
        mock.return_value = [(2, 1, 6, "", ("1.1.1.1", 0))]
        validate_url("https://one.one.one.one/")


# ── Scheme rejection ─────────────────────────────────────────────────


def test_validate_url_rejects_file_scheme() -> None:
    with pytest.raises(SSRFBlocked):
        validate_url("file:///etc/passwd")


def test_validate_url_rejects_javascript_scheme() -> None:
    with pytest.raises(SSRFBlocked):
        validate_url("javascript:alert(1)")


def test_validate_url_rejects_gopher_scheme() -> None:
    with pytest.raises(SSRFBlocked):
        validate_url("gopher://attacker.com/")


def test_validate_url_rejects_http_when_not_allowed() -> None:
    """Default policy is HTTPS-only; http:// must be opt-in."""
    with pytest.raises(SSRFBlocked):
        validate_url("http://example.com/", allow_http=False)


# ── DNS resolve-and-validate ─────────────────────────────────────────


def test_resolve_and_validate_blocks_dns_to_private() -> None:
    """Hostname resolves to RFC1918 → must raise."""
    with patch("security.ssrf_guard.socket.getaddrinfo") as mock:
        mock.return_value = [(2, 1, 6, "", ("10.0.0.42", 0))]
        with pytest.raises(SSRFBlocked):
            validate_url("https://internal.malicious.example/")


# ── is_blocked_ip helper ─────────────────────────────────────────────


@pytest.mark.parametrize(
    "ip,expected",
    [
        ("127.0.0.1", True),
        ("169.254.169.254", True),
        ("10.0.0.1", True),
        ("172.16.0.1", True),
        ("192.168.1.1", True),
        ("::1", True),
        ("fe80::1", True),
        ("8.8.8.8", False),
        ("1.1.1.1", False),
        ("142.250.184.110", False),  # google.com sample
    ],
)
def test_is_blocked_ip_matrix(ip: str, expected: bool) -> None:
    assert is_blocked_ip(ip) is expected


# ── Integration: mcp_bridge http tools return structured error ───────


@pytest.mark.asyncio
async def test_mcp_bridge_http_get_returns_error_on_ssrf() -> None:
    from adapters.mcp_bridge import _http_get

    result = await _http_get({"url": "https://169.254.169.254/imds"})
    assert isinstance(result, dict)
    assert result.get("error") == "ssrf_blocked"
    assert result.get("tool") == "http.get"


@pytest.mark.asyncio
async def test_mcp_bridge_http_post_returns_error_on_ssrf() -> None:
    from adapters.mcp_bridge import _http_post

    result = await _http_post({"url": "https://10.0.0.5/", "body": {}})
    assert isinstance(result, dict)
    assert result.get("error") == "ssrf_blocked"
    assert result.get("tool") == "http.post"
