# Feature: Core MCP Tools

## Summary

This feature implements the Prompt 2 core Obsidian MCP tools on top of the Prompt 1 foundation.

## Scope

The feature adds note reading, creation, updating, appending, deletion, moving, renaming, searching, file listing, folder listing, metadata extraction, and backlink analysis.

## Architecture Fit

Core tools use a service-backed design:

- `obsidian_mcp.vault.*` modules own vault path safety, metadata extraction, and filesystem behavior.
- `obsidian_mcp.tools.core` owns MCP tool registration.
- `obsidian_mcp.__main__.main()` wires core tool registration into the server factory (`create_server`).

## Plugin Compatibility

The implementation parses common file patterns used by Dataview, Tasks, Templater, Excalidraw, and Omnisearch-friendly text search. It does not call Obsidian plugin runtime APIs.

## Safety

All paths are vault-relative and must resolve inside the configured vault. Operations reject path traversal, absolute paths, empty paths, duplicate creates, missing files, and invalid destination paths.

Filesystem note writes go through `atomic_write_text` (`obsidian_mcp.vault.atomic_io`): hidden non-`.md` temp file in the same directory, flush + `os.fsync`, mode preservation, `os.replace` with `PermissionError` retry/backoff (for Windows file locks), and cleanup on failure. Existing CRLF/LF line endings are preserved on write (new files use LF). Mutating `VaultService` calls accept optional `expected_version` (SHA-256 token returned by `read_note`) to raise `ConflictError` on stale writes, and serialize read-modify-write sequences with per-path `RLock`s (`PathLockRegistry`).

`move_note` and `rename_note` rewrite incoming wikilinks, embeds, and Markdown links by default (`update_links=True`) via `obsidian_mcp.vault.links`, skip notes matching `exception_rules`, leave ambiguous stem-only links untouched, support `dry_run=True`, and roll back prior edits on failure. `BacklinkIndex` (`_INDEX_VERSION = 2`) indexes internal `.md` Markdown links alongside wikilinks.

## Testing

Tests live under `_test_` and cover path safety, metadata extraction, the service layer, and tool registration behavior.

## Implemented Tool Names

- `read_note`
- `create_note`
- `update_note`
- `append_note`
- `delete_note`
- `move_note`
- `rename_note`
- `search_notes`
- `list_files`
- `list_folders`
