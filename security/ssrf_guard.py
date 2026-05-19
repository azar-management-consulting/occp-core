"""Unified SSRF (Server-Side Request Forgery) protection for HTTP-tool adapters.

Centralises the URL/IP validation logic that was previously duplicated (and
partly missing) across MCP adapters:

    - adapters/mcp_bridge.py: HTTP tools (`http.get`, `http.post`,
      WordPress REST, `brain.health`) used to perform raw `httpx` calls with
      only a `startswith("http://")` check -- vulnerable to IMDS exfil
      (169.254.169.254), loopback, and other internal-network attacks.
    - adapters/mcp_playwright.py: had its own `_BLOCKED_NETWORKS` block and
      `_validate_url` helper.

This module exposes a single, well-tested guard that both adapters import:

    from security.ssrf_guard import validate_url, SSRFBlocked

It enforces the following blocklist (RFC 1918 + RFC 6890 reserved ranges +
cloud metadata):

    127.0.0.0/8       loopback
    10.0.0.0/8        private
    172.16.0.0/12     private
    192.168.0.0/16    private
    169.254.0.0/16    link-local (AWS/GCP/Azure IMDS 169.254.169.254)
    0.0.0.0/8         this network / unspecified
    100.64.0.0/10     CGNAT / shared
    ::1/128           IPv6 loopback
    fc00::/7          IPv6 unique-local
    fe80::/10         IPv6 link-local

Schemes allowed: ``https`` always, ``http`` only when caller opts in
(``allow_http=True``). All other schemes (``file://``, ``javascript:``,
``data:``, ``ftp://``, ``gopher://`` etc.) are rejected.

Opt-out for dev/test (NEVER set in production):

    OCCP_SSRF_ALLOW_PRIVATE=1   -> skip private-IP block (still rejects
                                   non-http schemes and malformed input)

Every block produces a ``logger.warning`` entry suitable for SIEM export.
"""

from __future__ import annotations

import ipaddress
import logging
import os
import socket
from typing import Final
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


class SSRFBlocked(ValueError):
    """Raised when a URL or resolved IP is rejected by the SSRF guard."""


# ──────────────────────────────────────────────────────────────
# Blocked networks (RFC 1918 + RFC 6890 + cloud metadata)
# ──────────────────────────────────────────────────────────────

_BLOCKED_NETWORKS: Final[list[ipaddress.IPv4Network | ipaddress.IPv6Network]] = [
    ipaddress.ip_network("127.0.0.0/8"),     # loopback
    ipaddress.ip_network("10.0.0.0/8"),      # private
    ipaddress.ip_network("172.16.0.0/12"),   # private
    ipaddress.ip_network("192.168.0.0/16"),  # private
    ipaddress.ip_network("169.254.0.0/16"),  # link-local (incl. IMDS)
    ipaddress.ip_network("0.0.0.0/8"),       # this network / unspecified
    ipaddress.ip_network("100.64.0.0/10"),   # shared address space / CGN
    ipaddress.ip_network("::1/128"),         # IPv6 loopback
    ipaddress.ip_network("fc00::/7"),        # IPv6 unique-local
    ipaddress.ip_network("fe80::/10"),       # IPv6 link-local
]

# Hostnames that must never resolve, regardless of DNS answer.
_BLOCKED_HOSTS: Final[frozenset[str]] = frozenset({
    "localhost",
    "metadata.google.internal",
    "metadata.goog",
    "metadata",  # short-form used in some GCE envs
})

_ENV_OPT_OUT: Final[str] = "OCCP_SSRF_ALLOW_PRIVATE"


def _is_opt_out() -> bool:
    """Dev/test override. NEVER set in production environments."""
    val = os.getenv(_ENV_OPT_OUT, "").strip().lower()
    return val in ("1", "true", "yes", "on")


# ──────────────────────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────────────────────


