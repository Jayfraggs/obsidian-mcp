# Feature: Web UI Architecture & Design System

## Structure (`src/obsidian_mcp/web/static/`)
- `index.html` — app shell, inline no-flash theme init, inline SVG sprite (no emoji in chrome, zero CDN requests), views inside `<main>`. Initial active view is `#view-overview`.
- `css/`
  - `tokens.css` — light & dark theme CSS custom properties (`:root`, `[data-theme="dark"]`, `@media (prefers-color-scheme: dark)`).
  - `shell.css` — fixed top bar, dark obsidian sidebar (`232px`), collapsible Plugins group, mobile drawer (`<900px`), `44px` touch targets, `overflow-x: clip` mobile guard, skip link, focus rings, `prefers-reduced-motion`.
  - `components.css` — buttons, cards, stat cards, chips, monospace code chips, badges, tables, forms, tabs, dialogs, command palette, activity feed, vault cards, plugin workbench, SVG graph stage, `.sr-only`, toasts, states.
- `js/` (plain ES modules, zero build step, zero runtime dependencies)
  - `api.js` — single auth-aware network seam (`#token=` fragment → `sessionStorage`, `Authorization: Bearer`, `401` hook, `GET`/`POST`/`PUT`/`DEL`).
  - `state.js` — shared reactive state store.
  - `ui.js` — `toast`, `safe`, `escapeHtml`, `icon`, `confirmDialog`, `openInObsidianUrl`, `applyTheme`/`cycleTheme`, recents.
  - `router.js` — hash routing (`#/overview`, `#/vaults`, `#/notes`, `#/plugins/<id>`, legacy plugin hash redirects), `aria-current="page"`, focus-to-heading, dynamic `<title>`.
  - `legacy.js` — Settings, AI Rules, Docs, and shared top-bar status/vault-switcher hooks.
  - `components/activity-feed.js` — live `since_id` polling feed with soft-delete **Restore** button and `aria-live="polite"`.
  - `components/fuzzy.js` — pure in-house fuzzy matcher, highlighter, and ranker (`test_fuzzy.mjs`).
  - `components/command-palette.js` — `Ctrl/Cmd+K` accessible combobox/listbox palette and `?` keyboard shortcuts dialog.
  - `views/overview.js` — 4 stat cards, quick actions, live activity (2/3), verifiable health checks (1/3), synced top-bar status pill.
  - `views/review-links.js` — read-only list of unresolved wikilinks with **Open note** action.
  - `views/vaults.js` — multi-vault CRUD, write-only masked REST keys, connection test, active switch, unregister confirmation.
  - `views/activity.js` — filters, pagination, pause/resume, clear-log confirmation.
  - `views/permissions.js` — server-derived `/api/permissions/matrix` profile cards, Admin confirmation dialog, blocked-calls banner, grouped Read/Write/Destructive tool chips.
  - `views/plugins/registry.js` — declarative registry mapping 25 Knowledge/Dataview/Tasks/Templater/Excalidraw/Omnisearch tools 1:1 to FastAPI routes (contract-tested by `test_plugin_registry.py`).
  - `views/plugins/workbench.js` — shared list-and-detail renderer with search, permission gating, JSON/markdown/table/created-note renderers (`obsidian://open?vault=…&file=…` + copy path), deep links, and last-tool memory.
  - `views/notes.js` — folder-grouped list + filter, Edit/Preview toggle, `expected_version` optimistic locking (`409` reload/overwrite dialog), unsaved-changes guard, `Ctrl/Cmd+S`, breadcrumbs, Open in Obsidian.
  - `views/search.js` — debounced query (`AbortController`), highlighted snippets, score badges, keyboard navigation, empty/error retry states.
  - `views/graph-layout.js` — pure degree-based node cap (`150` default), search filter, and golden-angle radial layout (`test_graph_layout.mjs`).
  - `views/graph.js` — lightweight inline SVG renderer with pan/zoom, node search, click-to-open, `include_tag_edges` toggle, cap warning, raw JSON `<details>`.
  - `main.js` — shell bootstrap.

