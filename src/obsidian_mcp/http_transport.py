"""Authenticated Streamable HTTP MCP transport helpers (Prompt 12).

Reuses :mod:`obsidian_mcp.auth` (bearer token check, Host/Origin validation,
non-loopback bind guard) and configures the MCP SDK's own
``TransportSecuritySettings`` alongside outer Starlette middleware.

TLS is intentionally NOT terminated in-process: when exposing beyond loopback
(``--allow-remote``), run behind a TLS-terminating reverse proxy or tunnel.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from obsidian_mcp.auth import (
    build_allowed_hosts,
    generate_token,
    is_host_allowed,
    is_origin_allowed,
    parse_extra_hosts,
    verify_bearer_token,
)
from obsidian_mcp.config import ObsidianMCPSettings


def _format_host_for_header(host: str) -> str:
    return f"[{host}]" if ":" in host and not host.startswith("[") else host


def build_transport_security(
    bind_host: str,
    extra_hosts: Iterable[str] = (),
) -> TransportSecuritySettings:
    """Build MCP SDK ``TransportSecuritySettings`` matching our auth allowlist."""
    allowed = build_allowed_hosts(bind_host, extra_hosts)
    host_patterns: list[str] = []
    origin_patterns: list[str] = []
    for h in sorted(allowed):
        formatted = _format_host_for_header(h)
        host_patterns.append(formatted)
        host_patterns.append(f"{formatted}:*")
        for scheme in ("http", "https"):
            origin_patterns.append(f"{scheme}://{formatted}")
            origin_patterns.append(f"{scheme}://{formatted}:*")
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=host_patterns,
        allowed_origins=origin_patterns,
    )


def create_http_mcp_app(
    server: FastMCP,
    settings: ObsidianMCPSettings,
    *,
    auth_token: str | None = None,
    host: str | None = None,
    extra_hosts: Iterable[str] = (),
) -> Any:
    """Return a Starlette ASGI app serving *server* over Streamable HTTP with auth."""
    bind_host = host or settings.http_host
    merged_extras = [*parse_extra_hosts(settings.allowed_hosts), *extra_hosts]
    allowed_hosts = build_allowed_hosts(bind_host, merged_extras)
    effective_token = (
        auth_token.strip()
        if auth_token is not None and auth_token.strip()
        else (settings.auth_token.strip() or generate_token())
    )

    app = server.streamable_http_app()

    class _HTTPAuthMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next: Any) -> Any:
            if not is_host_allowed(request.headers.get("host"), allowed_hosts):
                return JSONResponse(
                    status_code=403,
                    content={
                        "detail": {
                            "code": "invalid_host",
                            "message": "Forbidden Host header.",
                        }
                    },
                )
            if request.method in ("POST", "PUT", "PATCH", "DELETE"):
                if not is_origin_allowed(request.headers.get("origin"), allowed_hosts):
                    return JSONResponse(
                        status_code=403,
                        content={
                            "detail": {
                                "code": "invalid_origin",
                                "message": "Cross-origin request rejected.",
                            }
                        },
                    )
            if not verify_bearer_token(request.headers.get("authorization"), effective_token):
                return JSONResponse(
                    status_code=401,
                    headers={"WWW-Authenticate": "Bearer"},
                    content={
                        "detail": {
                            "code": "unauthorized",
                            "message": "Missing or invalid bearer token.",
                        }
                    },
                )
            response = await call_next(request)
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
            response.headers.setdefault("Referrer-Policy", "no-referrer")
            return response

    app.add_middleware(_HTTPAuthMiddleware)
    return app
