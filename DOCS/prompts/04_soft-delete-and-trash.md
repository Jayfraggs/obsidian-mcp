# 04 — Soft delete and trash
Branch `feat/soft-delete` · Depends on: 02 · Risk: medium

## Goal
`delete_note` is recoverable by default, and tells the caller what it just orphaned.

## Verified facts (re-verify)
- `FilesystemAdapter.delete_note` → `note_path.unlink()` (permanent).
- REST adapter → `DELETE /vault/{path}`; whether Obsidian trashes it is **unverified**.

## Step 0 (read-only)
1. Check Obsidian's behaviour: the `trashOption` setting in `.obsidian/app.json` (values believed to
   be system / local / none — medium confidence on names). Verify against a real file or docs.
2. Find every place that lists/indexes/searches files and confirm how `.trash` is treated today
   (`_is_excluded`, `BacklinkIndex`, `list_files`, watchdog).
3. Check what the REST API does on DELETE.

## Work items
1. Config `OBSIDIAN_MCP_DELETE_MODE = trash | permanent` (default `trash`). Add to `config.py`,
   `.env.example`, setup wizard if it surfaces settings, and the web UI settings if applicable.
2. Trash implementation (filesystem): move to `<vault>/.trash/<original relative path>`; on name
   collision append a UTC timestamp before the extension. Use atomic move semantics where possible.
3. Ensure `.trash` is excluded from list, search, graph, backlink index, duplicates, tag/metadata
   scans, so trashed notes never appear as link sources or search hits.
4. Return shape: `{"deleted": path, "trashed_to": ..., "mode": ..., "orphaned_links_from": [paths]}`
   using the backlink index (extend the existing return, keep old keys).
5. New tools: `list_trash(limit)` (read) and `restore_note(trash_path, destination=None)` (write;
   refuses to overwrite an existing note). New `PermissionAction`s, correct classification.
6. REST adapter: implement trash via read → write to `.trash/...` → delete, with the partial-failure
   handling from 02, **or** raise a clear unsupported error for trash mode. Choose after Step 0.
7. `permanent` mode keeps today's behaviour and still returns `orphaned_links_from`.
8. Out of scope: auto-purge / `empty_trash` (destructive; leave to the user and Obsidian).

## Tests
Trash + restore round trip; collision naming; `.trash` invisible to search/index; permanent mode;
read_only blocks restore; restoring over an existing note refused; orphan report correct; both adapters.

## Acceptance
Default delete never loses data; docs state clearly how to recover a note and how to opt out.

Follow the Finish protocol in `00_CONTEXT.md`.
