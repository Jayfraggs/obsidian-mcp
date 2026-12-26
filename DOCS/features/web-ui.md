# Feature: Web UI Architecture & Design System

## Structure (`src/obsidian_mcp/web/static/`)
- `index.html` — app shell, inline no-flash theme init, inline SVG sprite (no emoji, no CDN requests), views inside `<main>`.
- `css/`
  - `tokens.css` — light & dark theme CSS custom properties (`:root`, `[data-theme="dark"]`, `@media (prefers-color-scheme: dark)`).
  - `shell.css` — fixed top bar, dark obsidian sidebar (`232px`), collapsible Plugins group, mobile drawer (`<900px`), skip link, focus rings, `prefers-reduced-motion`.
  - `components.css` — buttons, cards, stat cards, chips, monospace code chips, badges, tables, forms, tabs, dialogs, command palette, activity feed, vault cards, plugin workbench, toasts, states.
- `js/` (plain ES modules, zero build step)
  - `api.js` — single auth-aware network seam (`#token=` fragment → `sessionStorage`, `Authorization: Bearer`, `401` event hook, `GET`/`POST`/`PUT`/`DEL`).
  - `state.js` — shared reactive state store.
  - `ui.js` — `toast`, `safe`, `escapeHtml`, `icon`, `confirmDialog`, `openInObsidianUrl`, `applyTheme`/`cycleTheme`, recents.
  - `router.js` — hash routing (`#/overview`, `#/vaults`, `#/notes`, `#/plugins/<tool>`, ...), `aria-current="page"`, focus-to-heading, dynamic `<title>`.
  - `legacy.js` — existing view handlers preserved intact (progressively upgraded in U03–U08).
  - `main.js` — shell bootstrap.

## Brand Icon & Color Tokens
- Single source of truth: served directly from package files (`GET /brand/icon.png` → `src/obsidian_mcp/icon.png`, `GET /favicon.ico` → `src/obsidian_mcp/icon.ico`, never copied into `static/`). Displayed at `32×32` CSS px (crisp at 2× on 96×96 native artwork).
- Color sampling from `icon.png` (96×96 RGBA PNG, `18,542` bytes): dark obsidian tile (`#101020` / `#202030`) with electric blue-indigo glow (`#303080`, `#304080`, `#40a0e0`, average bright `#4e89d2`). Note: `icon.ico` currently holds identical PNG bytes (`\x89PNG`).
- Reconciled accent: **`#4f56d8`** (light, white text `5.75:1`) and **`#535ce0`** / **`#93a2ff`** (dark). Sidebar background `#141622` (light mode) / `#0c0e15` (dark mode).
- Verified WCAG AA contrast (`≥4.5:1`) across every primary text, muted text, badge, and accent pair in both themes:
  - Light: ink/surface `17.97:1`, muted/surface `6.20:1`, white/accent `5.75:1`, accent-ink/soft `7.46:1`, success `6.48:1`, warn `6.95:1`, danger `6.90:1`, sidebar-text `12.33:1`, sidebar-muted `6.95:1`.
  - Dark: ink/surface `14.87:1`, muted/surface `6.96:1`, accent-ink/surface `7.45:1`, white/accent `5.28:1`, success `9.67:1`, warn `9.11:1`, danger `8.55:1`.

## How to add a view
1. Add `<section id="view-myview" class="view">...</section>` inside `<main>` in `index.html` with a `<div class="view-header"><h1>Title</h1>...</div>`.
2. Add a `<button type="button" class="nav-btn" data-view="myview">` in the appropriate sidebar group with an inline sprite `<use href="#ic-...">`.
3. Add `myview: "My View"` to `VIEW_TITLES` in `js/router.js`.
4. Register `onRoute("myview", ({ param, query }) => ...)` in a module under `js/views/` and import it in `js/main.js`.

## No-feature-loss inventory (U01 baseline)
- Views (13 preserved): `notes`, `search`, `knowledge`, `graph`, `dataview`, `tasks`, `templater`, `excalidraw`, `omnisearch`, `permissions`, `settings`, `rules`, `docs`.
- New shell views (4): `overview`, `vaults`, `activity`, `review-links`.
- Tabs (22 preserved): `moc`, `atomic`, `dv-dashboard`, `dv-fields`, `dv-query`, `tasks-browse`, `tasks-create`, `tasks-note`, `tpl-browse`, `tpl-apply`, `tpl-create`, `ex-arch`, `ex-concept`, `ex-parse`, `om-optimise`, `om-bulk`, `doc-dataview`, `doc-tasks`, `doc-templater`, `doc-excalidraw`, `doc-omnisearch`, `doc-mcp`.
