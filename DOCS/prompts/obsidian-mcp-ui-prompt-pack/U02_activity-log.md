# U02 — Activity log (backend + feed component)
Branch `feat/activity-log` · Needs: main 05 helpful (shared tool-wrapper) · Risk: HIGH (touches every tool call)

## Goal
Record what AI clients do to the vault and show it live. This is the concept's biggest new capability.

## Step 0 (read-only)
1. **Process topology (critical):** is the web UI a separate process from the MCP stdio server? (Check
   `server_launcher.py`, `__main__.py`, `web/app.py`.) If yes, an in-memory log is useless — the store must be
   shared across processes. Write down what you found.
2. Find the single choke point where every tool call can be observed (the registration wrapper from main
   prompt 05, or the permission check). Avoid editing 76 tools individually.
3. Find config/cache dir conventions (`_cache_path_for_vault` in `vault/index.py`).

## Work items
1. Store: SQLite (stdlib, WAL, short transactions) per vault or one global file with a `vault` column —
   decide, justify. Written by the MCP process, read by the web process. Table `events(id, ts, vault,
   tool, action, targets, outcome, summary, duration_ms, client)`; index on `(vault, id)`.
2. Outcomes: `ok`, `blocked` (permission profile), `error`. Capture blocked calls — the Permissions screen uses them.
3. **Privacy:** store paths and short summaries, never note contents. Diffs are opt-in
   (`OBSIDIAN_MCP_ACTIVITY_DIFFS=1`), size-capped, and off by default. Setting to disable logging entirely.
   Retention: default 30 days or 5,000 rows, pruned on write (cheap), configurable. Redact anything key-like.
4. Wrapper records timing and outcome without altering tool behaviour or return values; a logging failure
   must never fail or slow a tool call (swallow + debug log; bounded queue if writing is async).
5. API: `GET /api/activity?limit&before_id&vault&outcome&tool` and `GET /api/activity/summary` (counts today,
   blocked today). Live updates by polling with `since_id` every ~2 s (SSE only if justified). Add the
   auth dependency from main prompt 10 if merged.
6. UI: reusable `activity-feed` component (rows: time, tool chip in monospace, target, outcome badge, optional
   action buttons) used on Overview and a full **Activity** page with filters (outcome, tool, text) and
   pagination. Action buttons appear only when the capability exists: Restore (main 04 merged), View diff
   (diffs enabled). Pause/resume, newest-first, `aria-live="polite"` for new rows without stealing focus.
7. Clear-log control with confirmation.

## Tests
Cross-process write/read test (two connections); wrapper records ok/blocked/error and never alters results;
a failing log write doesn't break a tool; retention pruning; no content leaked into rows; API pagination and
filters; polling `since_id`; both vault ids.

## Acceptance
Calls made through the MCP test harness appear in `/api/activity`; docs describe schema, privacy defaults, retention.

Follow the Finish protocol in the main pack's `00_CONTEXT.md`.
