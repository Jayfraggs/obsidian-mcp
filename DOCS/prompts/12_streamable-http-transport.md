# 12 — Streamable HTTP transport
Branch `feat/http-transport` · Depends on: 10, 11 · Risk: HIGH (network exposure)

## Goal
Optionally serve the MCP server over streamable HTTP, authenticated, without breaking stdio.

## Verified facts (re-verify)
- `__main__.py` runs stdio only (`server.run()`).
- Multi-vault tools `vault_switch` / `vault_status` exist (`tools/multivault.py`). **Unverified:** that
  `vault_switch` mutates server-global state. If so, concurrent HTTP clients would stomp on each
  other's active vault — a design problem to solve here, not ignore.

## Step 0 (read-only)
1. In the installed `mcp`: transport options (`streamable-http`), where host/port/path are
   configured, and what DNS-rebinding/transport-security settings exist.
2. Read `multivault.py` and `registry.py`: where is the active vault stored? Is any other state global
   (permission profile, caches, rules)? List every piece of per-process state.

## Work items
1. CLI/env: `--transport stdio|streamable-http` (default `stdio`, unchanged), `--host` (default
   `127.0.0.1`), `--port`, path `/mcp`.
2. Auth: bearer token required for HTTP, reusing prompt 10's utility. Refuse non-loopback binding
   without token + explicit allow-remote flag. Enable the SDK's host/origin validation.
3. **Per-session active vault** (preferred) keyed by the MCP session, or — if infeasible — require an
   explicit `vault` argument for HTTP sessions and document that `vault_switch` is stdio-only.
   Decide after Step 0 and justify. Include a concurrency test with two simulated clients.
4. Graceful shutdown: stop watchdog observers and flush index caches.
5. Docs: how to run it, token handling, running behind a reverse proxy or tunnel with TLS (TLS is not
   done in-process), security warnings. **Do not claim compatibility with specific clients you
   haven't tested** — list what you tested.

## Tests
Initialize + `list_tools` + one tool call over HTTP (ASGI test client); 401 without token; bad Host
rejected; two-client vault isolation; stdio path unchanged (existing tests untouched).

## Acceptance
Default behaviour identical to before; HTTP mode refuses insecure configurations; docs complete.

Follow the Finish protocol in `00_CONTEXT.md`.
