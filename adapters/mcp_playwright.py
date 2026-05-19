"""Playwright MCP client adapter.

Thin wrapper around the upcoming Playwright MCP sidecar. Real browser
automation requires a headful/headless runtime — until that sidecar is
wired, we expose stubs + a minimal httpx-based text extractor.

All stubbed responses explicitly set {"status": "stub", ...} so callers
can treat them as placeholders.

No env vars required; all browser ops return stub payloads.

FELT: once @playwright/mcp is run as a sidecar service we'll swap the
stubs for ws/http calls into it. Until then extract_text uses httpx +
optional selectolax (if importable) for a usable best-effort path.

SSRF defense: previously this module embedded its own _BLOCKED_NETWORKS
constant + _validate_url helper. That logic now lives in
``security.ssrf_guard`` and is shared with ``adapters/mcp_bridge.py`` so
the two adapters cannot drift apart.
"""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx

from security.ssrf_guard import SSRFBlocked, validate_url

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT = 15.0
_MAX_BODY = 4096

# Backward-compat env opt-out — historical name retained.
_PW_OPT_OUT_ENV = "OCCP_PLAYWRIGHT_ALLOW_PRIVATE"


def _playwright_allow_http() -> bool:
    """Permit http:// scheme only when the legacy Playwright opt-out is set."""
    val = os.getenv(_PW_OPT_OUT_ENV, "").strip().lower()
    return val in ("1", "true", "yes", "on")


def _check_url(url: str) -> dict[str, Any] | None:
    """Run SSRF validation. Returns an error payload on deny, else None."""
    try:
        validate_url(url, allow_http=_playwright_allow_http())
    except SSRFBlocked as exc:
        logger.warning(
            "mcp.audit event=ssrf_blocked tool=playwright url=%s reason=%s",
            url, exc,
        )
        return {"status": "error", "error": "ssrf_blocked", "url": url, "reason": str(exc)}
    return None


async def playwright_goto(params: dict[str, Any]) -> dict[str, Any]:
    url = str(params.get("url", "")).strip()
    err = _check_url(url)
    if err is not None:
        return err
    return {
        "status": "stub",
        "action": "goto",
        "url": url,
        "note": "No sidecar browser wired; run @playwright/mcp separately and swap this tool for a proxy call.",
    }


async def playwright_screenshot(params: dict[str, Any]) -> dict[str, Any]:
    url = str(params.get("url", "")).strip()
    err = _check_url(url)
    if err is not None:
        return err
    return {
        "status": "stub",
        "action": "screenshot",
        "url": url,
        "sidecar_hint": "npx @playwright/mcp@latest --port 8931",
        "note": "Stub response: no image captured. Configure sidecar and swap impl.",
    }


async def playwright_extract_text(params: dict[str, Any]) -> dict[str, Any]:
    url = str(params.get("url", "")).strip()
    selector = params.get("selector")
    err = _check_url(url)
    if err is not None:
        return err

    # follow_redirects=False — each hop could land on a private IP; manual validation only.
    try:
        async with httpx.AsyncClient(timeout=_DEFAULT_TIMEOUT, follow_redirects=False) as client:
            resp = await client.get(url, headers={"User-Agent": "OCCP-MCP/1.0"})
    except httpx.HTTPError as exc:
        return {"status": "error", "error": f"fetch failed: {exc}"}

    body = resp.text or ""

    # Optional selector-based extraction via selectolax (if installed).
    if selector:
        try:
            from selectolax.parser import HTMLParser  # type: ignore
            tree = HTMLParser(body)
            nodes = tree.css(str(selector))
            texts = [n.text(separator=" ", strip=True) for n in nodes][:50]
            return {
                "status": "ok",
                "url": url,
                "selector": selector,
                "matches": len(texts),
                "texts": texts,
            }
        except ImportError:
            return {
                "status": "stub",
                "url": url,
                "selector": selector,
                "note": "selectolax not installed; returning truncated raw body",
                "body": body[:_MAX_BODY],
            }
        except Exception as exc:  # noqa: BLE001
            return {"status": "error", "error": f"selector parse failed: {exc}"}

    return {
        "status": "ok",
        "url": url,
        "status_code": resp.status_code,
        "body": body[:_MAX_BODY],
    }


def register_playwright_tools(bridge: Any) -> None:
    """Register Playwright MCP tools on the OCCP bridge."""
    bridge.register("playwright.goto", playwright_goto)
    bridge.register("playwright.screenshot", playwright_screenshot)
    bridge.register("playwright.extract_text", playwright_extract_text)
    logger.info("Playwright MCP tools registered (3 tools, goto/screenshot are stubs)")
