# 10 — Web UI authentication and hardening
Branch `feat/web-auth` · Depends on: 01 · Risk: medium

## Goal
The web UI can't be driven by anything other than the person running it, even on localhost.

## Verified facts (re-verify)
- `web/app.py` (FastAPI) defaults to `host = 127.0.0.1`. Endpoints include `GET/PUT
  /api/settings/adapter`, `PUT /api/permissions/profile`, `PUT /api/notes/{path}`, `PUT /api/rules`,
  tool-trigger POSTs.
- A grep for auth/token found only adapter-key fields → **no authentication found** (medium
  confidence; confirm by reading middleware and routes).
- The adapter settings endpoints appear to handle the Obsidian REST API key (~L195–275); whether the
  **full key is returned to the browser** is unverified — check.
- `server_launcher.py` and `setup_wizard.py` start the web UI; `web/static/app.js` is the client.

## Threat model (write it in the PR, short)
Malicious web page in the user's browser attacking `127.0.0.1` (CSRF, DNS rebinding); other local
users/processes; accidental non-loopback binding.

## Work items
1. **Never return full API keys.** Return `{"set": true, "hint": "••••abcd"}`; the UI becomes
   write-only for keys (replace, not reveal). Update `app.js` and tests.
2. **Token auth** on all `/api/*` routes: random token generated at startup (or persisted in the
   config dir with restrictive permissions — choose and justify); accepted as `Authorization:
   Bearer`. The launcher opens `http://127.0.0.1:PORT/#token=…`; the fragment is never sent to the
   server; JS moves it to `sessionStorage` and strips it from the URL. 401 → clear UI message.
   Implement the check as a reusable dependency/utility module — prompt 12 reuses it.
3. **Host header allowlist** (`127.0.0.1`, `localhost`, `[::1]`, plus configured hosts) to defeat DNS
   rebinding; reject others with 400/403. **Origin check** on state-changing requests. No wildcard CORS.
4. Refuse to bind a non-loopback host unless the token is enabled **and** an explicit
   `--allow-remote` / env flag is set; log a warning when it is.
5. Constant-time token comparison; never log the token or keys; redact in error output.
6. Update `server_launcher.py` and `setup_wizard.py` to start the UI with the token and open the
   tokenised URL.

## Tests
401 without token / 200 with; wrong Host rejected; bad Origin on PUT rejected; keys masked in every
response; non-loopback bind refused without flags; static assets still load without a token
(or document why not).

## Acceptance
Manual check list in the PR (launcher → browser flow works); docs in
`DOCS/features/permissions-and-web-ui.md`.

Follow the Finish protocol in `00_CONTEXT.md`.
