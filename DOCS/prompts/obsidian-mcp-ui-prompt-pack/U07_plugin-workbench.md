# U07 — Plugin workbench
Branch `ui/plugin-workbench` · Needs: U01 · Risk: medium (largest markup rewrite)

## Goal
Replace ~500 lines of repeated per-tool form markup with one list-and-detail pattern driven by a declarative registry.

## Step 0 (read-only)
Enumerate every existing plugin/knowledge/Excalidraw/Dataview/Tasks/Templater/Omnisearch tab and form
(they appear as `data-tab` values, e.g. atomic, moc, dv-dashboard/fields/query, tasks-browse/create/note,
tpl-apply, ex-arch/concept/parse, om-bulk/optimise, doc-*), with the API route, method, fields and result
rendering each uses. Output a 1:1 mapping table. **Nothing may be dropped.**

## Work items
1. Plugins page: left list grouped by plugin (Dataview, Tasks, Templater, Excalidraw, Omnisearch,
   Knowledge/Graph tools, Mathematica/DataCharts if exposed), search box, plugin status where detectable;
   right detail pane: title, one-line description, generated form, run button, result pane.
2. Declarative registry in JS (`views/plugins/registry.js`): per tool `{id, plugin, title, description, method,
   route, fields:[{name,label,type,placeholder,required,default}], result:{kind}}`. Form rendering, validation,
   busy/disabled state, error display and result rendering are written once.
3. Result renderers: JSON (collapsible), markdown preview, table, "created note" with an **Open in Obsidian**
   link (`obsidian://open?vault=…&file=…`, URL-encoded, using the active vault's name) and copy-path button.
4. Dangerous or write-capable tools show the profile requirement and are disabled with an explanation
   when the active profile blocks them (use the U05 matrix endpoint where possible).
5. Preserve deep links (`#/plugins/dataview-dashboard`) and remember the last used tool.
6. Remove the old markup only after parity is confirmed; delete dead CSS/JS.

## Tests
Registry-driven contract test: every registry entry's route exists in the FastAPI app with the right method
(introspect `app.routes`); mapping table reviewed against the inventory; smoke test of render + submit with
mocked `api()`.

## Acceptance
Mapping table shows 100% coverage; `index.html` shrinks substantially; adding a tool = adding a registry entry; docs updated.

Follow the Finish protocol in the main pack's `00_CONTEXT.md`.