def is_blocked_ip(ip: str) -> bool:
    """Return True if ``ip`` (literal v4/v6 string) is in a blocked range.

    Malformed inputs return ``True`` (fail-closed).
    """
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return any(addr in net for net in _BLOCKED_NETWORKS)


def resolve_and_validate(hostname: str) -> str:
    """Resolve ``hostname`` and verify every returned IP is public.

    Returns the first resolved IP (v4 preferred). Raises ``SSRFBlocked``
    when the hostname is on ``_BLOCKED_HOSTS``, fails to resolve, or any
    A/AAAA record points into a blocked network.
    """
    host = (hostname or "").lower().strip()
    if not host:
        raise SSRFBlocked("empty hostname")
    if host in _BLOCKED_HOSTS:
        logger.warning("SSRF blocked: hostname on blocklist host=%s", host)
        raise SSRFBlocked(f"hostname blocked: {host}")

    # Literal IP fast path.
    try:
        ipaddress.ip_address(host)
        if is_blocked_ip(host) and not _is_opt_out():
            logger.warning("SSRF blocked: literal IP in blocked range host=%s", host)
            raise SSRFBlocked(f"ip in blocked range: {host}")
        return host
    except ValueError:
        pass

    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        logger.warning("SSRF blocked: DNS resolve failed host=%s err=%s", host, exc)
        raise SSRFBlocked(f"dns resolve failed: {host}") from exc

    resolved: list[str] = []
    for _family, _type, _proto, _canon, sockaddr in infos:
        ip = sockaddr[0]
        # IPv6 scopes come as 'fe80::1%eth0' — strip zone id for parsing.
        if "%" in ip:
            ip = ip.split("%", 1)[0]
        if is_blocked_ip(ip) and not _is_opt_out():
            logger.warning(
                "SSRF blocked: DNS resolved to blocked IP host=%s ip=%s",
                host, ip,
            )
            raise SSRFBlocked(f"hostname {host} resolves to blocked ip {ip}")
        resolved.append(ip)

    if not resolved:
        logger.warning("SSRF blocked: empty resolve result host=%s", host)
        raise SSRFBlocked(f"hostname did not resolve: {host}")
    return resolved[0]


def validate_url(url: str, allow_http: bool = False) -> None:
    """Validate ``url`` against the SSRF policy. Raises ``SSRFBlocked`` on deny.

    Checks performed (in order):

        1. ``url`` is a non-empty str.
        2. Scheme is ``https`` (or ``http`` when ``allow_http=True``).
        3. Host is present and not on the host-blocklist.
        4. Host resolves to at least one public IP (DNS + literal forms).

    On success: returns ``None``. On failure: raises ``SSRFBlocked`` with a
    message safe to surface to callers (no PII / secrets).
    """
    if not isinstance(url, str) or not url:
        raise SSRFBlocked("url required")

    try:
        parsed = urlparse(url)
    except ValueError as exc:
        logger.warning("SSRF blocked: urlparse failed url=%s err=%s", url, exc)
        raise SSRFBlocked(f"invalid url: {exc}") from exc

    scheme = (parsed.scheme or "").lower()
    if scheme == "https":
        pass
    elif scheme == "http":
        if not allow_http:
            logger.warning("SSRF blocked: http scheme not allowed url=%s", url)
            raise SSRFBlocked("http scheme disallowed (use https)")
    else:
        logger.warning("SSRF blocked: bad scheme url=%s scheme=%s", url, scheme)
        raise SSRFBlocked(f"scheme not allowed: {scheme!r}")

    host = (parsed.hostname or "").lower().strip()
    if not host:
        logger.warning("SSRF blocked: missing host url=%s", url)
        raise SSRFBlocked("url missing host")

    # Delegate IP / DNS validation. Will raise SSRFBlocked on deny.
    resolve_and_validate(host)


__all__ = [
    "SSRFBlocked",
    "is_blocked_ip",
    "resolve_and_validate",
    "validate_url",
]
