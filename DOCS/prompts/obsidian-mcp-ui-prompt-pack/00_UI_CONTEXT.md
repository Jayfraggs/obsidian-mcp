# 00 — UI standing context (read before every UI task)

Also read the main pack's `00_CONTEXT.md` and obey its agent contract (verify before relying, label
confidence, minimal diffs, one branch per prompt, never push/merge `main`, tests + docs, stop conditions).

## Direction (approved)
A calm "control room" for a local tool that lets an AI act on your notes: always show **which vault**,
**which permission profile**, **what the AI just did**, and **whether things are healthy**. Reference:
`reference/concept/*.dc.html` (Overview, Vaults, Permissions) and `reference/tokens.md`. The concept's
numbers are sample data. Those files use a design-canvas format (`<x-dc>`, `{{holes}}`): use them for
look and structure, not as production markup.

## Current UI (verified at commit 615717d — re-verify)
- Static files in `src/obsidian_mcp/web/static/`: `index.html` (988 lines, all 13 views inline),
  `app.js` (727 lines, one file), `styles.css` (177 lines). Served by FastAPI (`web/app.py`): `/` and `/static`.
- Views: notes, search, knowledge, graph, dataview, tasks, templater, excalidraw, omnisearch,
  permissions, settings, rules, docs. Most plugin views are one form per tool.
- Emoji icons; no favicon link; theme only via `prefers-color-scheme` (no toggle); central `api()` helper
  at `app.js:25` with `GET/POST/PUT` wrappers.
- Existing routes include `/api/vaults` (GET), `/api/vaults/active` (PUT), `/api/status`,
  `/api/settings/adapter` (+`/test`), `/api/rules`, `/api/permissions/profile`, `/api/notes`, `/api/search`,
  and `/api/plugins/*`, `/api/tools/*`. There is no activity endpoint and no vault add/edit/delete (verify).
- No JS tests found. Python tests live in `_test_/`; check for existing web tests before adding.

## THE ICON — find it and use it (do not recreate it)
The software already has its icon. Find and use these; verify they exist first:
- `src/obsidian_mcp/icon.png` — 96×96 RGBA. Per `agent_logs.md` it is a **lossless conversion of the 96×96
  `icon.ico`**, committed so it "can be replaced by the original". Used by `server.py` (MCP server icon),
  `setup_wizard.py` (window icon), packaged via `pyproject.toml` `artifacts`, and guarded by a test in
  `_test_/unit/test_server.py`. See `DOCS/development.md` (~L91).
- `src/obsidian_mcp/icon.ico` — same artwork, Windows shortcut icon.
- `assets/obsidian-mcp.jpg` — 1024×571 README banner (not a UI asset).

Rules:
1. Use the real icon as the sidebar logo (replacing the concept's purple placeholder square), the favicon
   (`.ico` + `.png`), and in any empty/about state. **Single source of truth:** serve it from the package
   file with a route (e.g. `/brand/icon.png`, `/favicon.ico`); do not copy it into `static/`.
2. Never redraw, vectorize, restyle, or AI-regenerate it. At 96 px, display it at most 48 CSS px
   (crisp at 2×); never upscale past native size. If a larger rendition is needed, ask the owner for the
   original artwork and report it as an open question.
3. By eye at low resolution it appears to be a dark rounded tile with a glowing blue-violet "M" monogram
   (medium confidence — look at it yourself, sample its actual colours, and say what you found).
   Derive/reconcile the accent from it against the existing `#5b6ef5` and the concept's `#6d5bd0`;
   pick final tokens and verify WCAG contrast. The dark sidebar should sit comfortably with the tile.
4. Add/keep tests: icon routes return 200 with the right content type; the existing icon-exists test stays.

## UI constraints
- **No build step, no framework** unless justified in writing and approved: the UI ships as static files
  inside the wheel. Prefer plain ES modules (`<script type="module">`), CSS files, inline SVG sprite.
- **Local and offline-safe:** no CDN assets, no Google Fonts at runtime (the concept used them only as a
  canvas convenience). Use a system font stack, or self-host a small Inter subset (state size and licence).
- **Honest status:** show only what the app can verify. "Connected" must come from a real signal
  (last MCP call, adapter health check), worded accordingly ("Last MCP call 2 min ago").
- **Secrets:** API keys are write-only in the UI (masked hint + replace). Never log or render them.
- **Accessibility from the start:** real `<button>`/`<a>`/`<label>`, visible focus, keyboard operable,
  4.5:1 text contrast, `prefers-reduced-motion`, touch targets ≥ 44px on small screens.
- **Auth seam:** all requests go through one `api()` helper so the web-auth token (main prompt 10) is
  added in one place. Never `fetch` directly.
- **No feature loss:** every existing capability must remain reachable. Keep an inventory table in the PR.
- Every state designed: loading, empty, error, success. No dead buttons; hide what the backend can't do.
