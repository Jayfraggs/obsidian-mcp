# U08 — Notes, Search, Knowledge and Graph views
Branch `ui/core-views` · Needs: U01 (main 02 and 06 improve it) · Risk: medium

## Goal
Bring the everyday views up to the new standard without changing what they can do.

## Step 0 (read-only)
Inventory what each view does today and what graph rendering it uses (library or custom). Do not add a
heavy graph dependency; reuse or write a small SVG/canvas renderer if needed and justify it.

## Work items
1. **Notes:** folder tree + list, preview, and editor. Editing sends `expected_version` if main prompt 02 is
   merged and surfaces a clear "this note changed — reload or overwrite?" dialog on conflict. Unsaved-changes
   guard; keyboard save. Breadcrumbs. Open-in-Obsidian link.
2. **Search:** query box with debounce, result list with highlighted snippets and score hints, keyboard
   navigation, empty/error states. Works with whichever backend (fuzzy or FTS5) is merged; shows the backend in use only if the API reports it.
3. **Knowledge tools** (MOC builder, atomic notes, duplicates, backlink/tag suggestions, PARA/Johnny Decimal):
   present as part of the Plugins workbench pattern where sensible (coordinate with U07; do not duplicate work).
4. **Graph:** relationship graph with pan/zoom, node search, click-to-open note, link/tag edge toggles
   (`include_tag_edges`), performance guard for large vaults (cap nodes, say so, offer filters).
5. Shared states: skeleton loaders, empty states with a next action, error banners with retry.

## Tests
View smoke tests with mocked `api()`; graph cap logic unit test; conflict dialog flow (if 02 merged).

## Acceptance
All inventory rows preserved; keyboard-only operation of notes and search; graph usable on a 2k-note fixture.

Follow the Finish protocol in the main pack's `00_CONTEXT.md`.
