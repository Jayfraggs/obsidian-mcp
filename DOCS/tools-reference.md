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

