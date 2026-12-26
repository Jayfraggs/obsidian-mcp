"""Reusable bearer-token auth, Host/Origin checks, bind safety, and secret masking.

Shared by the local Web UI (Prompt 10) and Streamable HTTP transport (Prompt 12).
"""

from __future__ import annotations

import hmac
import ipaddress
import secrets
from collections.abc import Iterable
from urllib.parse import urlsplit

from obsidian_mcp.errors import ConfigurationError

LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})
_WILDCARD_HOSTS: frozenset[str] = frozenset({"0.0.0.0", "::", "[::]", ""})


def generate_token() -> str:
    """Generate a cryptographically strong URL-safe bearer token."""
    return secrets.token_urlsafe(32)


def extract_bearer_token(authorization: str | None) -> str | None:
    """Extract token from an ``Authorization: Bearer <token>`` header, else ``None``."""
    if not authorization:
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def verify_bearer_token(authorization: str | None, expected_token: str) -> bool:
    """Verify an ``Authorization`` header against *expected_token* in constant time."""
    if not expected_token:
        return False
    presented = extract_bearer_token(authorization)
    if presented is None:
        return False
    return hmac.compare_digest(presented.encode("utf-8"), expected_token.encode("utf-8"))


def _strip_brackets(host: str) -> str:
    h = host.strip().lower()
    if h.startswith("[") and h.endswith("]"):
        return h[1:-1]
    return h


def is_loopback_host(host: str) -> bool:
    """Return True if *host* resolves syntactically to a loopback address."""
    bare = _strip_brackets(host)
    if bare in LOOPBACK_HOSTS:
        return True
    try:
        return ipaddress.ip_address(bare).is_loopback
    except ValueError:
        return False


def validate_bind_host(host: str, *, auth_enabled: bool, allow_remote: bool) -> None:
    """Refuse non-loopback binding unless auth is enabled AND remote binding is explicit."""
    if is_loopback_host(host):
        return
    if not auth_enabled:
        raise ConfigurationError(
            f"Refusing to bind non-loopback host {host!r} without an authentication token."
        )
    if not allow_remote:
        raise ConfigurationError(
            f"Refusing to bind non-loopback host {host!r} without explicit opt-in. "
            "Pass --allow-remote or set OBSIDIAN_MCP_ALLOW_REMOTE=true (with auth token enabled)."
        )


def parse_host_header(host_header: str | None) -> str | None:
    """Return the lowercased hostname (without port or IPv6 brackets) from a ``Host`` header."""
    if not host_header:
        return None
    raw = host_header.strip().lower()
    if not raw or any(ch in raw for ch in ("/", "\\", "@", " ")):
        return None
    if raw.startswith("["):
        end = raw.find("]")
        if end == -1:
            return None
        rest = raw[end + 1 :]
        if rest and not (rest.startswith(":") and rest[1:].isdigit()):
            return None
        return raw[1:end] or None
    if raw.count(":") == 1:
        name, port = raw.rsplit(":", 1)
        if not port.isdigit():
            return None
        return name or None
    if ":" in raw:
        # Bare IPv6 literal without port
        return raw
    return raw


def build_allowed_hosts(bind_host: str, extra_hosts: Iterable[str] = ()) -> frozenset[str]:
    """Build the normalized ``Host`` header allowlist (loopback + bind + configured extras)."""
    allowed = set(LOOPBACK_HOSTS)
    bare_bind = _strip_brackets(bind_host)
    if bare_bind and bare_bind not in _WILDCARD_HOSTS:
        allowed.add(bare_bind)
    for item in extra_hosts:
        parsed = parse_host_header(item)
        if parsed:
            allowed.add(parsed)
    return frozenset(allowed)


def parse_extra_hosts(raw: str | None) -> list[str]:
    """Parse a comma-separated list of extra allowed hostnames."""
    if not raw:
        return []
    return [chunk.strip() for chunk in raw.split(",") if chunk.strip()]


def is_host_allowed(host_header: str | None, allowed_hosts: frozenset[str]) -> bool:
    """Return True if *host_header* matches *allowed_hosts* (rejects missing/rebound hosts)."""
    hostname = parse_host_header(host_header)
    if hostname is None:
        return False
    return hostname in allowed_hosts


def is_origin_allowed(origin_header: str | None, allowed_hosts: frozenset[str]) -> bool:
    """Validate an ``Origin`` header on state-changing requests.

    Missing ``Origin`` is allowed (non-browser clients such as CLI/curl).
    ``null`` or cross-host origins are rejected.
    """
    if origin_header is None or not origin_header.strip():
        return True
    raw = origin_header.strip()
    if raw.lower() == "null":
        return False
    parsed = urlsplit(raw)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    return _strip_brackets(parsed.hostname) in allowed_hosts


def mask_secret(value: str | None) -> dict[str, object]:
    """Return ``{"set": bool, "hint": str}`` without revealing the secret or its length."""
    if not value:
        return {"set": False, "hint": ""}
    if len(value) >= 4:
        return {"set": True, "hint": f"••••{value[-4:]}"}
    return {"set": True, "hint": "••••"}


def redact_secrets(text: str, values: Iterable[str | None]) -> str:
    """Replace any non-empty secret value (≥4 chars) in *text* with ``[REDACTED]``."""
    redacted = text
    for val in values:
        if val and len(val) >= 4:
            redacted = redacted.replace(val, "[REDACTED]")
    return redacted
