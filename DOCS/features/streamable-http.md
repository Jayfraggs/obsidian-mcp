# Feature: Streamable HTTP Transport

## Summary

The MCP server defaults to **stdio** (`obsidian-mcp`) with unchanged behaviour. It can
optionally serve **Streamable HTTP** (`--transport streamable-http`) with bearer-token
authentication, DNS-rebinding protection, Origin checks, and per-session active vault
isolation.

## Run

```bash
# Local loopback (recommended for local HTTP clients)
obsidian-mcp --transport streamable-http --host 127.0.0.1 --port 8000 --path /mcp
```

Environment variables (all optional):
- `OBSIDIAN_MCP_TRANSPORT=stdio|streamable-http` (default `stdio`)
- `OBSIDIAN_MCP_HTTP_HOST=127.0.0.1`
- `OBSIDIAN_MCP_HTTP_PORT=8000`
- `OBSIDIAN_MCP_HTTP_PATH=/mcp`
- `OBSIDIAN_MCP_AUTH_TOKEN=<secret>` (blank → random token generated on startup)
- `OBSIDIAN_MCP_ALLOW_REMOTE=false` (must be `true` or `--allow-remote` for non-loopback bind)
- `OBSIDIAN_MCP_ALLOWED_HOSTS=` (comma-separated extra `Host` values beyond loopback)

## Security

- **Bearer token required:** every HTTP request to the MCP endpoint requires
  `Authorization: Bearer <token>` (constant-time check via `obsidian_mcp.auth`).
  The startup token is printed once to stdout and never written to logging handlers.
- **Host & Origin validation:** both outer Starlette middleware and the MCP SDK's
  `TransportSecuritySettings` validate `Host` and `Origin`. Wildcard CORS is not enabled.
- **Non-loopback refusal:** binding outside `127.0.0.1` / `localhost` / `::1` fails
  unless a bearer token is active **and** `--allow-remote` / `OBSIDIAN_MCP_ALLOW_REMOTE=true`
  is set.
- **TLS is NOT terminated in-process:** if exposing beyond loopback, put a
  TLS-terminating reverse proxy (e.g., Caddy, nginx) or encrypted tunnel (e.g.,
  Tailscale, Cloudflare Tunnel) in front and keep the bearer token private.

## Multi-Vault Session Isolation

`VaultRegistry` tracks the active vault **per MCP session** using the incoming
`mcp-session-id` header (`request_ctx.get().request.headers`), falling back to the
process-wide default for stdio and Web UI. Two concurrent HTTP clients calling
`vault_switch` do not interfere with each other.

Other process-level state shared across sessions:
- `VaultRegistry._services` (lazy `VaultService` instances protected by `PathLockRegistry`)
- `PermissionService` (immutable `OBSIDIAN_MCP_PERMISSION_PROFILE` for the server process)
- Vault rules loaded once at startup into `system_prompt`

## Verification

Tested via `httpx.AsyncClient` + `httpx.ASGITransport` in `_test_/unit/test_http_transport.py`:
`initialize`, `tools/list`, `tools/call`, `401` on missing/wrong token, `403` on foreign
`Host`/`Origin`, and two-session vault isolation. External HTTP MCP clients (e.g.,
Claude Desktop remote connectors, Cursor HTTP) were **not** tested live.
