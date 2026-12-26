# MCP Tools Reference

This document lists MCP tools provided by the Obsidian MCP server and
notes about their behaviour and safety.

## delete_folder

- **Name:** `delete_folder`
- **Description:** Delete a vault folder. This operation is destructive.
- **Parameters:**
  - `path: str` — Vault-relative folder path (e.g. `Projects/Old`)
  - `recursive: bool` — When `False` (default) the folder must be empty.
  - `confirm: bool` — Must be `True` to actually perform deletion.
- **Returns:** `{"path": "<vault_rel>", "deleted": True}` on success.

### Safety

- The server refuses to delete the vault root directory.
- The delete operation requires `confirm=True` to proceed.
- Permission profiles may prevent deletes entirely (see `Permission profiles`).
- For filesystem-backed adapters the directory tree is removed via
  `shutil.rmtree` after files are deleted through the adapter.

### Example

```
delete_folder("Projects/Old", recursive=True, confirm=True)
```

## Version tokens and stale-write protection

`read_note`, `create_note`, `update_note`, `append_note`, and `str_replace_note` return a
`version` field (`sha256:<hex>`). On the filesystem adapter the hash is computed over the
exact on-disk bytes (so line-ending changes also change the token); on the REST API adapter
it is computed over the raw HTTP response body.

The following tools accept an optional `expected_version: str | None = None`:

- `update_note`
- `append_note`
- `str_replace_note`
- `delete_note`
- `move_note`
- `rename_note`

When `expected_version` is omitted (`None`), legacy unchecked behaviour is preserved.
When supplied and it does not match the current version, the server raises `ConflictError`
(`code: "conflict"`) telling the caller to re-read the note and retry.

**REST adapter limitation:** The Obsidian Local REST API has no mtime or conditional
`If-Match` PUT. Version checks re-read the note and compare its SHA-256 hash immediately
before writing, which narrows — but cannot eliminate — the race window for concurrent edits.
If REST `move_note` writes the destination and fails to delete the source, it raises
`PartialOperationError` (`code: "partial_operation_failed"`) naming both paths.

## Link-aware `move_note` and `rename_note`

`move_note` and `rename_note` now default to `update_links=True` (**intentional behaviour
change**) and also accept `dry_run: bool = False` and optional
`exception_rules: list[dict] | None = None` (same rule schema as `str_replace_vault`).

Both return:

```json
{
  "from": "Inbox/Old.md",
  "to": "Archive/New.md",
  "links_updated": [{"path": "Ref.md", "count": 2}],
  "skipped": [{"path": "Locked.md", "reason": "frontmatter rule matched 'status: locked'"}],
  "ambiguous": [{"path": "Other.md", "count": 1, "reason": "old stem 'Old' is shared by multiple notes"}]
}
```

