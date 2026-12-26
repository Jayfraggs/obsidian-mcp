# Feature: Permissions And Web UI

## Summary

This feature adds local single-user permission profiles and a FastAPI-backed Web UI for operating the Obsidian MCP server from a browser.

## Scope

- Local permission profiles: `read_only`, `safe_write`, and `admin`.
- Backend permission enforcement through a shared permission service.
- FastAPI app factory and API routes for status, permissions, notes, search, and selected knowledge tools.
- Static HTML/CSS/JS UI served from the Python app.

## Architecture Fit

- `obsidian_mcp.permissions` owns permission policy decisions.
- `obsidian_mcp.web.app` owns FastAPI route wiring.
- `obsidian_mcp.web.static` contains browser assets.
- Existing `VaultService` and `KnowledgeService` remain the business logic layers.

## Security Notes

Permission profiles (`read_only`, `safe_write`, `admin`) are a local single-user policy layer, not multi-user authentication. The Web UI adds **bearer-token authentication**, **Host/Origin validation**, **secret masking**, and a **non-loopback bind guard** to defend against:

- **Malicious web pages** attacking `127.0.0.1` via CSRF or DNS rebinding.
- **Other local processes/users** without the startup token.
- **Accidental non-loopback exposure** (e.g., `0.0.0.0`).

### Authentication & hardening details (`src/obsidian_mcp/auth.py`)
- **Bearer token:** random token generated at startup by default (`secrets.token_urlsafe(32)`), overridable via `OBSIDIAN_MCP_AUTH_TOKEN`. Verified with `hmac.compare_digest` on every `/api/*` request. Never logged or included in error output.
- **Browser flow:** `obsidian-mcp-web` prints `http://127.0.0.1:<port>/#token=<token>` once to stdout (pass `--open` to launch the browser automatically). The `#token=...` fragment is never sent to the server; `app.js` moves it to `sessionStorage` and strips it via `history.replaceState`. Static assets (`/` and `/static/*`) load without a token so the browser can bootstrap that flow.
- **Host & Origin checks:** `Host` must match loopback (`127.0.0.1`, `localhost`, `::1`), the bind host, or `OBSIDIAN_MCP_ALLOWED_HOSTS`. State-changing methods (`POST`, `PUT`, `PATCH`, `DELETE`) reject cross-host and `null` `Origin` headers with `403`. No wildcard CORS is enabled.
- **Write-only API keys:** `GET /api/settings/adapter` returns `{"set": bool, "hint": "••••abcd"}` without revealing the key or its length. Error strings from connection probes and vault startup are redacted via `redact_secrets`.
- **Non-loopback bind guard:** `web_main()` refuses non-loopback `OBSIDIAN_MCP_WEB_HOST` unless both a token is active and `--allow-remote` or `OBSIDIAN_MCP_ALLOW_REMOTE=true` is set (logs a warning when enabled).
- **Launcher note:** `server_launcher.py` only starts the stdio MCP server (`obsidian-mcp`), not the Web UI, and `setup_wizard.py` only writes `OBSIDIAN_MCP_WEB_HOST`/`OBSIDIAN_MCP_WEB_PORT` to `.env`.

### Manual checklist
- [ ] Start `uv run obsidian-mcp-web --open`, verify URL fragment disappears after load and API calls succeed.
- [ ] Open `http://127.0.0.1:8765/` without `#token=` in a fresh tab, verify clear 401 prompt.
- [ ] Verify Settings shows `••••<last4>` placeholder only, never the full key.

## Testing

Tests live under `_test_/unit/web/test_app.py` and cover permission decisions, 401/200 token auth, Host/Origin rejection, key masking, static asset access, and non-loopback bind refusal.

## Run Command

Use `obsidian-mcp-web` or:

```powershell
uv run obsidian-mcp-web
```

