# U01 — Design tokens, app shell, icon, routing
Branch `ui/shell-tokens` · Needs: main prompt 10 merged first (auth touches `app.js`/`api()`) · Risk: medium

## Goal
New foundation: tokens, grouped sidebar, top bar, icons, real brand icon, theme toggle, hash routing, and
the monolithic UI split into modules — with every existing view still working.

## Step 0 (read-only)
1. Re-verify the "Current UI" facts. Inventory every view/tab/form in `index.html` and every API call in
   `app.js` into a table (this is the no-feature-loss contract for the whole UI pack).
2. Find the brand icon (see `00_UI_CONTEXT.md`), open it, sample its colours, report them.
3. Check how the package ships `web/static` (wheel contents) so new files are included.

## Work items
1. **Tokens:** `static/css/tokens.css` (light + dark via `:root` and `[data-theme]`), from
   `reference/tokens.md`, with the accent reconciled to the icon. Design the dark theme (not in the concept)
   and verify contrast for text, borders, badges, focus rings in both.
2. **CSS split:** `tokens.css`, `shell.css`, `components.css` (buttons, cards, chips, badges, tables, forms,
   dialogs, toasts). Replace magic values with tokens. Delete dead rules.
3. **Shell:** sidebar groups Workspace / Intelligence / Plugins (collapsible, count) / Control
   (Vaults, Permissions, AI rules, Activity) / bottom Settings + Docs. Top bar: vault switcher (reads
   `/api/vaults`; switching uses `PUT /api/vaults/active`), search trigger (opens palette later — stub),
   permission-profile chip (from `/api/permissions/profile`), status pill (from `/api/status`; honest wording).
4. **Icons:** one inline SVG sprite, 16px, 1.6 stroke; no emoji anywhere.
5. **Brand:** icon as sidebar logo + favicon via package-file routes (see context rules). Add `<title>` per view.
6. **Theme:** follow `prefers-color-scheme`, plus a manual toggle (light/dark/system) persisted in
   `localStorage` inside try/catch; no flash of wrong theme on load.
7. **Routing:** hash routes (`#/overview`, `#/vaults`, …); deep links, back/forward, focus moves to the view
   heading on navigation, `aria-current="page"` on the active nav item.
8. **Modules:** `static/js/{api,router,state,ui}.js` + `views/*.js`, loaded as ES modules. `api()` stays the single
   network seam and keeps adding the auth token if main prompt 10 is merged. Existing views keep working,
   mounted inside the new shell (restyle only; their forms are redesigned in U07/U08).
9. A temporary Overview placeholder is acceptable; U03 builds the real page.

## Tests
Python (`TestClient`): `/` returns the shell; `/static/...` assets resolve; icon + favicon routes return
200 and correct content types; wheel/`artifacts` includes new static files. Browser smoke: optional
Playwright test in the dev extra, skipped when browsers are absent and never blocking CI; otherwise a
manual checklist in the PR covering every view in both themes.

## Acceptance
Every row of the inventory still works; both themes pass contrast checks; no CDN requests; icon visible as logo
and favicon; docs `DOCS/features/web-ui.md` started (structure, tokens, how to add a view).

Follow the Finish protocol in the main pack's `00_CONTEXT.md`.
