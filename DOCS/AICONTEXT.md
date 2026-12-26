# AI Context

Last updated: 2026-10-26

## Project State

This workspace is a greenfield Obsidian MCP server project. The root currently contains three prompt files:

- `01_environment_and_architecture.md`: foundation request for a production-grade Python MCP server.
- `02_core_mcp_server_and_tools.md`: core Obsidian note and file tools to implement after the foundation.
- `03_maxed_out_features_and_scaling.md`: advanced knowledge, organization, AI, cache, auth, and UI features for later phases.

The workspace is now a Git repository with the Python package under `src/obsidian_mcp`
and tests under `_test_`.

## Current Build Strategy

The selected implementation strategy is a staged foundation-first build:

1. Build the environment and architecture foundation from Prompt 1. Completed.
2. Add core MCP note and file tools from Prompt 2. Completed.
3. Add advanced and scaling features from Prompt 3. Local advanced tools completed; platform features deferred.

## Foundation Status

Prompt 1 is implemented as a Python 3.11+ package foundation with:

- MCP SDK integration through a server factory.
- Pydantic-based configuration.
- Centralized logging.
- Explicit application error classes.
- Modular architecture prepared for future tools.
- Type hints and docstrings.
- Tests stored under `_test_`.

Verification: `uv run --extra dev pytest` (see `DOCS/development.md`). The original `build_server()` wrapper was later replaced by `_build_vault_service()` + `create_server()` in `obsidian_mcp.__main__`.

## Core Tools Status

Prompt 2 is implemented with:

- Core note tools: `read_note`, `create_note`, `update_note`, `append_note`, `delete_note`, `move_note`, and `rename_note`.
- Discovery tools: `search_notes`, `list_files`, and `list_folders`.
- Vault path safety for user-provided paths.
- Metadata extraction for frontmatter, aliases, tags, wiki links, markdown links, task lines, Dataview inline fields, Templater markers, and Excalidraw files.
- Backlink analysis by scanning markdown notes.
- MCP registration through `obsidian_mcp.tools.core.register_core_tools`.

## Advanced Tools Status

Prompt 3 local advanced tools are implemented with:

- Knowledge tools: `build_moc`, `create_atomic_note`, `refactor_large_note`, `suggest_backlinks`, and `auto_tag`.
- PARA and Johnny Decimal suggestion helpers.
- Dataview dashboard note generation.
- Deterministic local semantic-style search.
- Duplicate detection.
- Relationship graph generation.
- Excalidraw diagram engine: skeleton → valid scene, validate/repair, edit, compressed-drawing reads, write guard (see `DOCS/features/excalidraw-diagrams.md`).
- MCP registration through `obsidian_mcp.tools.knowledge.register_knowledge_tools`.

Prompt 3 local permissions and Web UI are implemented with:

- Local single-user permission profiles: `read_only`, `safe_write`, and `admin`.
- Backend permission enforcement through `PermissionService`.
- FastAPI Web API and static Web UI served by `obsidian-mcp-web`.

Deferred Prompt 3 platform features remain SQLite metadata cache, multi-user authentication, remote deployment permissions, and remote embedding-backed search.

## Excalidraw Diagram Engine

- The LLM never writes drawing JSON: it sends nodes + arrows and `plugins/excalidraw_scene.py` builds the scene (bound labels, two-way bindings, 8-char text ids, auto layout, curved routing around obstacles).
- `create_note`/`update_note` on `*.excalidraw.md` are validated and repaired (or rejected with guidance); `append_note`/`str_replace_note` refuse drawings.
- Reads plain and `compressed-json`; edits preserve frontmatter, user markdown and embedded files.
- Not verified in a live Obsidian during development (structural validation, round trips and rendered checks only). The Excalidraw CLI is deliberately not used.
- Feature doc: `DOCS/features/excalidraw-diagrams.md`.

## Current Maintenance Notes

- Backlink indexing is implemented by `obsidian_mcp.vault.index.BacklinkIndex` with a persisted temp-dir cache and watchdog updates.
- On 2026-07-20, startup was fixed after `_persist_now` was accidentally dedented out of `BacklinkIndex`, which also trapped helper methods such as `_rel` outside the class method surface.
- `python -m obsidian_mcp check` now uses ASCII status labels so it works in Windows CP1252 consoles.
- Focused regression tests for these fixes live in `_test_/unit/vault/test_index.py` and `_test_/unit/test_main.py`.
- Plain `pytest` now collects and passes the whole suite: `pyproject.toml` points `testpaths` at `_test_` and sets `--import-mode=importlib` (2026-10-26). The four tests that used to fail were three stale expectations (tag edges and backlinks are opt-in by design; `build_server()` no longer exists) and one real bug (Windows-absolute paths were accepted as relative on Linux/macOS) — all fixed. See `DOCS/development.md`.
- `mcp` is pinned `<2` because mcp 2.x removed `mcp.server.fastmcp`.
- `src/obsidian_mcp/icon.png` was referenced but never committed, so the server and wizard icons silently did not load on fresh clones; it is now tracked and covered by a test.
- Web UI overhaul (`U01`–`U09`, 2026-12-26): split into zero-build ES modules + CSS tokens/shell/components, cross-process SQLite WAL activity log (`activity.py`), cached Overview + Review Links, Vault Manager CRUD/probe sharing `.env` `OBSIDIAN_MCP_VAULTS`, server-derived `/api/permissions/matrix` with Admin confirmation, accessible `Ctrl/Cmd+K` command palette + `?` shortcuts, declarative 25-tool Plugin Workbench (`plugins/registry.js` contract-tested against `app.routes`), upgraded Notes (`expected_version` `409` conflict guard), Search, and capped pan/zoom SVG Graph. See `DOCS/features/web-ui.md`.

## Documentation Rules In Use

- `DOCS/codebase_reference.md` tracks project functions as they are created or used.
- `agent_logs.md` records agent actions by category.
- `DOCS/features/` stores one feature document per feature.
- `DOCS/superpowers/specs/` stores design specs before implementation planning.
