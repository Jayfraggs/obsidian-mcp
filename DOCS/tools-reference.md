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




