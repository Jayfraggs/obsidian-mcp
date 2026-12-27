# U05 — Permissions screen
Branch `ui/permissions` · Needs: U01, U02; main 05 (annotations) strongly preferred · Risk: medium

## Goal
Make the active permission profile understandable and safe to change.

## Step 0 (read-only)
Read `permissions.py` (profiles, `PermissionAction`, `READ_ACTIONS`, mapping from tool → action) and the
current `/api/permissions/profile` routes. Check whether main prompt 05's annotation table exists to reuse.

## Work items
1. `GET /api/permissions/matrix`: every registered tool with `group` (read / write / destructive), `action`,
   `title`, and `allowed` per profile. **Derived on the server** from `permissions.py` / annotations — the JS
   must not hard-code tool lists, so they cannot drift.
2. Profile cards (Read only / Safe write / Admin) with plain-language descriptions and live tool counts;
   selecting one calls the existing `PUT /api/permissions/profile`.
3. Switching **up** to Admin requires an accessible confirmation dialog stating what becomes possible
   (delete, rename, move, bulk replace) and that the change applies to all connected AI clients on this
   machine for this vault. Switching down applies immediately with a toast.
4. Tool list grouped Read / Write / Destructive: monospace tool chips; disallowed chips look disabled with a
   "Needs Admin" label (not colour alone); filter box; counts per group.
5. Blocked-calls banner using U02 (`outcome=blocked`, today) with a link to the filtered Activity page.
6. Honest scope: per-tool overrides are **out of scope** unless the backend already supports them.
7. Reflect the profile chip in the top bar immediately after a change.

## Tests
Matrix endpoint matches `permissions.py` for every profile (parametrised); no tool missing/extra vs the
registered set; confirmation required for Admin (UI smoke or API contract); profile switch updates the chip.

## Acceptance
Changing `permissions.py` changes the screen without touching JS; destructive group matches annotations; docs updated.

Follow the Finish protocol in the main pack's `00_CONTEXT.md`.