### Supported link forms
- **Wikilinks & embeds:** `[[Note]]`, `[[Note|alias]]`, `[[Note\|alias]]`, `[[Note#Heading]]`, `[[Note#^block]]`, `[[Note#Heading|alias]]`, `[[folder/Note]]`, `[[folder/Note.md]]`, `![[Note]]`, and wikilinks inside YAML frontmatter strings.
- **Markdown links & embeds:** `[text](Note.md)`, `[text](folder/Note.md)`, `[text](folder/My%20Note.md#Heading)`, `[text](<folder/My Note.md>)`, relative `../` paths, and `![alt](folder/Note.md)`.
- Matching is case-insensitive.
- Fenced code blocks (`` ``` `` / ``~~~``), inline code spans (`` `...` ``), and `%%...%%` comments are skipped.

### Ambiguity, moves, and rollback
- **Same-stem move:** only path-qualified links matching the old path are rewritten; stem-only wikilinks stay valid and untouched.
- **Ambiguous old stem:** if more than one `.md` file shares the old stem, stem-only links are **not** rewritten and are reported under `ambiguous`; path-qualified links are still rewritten.
- **Rollback:** all link updates are written first (atomically on filesystem) and the target note is moved last. If any write or the final move fails, earlier writes are restored in reverse order; if a rollback itself fails, `PartialOperationError` names the affected paths.
- **REST adapter:** when `BacklinkIndex` is unavailable, candidates come from a bounded scan (first 500 `.md` notes) with a warning logged.
- **Permissions:** `MOVE_NOTE` and `RENAME_NOTE` remain **admin-only** in `permissions.py` (covering rewrites across other notes).

## Soft delete and trash (`delete_note`, `list_trash`, `restore_note`)

By default (`OBSIDIAN_MCP_DELETE_MODE=trash`), `delete_note` moves notes to
`<vault>/.trash/<relative-path>` instead of permanently unlinking them. On a name
collision inside `.trash/`, a UTC timestamp (`-YYYYMMDDTHHMMSSZ`, with numeric suffix
if needed) is appended before the extension.

Set `OBSIDIAN_MCP_DELETE_MODE=permanent` in `.env` to opt out and permanently delete
notes.

### `delete_note` return shape
Existing `"path"` and `"deleted": true` keys are preserved and extended with:

```json
{
  "path": "Projects/Old.md",
  "deleted": true,
  "trashed_to": ".trash/Projects/Old.md",
  "mode": "trash",
  "orphaned_links_from": ["Index.md"]
}
```

### Recovery tools
- `list_trash(limit=100)` (`read_only`+): lists files in `<vault>/.trash/` (filesystem adapter only; raises `VaultOperationError` on REST because the Local REST API hides dot-folders).
- `restore_note(trash_path, destination=None)` (`safe_write`+): restores a trashed file back into the vault. Refuses to overwrite an existing note (`NoteAlreadyExistsError`) and rejects paths outside `.trash/`.
- `.trash/` is excluded from `list_files`, `list_folders`, `search_notes`, `BacklinkIndex`, and all scans built on `list_files()`.
- Auto-purge / `empty_trash` is intentionally out of scope.

## MCP Tool Annotations

Every registered MCP tool (78 in multi-vault mode, 75 in single-vault mode) declares
a human-readable `title` and MCP `ToolAnnotations` via `AnnotatedToolServer`
(`src/obsidian_mcp/tools/annotations.py`):

- **Important:** annotations are **client hints only** (for confirmation prompts and UI
  badges), **not enforcement**. `PermissionService` (`OBSIDIAN_MCP_PERMISSION_PROFILE`)
  remains the enforcement layer.
- `readOnlyHint`: derived directly from `TOOL_ACTION_MAP[name] in READ_ACTIONS`
  (`src/obsidian_mcp/permissions.py`).
- `destructiveHint=True`: set strictly for `delete_note`, `move_note`, `rename_note`,
  `update_note`, and `str_replace_vault`.
- `idempotentHint=True`: set for all read-only tools plus `update_note` and
  `vault_switch`.
- `openWorldHint=False`: all tools operate on the local vault (or local REST API plugin).

Adding a new tool without registering it in `TOOL_ACTION_MAP` raises `KeyError` at
server startup and fails `_test_/unit/tools/test_annotations.py` in CI.

## Search index (`OBSIDIAN_MCP_SEARCH_BACKEND`)

On local filesystem vaults, `search_notes` defaults to a persistent SQLite FTS5
index (`OBSIDIAN_MCP_SEARCH_BACKEND=fts`, stored beside the backlink cache in
`<tempdir>/obsidian-mcp/<slug>-<hash8>.fts.sqlite3`, WAL mode). Set
`OBSIDIAN_MCP_SEARCH_BACKEND=fuzzy` for the legacy per-query `rapidfuzz` scan.

- **Incremental & shared watcher:** stat-scans `(mtime_ns, size)` on startup and
  reuses `BacklinkIndex`'s single watchdog observer for live updates. Excludes
  `.obsidian`, `.trash`, and atomic temp files.
- **Query handling:** supports quoted phrases (`"exact phrase"`) and prefix
  wildcards (`proj*`); neutralizes FTS operators (`:`, `-`, `^`, unbalanced quotes).
  Zero-hit queries fall back to `rapidfuzz` over cached titles/paths only.
- **Scoring:** `bm25()` with weights `title=10, headings=4, tags=3, body=1`,
  normalised monotonically to `[50, 100)` via `round(50.0 + 50.0 * mag / (mag + 1.0), 2)`
  so matches stay positive even in 1–2 note corpora where IDF collapses.
- **Fallback & recovery:** automatically falls back to fuzzy when FTS5 is missing;
  corrupt/locked DBs are deleted and rebuilt once with a warning log. REST adapter
  continues using Obsidian's `/search/simple/`.
- **Observability:** `vault_status` includes a `search_index` summary
  (`backend`, `ready`, `note_count`, `last_updated`).
- **Benchmark** (`_test_/bench/bench_search.py`, synthetic notes, Linux / Py 3.12):
  - `n=1000`: build `638.5 ms` | fuzzy p50 `263.6 ms` / p95 `281.1 ms` | FTS5 p50 `0.14 ms` / p95 `2.21 ms`
  - `n=5000`: build `6781.5 ms` | fuzzy p50 `1369.6 ms` / p95 `1394.5 ms` | FTS5 p50 `0.15 ms` / p95 `9.87 ms`

## Properties (frontmatter) and tags tools

Surgical YAML frontmatter editing (`src/obsidian_mcp/vault/properties.py`) keeps
untouched comments, key order, quote styles, and literal block scalars (`|`)
byte-for-byte intact. Invalid YAML raises `VaultOperationError` without touching
the file. All writes use `atomic_write_text` and accept `expected_version`.

- **Reads (`read_only`+):**
  - `get_properties(path)` → `{path, properties, version}`
  - `list_tags(min_count=1, nested=True)` → `[{tag, count}]`
  - `find_notes_by_tag(tag, include_nested=True)` → `[path, ...]`
- **Writes (`safe_write`+):**
  - `set_properties(path, properties, merge=True, expected_version=None)` → `{path, properties, reformatted, version}` (`reformatted=True` only when `merge=False` replaces commented YAML)
  - `delete_properties(path, keys, expected_version=None)` → `{path, removed, properties, reformatted, version}`
  - `add_tags(path, tags, expected_version=None)` → `{path, tags, added, version}`
  - `remove_tags(path, tags, expected_version=None)` → `{path, tags, removed, version}`
  - `rename_tag(old, new, dry_run=True, exception_rules=None)` → `{dry_run, old, new, updated, skipped}` (defaults to `dry_run=True`; updates frontmatter and inline `#tag` outside code/comments, including nested children `old/child` → `new/child`; honours `str_replace_vault` skip rules; marked `destructiveHint=True`).

Tag rules match Obsidian: case-insensitive, nested `/` paths, frontmatter `tags`
may be a list or comma/space-separated string, inline `#tag` ignores code blocks,
inline code, comments, and heading markers, and purely numeric tags are invalid.

## Daily and periodic notes

Read-only config loader (`src/obsidian_mcp/vault/periodic.py`) resolves per-vault
settings without writing under `.obsidian/`:

1. `.obsidian/plugins/periodic-notes/data.json` (`daily`, `weekly`, `monthly` objects with `enabled`, `folder`, `format`, `template`)
2. `.obsidian/daily-notes.json` (core Daily Notes, applies to `daily` only)
3. Defaults: vault root (`""`), formats `YYYY-MM-DD` (daily), `GGGG-[W]WW` (weekly), `YYYY-MM` (monthly), no template.

Dates are ISO `YYYY-MM-DD` strings interpreted in the **server-local timezone** (no
natural-language parsing). Supported Moment.js tokens: `YYYY`, `YY`, `GGGG`, `gggg`,
`MMMM`, `MMM`, `MM`, `M`, `DD`, `D`, `dddd`, `ddd`, `WW`, `W`, `ww`, `w`, and
`[literal]`. Unsupported tokens raise `VaultOperationError` instead of producing a
wrong filename.

Templates expand core `{{date}}`, `{{date:FMT}}`, `{{time}}` (`HH:MM`), and
`{{title}}` placeholders. If Templater `<% ... %>` tags are present, static tags are
delegated to `TemplaterService` (note: `tp.date.now()` uses today's date, not a
backdated `date` parameter; dynamic `<%* ... %>` blocks are preserved untouched).

- **Reads (`read_only`+):**
  - `daily_note_get(date=None)`
  - `periodic_note_get(period, date=None)` (`period`: `daily` | `weekly` | `monthly`)
- **Writes (`safe_write`+):**
  - `daily_note_create(date=None)` (idempotent — returns existing note with `created: false`)
  - `daily_note_append(content, date=None, section=None, expected_version=None)` (creates note if missing; appends at end of named heading section or creates heading)
  - `periodic_note_create(period, date=None)` (idempotent)
  - `periodic_note_append(period, content, date=None, section=None, expected_version=None)`

### Example
```text
daily_note_create("2026-12-26")
daily_note_append("- Shipped periodic notes", date="2026-12-26", section="Log")
periodic_note_create("weekly", "2026-12-26")
```

## Attachments

Binary attachment helpers (`src/obsidian_mcp/vault/attachments.py`) and adapter
methods (`read_bytes`, `write_bytes`, `list_attachments`) enforce path safety via
`VaultPathResolver.resolve_file_path` (rejects POSIX, Windows drive, and UNC absolute
paths, `..` traversal including backslash variants, NUL bytes, and symlinks outside
the vault).

### Defaults and limits
- **Max size:** `OBSIDIAN_MCP_ATTACHMENT_MAX_BYTES` (default `5242880` = 5 MiB).
  Applies to both `save_attachment` payloads and `read_attachment` inline image returns.
- **Extension allowlist:** `OBSIDIAN_MCP_ATTACHMENT_ALLOWED_EXTENSIONS`
  (comma-separated; empty = safe defaults covering common images `.png`/`.jpg`/`.jpeg`/`.gif`/`.webp`/`.bmp`/`.ico`/`.tif`/`.tiff`/`.avif`,
  documents `.pdf`/`.txt`/`.csv`/`.json`/`.canvas`/Office/ODT, audio, video, and `.zip`).
  Executables and active scripts (`.exe`, `.sh`, `.bat`, `.ps1`, `.py`, `.js`, `.html`, `.svg`, etc.)
  are excluded by default.
- **Default save folder:** read-only lookup of `attachmentFolderPath` in `.obsidian/app.json`
  when `path` has no directory prefix; falls back to vault root (`""`) when missing,
  invalid, `"/"`, `"."`, or `"./..."`.
- **Exclusions:** `.obsidian`, `.trash`, `.git`, `copilot`, `node_modules`, dot-dirs,
  and atomic temp files are excluded from listings.

### Tools
- `list_attachments(folder=None, ext=None)` (`read_only`+): filesystem adapter only
  (REST adapter raises `VaultOperationError` because recursive listing and dot-folder
  exclusion vary across plugin versions).
- `read_attachment(path)` (`read_only`+): returns MCP `ImageContent` for common image
  types (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`) up to `attachment_max_bytes`; returns
  metadata only (`mime_type`, `size_bytes`, `is_image`, `content_included: false`) for
  other types or oversized images.
- `save_attachment(path, data_base64, overwrite=False)` (`safe_write`+): validates base64,
  size cap, and allowlist; writes atomically; refuses overwrite unless `overwrite=True`.
- `find_orphan_attachments()` (`read_only`+): parses `![[x]]`, `[[x.ext]]`, `![alt](x)`,
  and local `[text](x)` links outside code blocks, inline code, and `%%...%%` comments.

## JSON Canvas 1.0

Validated Pydantic models and deterministic layouts live in `src/obsidian_mcp/plugins/canvas.py`
(spec: `https://jsoncanvas.org/spec/1.0/`).

- **Validation rules:** top-level `nodes` and `edges` arrays; node types `text`/`file`/`link`/`group`;
  unique 16-char lowercase hex IDs; strict integer `x`/`y`/`width`/`height` with positive size;
  color presets `"1"`–`"6"` or `#RRGGBB`; `file.subpath` must start with `#`; edges must reference
  existing node IDs.
- **Unambiguous repairs only:** missing top-level `nodes`/`edges`, missing node/edge `id`, and
  exact integral floats (e.g. `10.0` → `10`). Malformed documents are rejected with `VaultOperationError`.
- **Generic note-tool guard:** because `resolve_note_path` accepts `.canvas`, `create_note` and
  `update_note` route `.canvas` writes through `CanvasService.write_raw`; `append_note` and
  `str_replace_note` reject `.canvas` edits.
- **Note on verification:** generated `.canvas` files were validated against the JSON Canvas 1.0
  schema rules in unit tests, **not** opened inside a live Obsidian desktop client.

### Tools
- `canvas_read(path)` (`read_only`+)
- `canvas_create(path, nodes=None, edges=None, overwrite=False)` (`safe_write`+)
- `canvas_add_node(path, node, expected_version=None)` (`safe_write`+)
- `canvas_add_edge(path, edge, expected_version=None)` (`safe_write`+)
- `canvas_from_notes(path, paths, layout="grid"|"radial", overwrite=False)` (`safe_write`+)

## MCP Resources and Prompts

Tools remain the primary interface; read-only resources and workflow prompts are
registered automatically in `create_server()` via `src/obsidian_mcp/tools/resources.py`.

> **Client support caveat:** Not all MCP clients surface resources or prompts in their
> UI. These handlers were verified programmatically against FastMCP's
> `list_resources()`, `list_resource_templates()`, `read_resource()`, `list_prompts()`,
> and `get_prompt()` in unit tests (not tested in Claude Desktop or other external clients).

### Resources (read-only, permission-checked as `LIST_FILES` / `READ_NOTE`)
- `obsidian://vaults` (`application/json`) — configured vaults without secrets/API keys (capped at `50`).
- `obsidian://{vault}/note/{path}` (`text/markdown`) — reads note content (capped at `200,000` UTF-8 bytes with truncation footer). **Nested paths must percent-encode slashes as `%2F`** (e.g. `obsidian://default/note/Projects%2FPlan.md`) because FastMCP URI templates match `[^/]+` per segment. Traversal (`..`), absolute paths, and `.obsidian`/`.trash`/dot-files are rejected.
- `obsidian://{vault}/tags` (`application/json`) — tag counts (capped at `200` entries with `truncated` flag).

### Prompts
- `daily_review(date="")` — guides a daily note review + task summary.
- `weekly_synthesis(date="")` — synthesizes notes and tasks into a weekly note.
- `inbox_triage(folder="Inbox")` — reviews inbox notes and proposes PARA filing + tags.
- `find_orphans()` — finds disconnected notes and unreferenced attachments.
- `moc_for_topic(topic)` — builds a Map of Content for a topic.
- `vault_health_check()` — read-only hygiene audit (duplicates, orphan attachments, tags, searchability).

Every backticked tool name referenced by these prompts is verified against the live
registered tool list by `_test_/unit/tools/test_resources_and_prompts.py`.