## Brand Icon & Color Tokens
- Single source of truth: served directly from package files (`GET /brand/icon.png` → `src/obsidian_mcp/icon.png`, `GET /favicon.ico` → `src/obsidian_mcp/icon.ico`, never copied into `static/`). Displayed at `32×32` CSS px.
- Color sampling from `icon.png` (96×96 RGBA PNG, `18,542` bytes): dark obsidian tile (`#101020`/`#202030`) with electric blue-indigo glow (`#303080`, `#304080`, `#40a0e0`, avg bright `#4e89d2`). Note: `icon.ico` currently holds identical PNG bytes (`\x89PNG`).
- Reconciled accent: **`#4f56d8`** (light, white text `5.75:1`) and **`#535ce0`** / **`#93a2ff`** (dark). Sidebar background `#141622` (light mode) / `#0c0e15` (dark mode).
- Verified contrast ratios (automated Python luminance check against `tokens.css`):
  - Light: ink/surface `17.97:1`, muted/surface `6.20:1`, accent-ink/accent-soft `7.46:1`, white/accent `5.75:1`, success `6.48:1`, warn `6.95:1`, danger `6.90:1`.
  - Dark: ink/surface `14.87:1`, muted/surface `6.96:1`, accent-ink/accent-soft `6.16:1`, white/accent `5.28:1`, success `9.67:1`, warn `9.11:1`, danger `8.55:1`.

## Keyboard Shortcuts
| Shortcut | Action |
|---|---|
| `Ctrl / Cmd + K` | Open command palette |
| `?` | Open keyboard shortcuts help (ignored inside inputs/editors) |
| `↑ / ↓` | Move selection in command palette or search results |
| `Enter` | Open selected result or run command |
| `Esc` | Close active dialog or command palette (restores focus) |
| `Ctrl / Cmd + S` | Save active note (inside Notes view) |

## Vault Manager & Wizard Parity Notes
- Shared store: `.env` `OBSIDIAN_MCP_VAULTS='<json>'` (POSIX forward-slash paths so `python-dotenv` never corrupts Windows backslashes). Keys are stored plaintext on disk in `.env` (same protection as `setup_wizard.py`) and are write-only via HTTP API (`rest_key_set` + `rest_key_hint`).
- Switching the active vault via `PUT /api/vaults/active` updates the **Web UI process only**. Separate stdio MCP processes keep their own active vault until restarted (or addressed per call via `vault="<name>"`). Streamable HTTP MCP sessions track active vault per `mcp-session-id`.
- Wizard parity: both Tk wizard and Web UI share name, path, mode (`auto`/`filesystem`/`rest`), host, port, and per-vault API key; Web UI also exposes `description` and live connection probing (`POST /api/vaults/{name}/test`).

## How to add a view or plugin tool
- **New view:** add `<section id="view-myview" class="view">`, add sidebar `.nav-btn[data-view="myview"]`, add to `VIEW_TITLES` in `js/router.js`, register `onRoute("myview", ...)` in `js/views/`, import in `js/main.js`.
- **New plugin tool:** add one declarative object to `PLUGIN_TOOLS` in `js/views/plugins/registry.js`. `_test_/unit/web/test_plugin_registry.py` automatically verifies its route, HTTP method, and `PermissionAction` against the live FastAPI app.

## QA & Performance Summary (U09)
- **Static payload:** 24 files, `237,734` bytes (`232.2 KiB`) uncompressed total; zero external CDN/font/script requests.
- **5k-note `/api/overview` benchmark:** `10.72 ms` avg (cached `BacklinkIndex.stats()` — no vault `rglob` on poll).
- **2k-note graph layout benchmark (`test_graph_layout.mjs`):** `22.7 ms` with degree-based node cap (`150`).
- **Static audit results:**

| Check | Severity | Status | Notes |
|---|---|---|---|
| External CDN asset URLs | High | Pass | None in HTML/CSS/JS |
| Duplicate HTML IDs | High | Pass | None |
| Landmarks (`header`, `nav`, `main`, skip link) | High | Pass | All present |
| `aria-live` regions (toasts, activity feed, palette, search/graph meta) | Medium | Pass | Present |
| Explicit `<label for=...>` associations in `index.html` | Medium | Fixed | Fixed 5 unlabelled controls (`adapter-vault`, `adapter-key`, `adapter-host`, `adapter-port`, `rules-textarea`) |
| `prefers-reduced-motion` | Medium | Pass | Global rule in `shell.css` + palette rule in `components.css` |
| Mobile `390px` horizontal overflow guard & `44px` touch targets | Medium | Fixed | Added `overflow-x: clip` at `<=520px`; `44px` targets already present at `<=900px` |
| Token contrast pairs (light & dark) | High | Pass | All measured pairs `5.28:1`–`17.97:1` |
| Verification scope | Note | Automated | Static/API/Node/pytest checks verified in headless Linux CI environment. Visual browser screenshots & screen-reader walkthroughs were **not** run in this environment (no Playwright/screen reader installed) and are not claimed as tested. |
