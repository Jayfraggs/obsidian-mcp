# U03 — Overview page
Branch `ui/overview` · Needs: U01, U02 · Risk: medium

## Goal
The landing page: stats, live activity, health, quick actions — all backed by real data.

## Step 0 (read-only)
Decide what is **verifiable**. The concept shows "Claude Desktop connected"; the web UI has no direct
knowledge of that. Define health from real signals only: adapter `health_check`, index state/freshness, last
MCP call time from the activity log (e.g. "Last MCP call 2 min ago" / "No MCP calls yet"), unresolved links
from the backlink index, trash count (if main 04 is merged).

## Work items
1. `GET /api/overview` aggregating (active vault): note count, index freshness, tools allowed vs total for the
   profile (from `permissions.py`, not hard-coded), calls today / blocked today, trash count (optional), health
   checks list with `ok|warn|error` + a human message + an optional action target.
2. Page layout per concept: four stat cards; live activity (reuse U02) ~2/3; health panel ~1/3 with a
   primary action when something needs attention (e.g. "Review links").
3. Review-links view: list unresolved wikilinks with source note and an "open note" action (read-only).
4. Quick actions row (new note, search, switch vault) — only those that exist.
5. States: first-run empty vault, no activity yet, adapter unreachable (explain how to fix, link to Vaults),
   index building (progress or "building…"). Never show a number you can't compute.
6. Top-bar status pill and this page use the same status source; keep wording identical.

## Tests
`/api/overview` shape, numbers match fixtures, profile-based tool counts, each health state; empty vault;
performance guard: the endpoint must not scan the whole vault on every poll (use cached/index data) — measure
on a 5k-note fixture and report.

## Acceptance
Every figure traces to a data source named in the PR; no invented stats; docs updated.

Follow the Finish protocol in the main pack's `00_CONTEXT.md`.
