# Agent Logs

## 2026-06-12 - Context And Planning

- Reviewed the available prompt files and identified the workspace as a greenfield Obsidian MCP server project.
- Confirmed the implementation sequence with the user: Prompt 1 foundation, Prompt 2 tools, then Prompt 3 advanced features.
- Selected the staged foundation-first build approach.

## 2026-06-12 - Documentation

- Created `DOCS/AICONTEXT.md` to capture current project context.
- Created `DOCS/codebase_reference.md` to track future functions, classes, and modules.
- Created `DOCS/features/environment-and-architecture.md` for the foundation feature.
- Created `DOCS/superpowers/specs/2026-06-12-obsidian-mcp-foundation-design.md` for the approved foundation design.

## 2026-06-12 - Implementation Planning

- Created `DOCS/superpowers/plans/2026-06-12-obsidian-mcp-foundation.md` for the Prompt 1 foundation implementation.
- Confirmed no Git worktree can be created because the workspace is not a Git repository.

## 2026-06-12 - Tests

- Added the first failing configuration import test in `_test_/unit/test_config.py`.
- Verified the first configuration import test failed because `obsidian_mcp` did not exist.
- Verified the first configuration import test passed after adding package metadata and a minimal package.
- Expanded configuration tests for safe defaults, environment loading, and missing vault path validation.
- Verified the expanded configuration tests failed because `LogLevel` and `load_settings` were missing.

## 2026-06-12 - Configuration

- Implemented `LogLevel`, `ObsidianMCPSettings`, and `load_settings` in `src/obsidian_mcp/config.py`.
- Added Pydantic validation requiring the Obsidian vault path to exist and be a directory.
- Configuration green verification is pending because the test command was blocked by the approval/usage gate.

## 2026-06-12 - Errors

- Added `_test_/unit/test_errors.py` for safe public error payloads and stable configuration error codes.
- Implemented `ErrorCode`, `PublicErrorPayload`, `ApplicationError`, and `ConfigurationError`.

## 2026-06-12 - Logging

- Added `_test_/unit/test_logging.py` for centralized package logging behavior.
- Implemented `configure_logging` and `get_logger` in `src/obsidian_mcp/logging.py`.

## 2026-06-12 - Server

- Added `_test_/unit/test_server.py` for MCP server creation and CLI build behavior.
- Implemented `create_server` and the private tool registration hook in `src/obsidian_mcp/server.py`.
- Implemented `build_server` and `main` in `src/obsidian_mcp/__main__.py`.

## 2026-06-12 - Documentation Updates

- Updated `DOCS/AICONTEXT.md` to reflect the implemented Prompt 1 foundation.
- Updated `DOCS/codebase_reference.md` with the created modules, classes, functions, and type aliases.
- Updated `DOCS/features/environment-and-architecture.md` with implemented foundation modules.
- Updated `README.md` with current status and usage commands.

## 2026-06-12 - Verification

- Ran `uv run --extra dev pytest -v`; all 10 tests passed.
- Ran `uv run python -c "from obsidian_mcp.__main__ import build_server; print(build_server)"`; import smoke test passed.
- Updated documentation to remove pending verification language.

## 2026-06-12 - Stage 2 Planning

- Started Prompt 2 core MCP tools planning.
- Reviewed `DOCS/AICONTEXT.md`, `DOCS/codebase_reference.md`, `02_core_mcp_server_and_tools.md`, and Stage 1 source modules.
- Identified `create_server(..., tool_registrars=...)` as the integration point for Stage 2 tool registration.
- Wrote the Stage 2 design spec at `DOCS/superpowers/specs/2026-06-12-obsidian-mcp-core-tools-design.md`.
- Created the Stage 2 feature document at `DOCS/features/core-mcp-tools.md`.

## 2026-06-12 - Stage 2 Tests

- Added failing vault path safety tests in `_test_/unit/vault/test_paths.py`.
- Verified vault path tests failed because `VaultPathError` and vault modules were missing.

## 2026-06-12 - Stage 2 Vault Paths

- Added vault-specific structured errors to `src/obsidian_mcp/errors.py`.
- Created the `obsidian_mcp.vault` package.
- Implemented `VaultPathResolver` for safe vault-relative path resolution.
- Verified vault path and error tests passed.
- Added failing metadata extraction tests in `_test_/unit/vault/test_metadata.py`.
- Verified metadata tests failed because `obsidian_mcp.vault.metadata` was missing.

## 2026-06-12 - Stage 2 Metadata

- Implemented `NoteMetadata` and `extract_note_metadata` in `src/obsidian_mcp/vault/metadata.py`.
- Added parsing for frontmatter, aliases, tags, wiki links, markdown links, tasks, Dataview fields, Templater markers, and Excalidraw markers.
- Verified metadata tests passed.
- Added failing `VaultService` tests for CRUD, move, rename, list, search, and backlinks.
- Verified service tests failed because `obsidian_mcp.vault.service` was missing.

## 2026-06-12 - Stage 2 Vault Service

- Implemented `VaultService` with note CRUD, move, rename, file listing, folder listing, fuzzy search, and backlink lookup.
- Verified `VaultService` tests passed.
- Added failing MCP core tool registration tests in `_test_/unit/tools/test_core_tools.py`.
- Verified core tool tests failed because `obsidian_mcp.tools` was missing.

## 2026-06-12 - Stage 2 MCP Tools

- Created the `obsidian_mcp.tools` package.
- Implemented `register_core_tools` and `CORE_TOOL_NAMES` in `src/obsidian_mcp/tools/core.py`.
- Wired `register_core_tools` into `build_server()`.
- Verified core tool registration and server integration tests passed.

## 2026-06-12 - Stage 2 Documentation Updates

- Updated `DOCS/AICONTEXT.md` with Prompt 2 implementation status.
- Updated `DOCS/codebase_reference.md` with Stage 2 modules, classes, and functions.
- Updated `DOCS/features/core-mcp-tools.md` with implemented tool names.
- Updated `README.md` with core tool documentation.

## 2026-06-12 - Stage 2 Verification

- Ran `uv run --extra dev pytest -v`; all 27 tests passed.
- Ran `uv run python -c "from obsidian_mcp.__main__ import build_server; print(build_server)"`; import smoke test passed.

## 2026-06-12 - Stage 3 Planning

- Reviewed Stage 3 prompt, current project context, codebase reference, action logs, and dependency configuration.
- Selected deterministic local advanced tools as the Stage 3 implementation scope.
- Deferred FastAPI, SQLite cache, authentication, permissions, Web UI, and remote embedding-backed semantic search to later specs.
- Wrote `DOCS/superpowers/specs/2026-06-12-obsidian-mcp-advanced-tools-design.md`.
- Created `DOCS/features/advanced-knowledge-tools.md`.

## 2026-06-12 - Stage 3 Implementation Planning

- Created `DOCS/superpowers/plans/2026-06-12-obsidian-mcp-advanced-tools.md`.
- Started Stage 3 test-first implementation with analysis helper tests.
- Verified analysis tests failed because `obsidian_mcp.knowledge` was missing.

## 2026-06-12 - Stage 3 Analysis

- Created the `obsidian_mcp.knowledge` package.
- Implemented deterministic analysis helpers for tokenization, ranking, duplicates, PARA, Johnny Decimal, tags, graphs, Dataview dashboards, and Excalidraw markdown.
- Verified analysis helper tests passed.
- Added failing knowledge service tests for Stage 3 user-facing operations.
- Verified knowledge service tests failed because `KnowledgeService` was missing.

## 2026-06-12 - Stage 3 Knowledge Service

- Implemented `KnowledgeService` with MOC generation, atomic notes, refactor proposals, backlink/tag suggestions, local semantic search, duplicates, relationship graph, PARA, Johnny Decimal, Dataview dashboard creation, and Excalidraw generation.
- Verified knowledge service tests passed.
- Added failing Stage 3 MCP knowledge tool registration tests.
- Verified Stage 3 MCP knowledge tool tests failed because `obsidian_mcp.tools.knowledge` was missing.

## 2026-06-12 - Stage 3 MCP Tools

- Implemented `register_knowledge_tools` and `KNOWLEDGE_TOOL_NAMES` in `src/obsidian_mcp/tools/knowledge.py`.
- Wired Stage 3 knowledge tools into `build_server()`.
- Verified Stage 3 knowledge tool registration and server integration tests passed.

## 2026-06-12 - Stage 3 Documentation Updates

- Updated `DOCS/AICONTEXT.md` with local Prompt 3 implementation status.
- Updated `DOCS/codebase_reference.md` with Stage 3 modules, classes, and functions.
- Updated `DOCS/features/advanced-knowledge-tools.md` with implemented Stage 3 tool names.
- Updated `README.md` with advanced knowledge tool documentation.

## 2026-06-12 - Stage 3 Verification Debugging

- Full pytest collection failed because duplicate test basenames were imported as top-level modules.
- Updated pytest configuration to use `--import-mode=importlib`, preventing module-name collisions during collection.

## 2026-06-12 - Stage 3 Verification

- Ran `uv run --extra dev pytest -v`; all 44 tests passed.
- Ran `uv run python -c "from obsidian_mcp.__main__ import build_server; print(build_server)"`; import smoke test passed.

## 2026-06-12 - Permissions And Web UI Planning

- Started local single-user permission profiles and FastAPI Web UI design.
- Confirmed the user selected single-user policy profiles instead of multi-user login.
- Wrote `DOCS/superpowers/specs/2026-06-12-obsidian-mcp-permissions-web-ui-design.md`.
- Created `DOCS/features/permissions-and-web-ui.md`.
- Created `DOCS/superpowers/plans/2026-06-12-obsidian-mcp-permissions-web-ui.md`.

## 2026-06-12 - Permissions Tests

- Added failing permission policy tests in `_test_/unit/test_permissions.py`.
- Verified permission tests failed because `obsidian_mcp.permissions` was missing.

## 2026-06-12 - Permissions Implementation

- Added `PERMISSION_DENIED` and `PermissionDeniedError`.
- Implemented `PermissionProfile`, `PermissionAction`, and `PermissionService`.
- Verified permission and error tests passed.
- Added configuration tests for permission profile and Web UI host/port settings.
- Verified configuration tests failed because permission and Web UI settings were missing.

## 2026-06-12 - Web UI Configuration

- Added FastAPI, Uvicorn, and HTTPX dependency entries.
- Added `obsidian-mcp-web` console script entry.
- Extended settings with `permission_profile`, `web_host`, and `web_port`.
- Verified Web UI configuration tests passed.
- Added failing FastAPI Web API tests in `_test_/unit/web/test_app.py`.
- Verified Web API tests failed because `obsidian_mcp.web` was missing.

## 2026-06-12 - Web API And Static UI

- Implemented `create_web_app` with FastAPI routes for status, permissions, notes, search, selected knowledge tools, and static index serving.
- Added static Web UI assets in `src/obsidian_mcp/web/static`.
- Verified Web API tests passed.
- Added `build_web_app` and `web_main` entry points.

## 2026-06-12 - Permissions And Web UI Documentation Updates

- Updated `DOCS/AICONTEXT.md` with permissions and Web UI implementation status.
- Updated `DOCS/codebase_reference.md` with permission and Web modules.
- Updated `DOCS/features/permissions-and-web-ui.md` with run command.
- Updated `README.md` with local Web UI usage and configuration.

## 2026-06-12 - Permissions And Web UI Verification

- Ran `uv run --extra dev pytest -v`; all 53 tests passed with one upstream FastAPI/Starlette deprecation warning.
- Ran `uv run python -c "from obsidian_mcp.web.app import create_web_app; from obsidian_mcp.__main__ import build_web_app; print(create_web_app, build_web_app)"`; import smoke test passed.

## 2026-06-12 - Foundation Packaging

- Created `pyproject.toml` with Python package metadata, dependencies, pytest configuration, and tooling defaults.
- Created `.gitignore` for Python, environment, test, and build artifacts.
- Created the initial `src/obsidian_mcp` package and minimal configuration module.
- Added `README.md` after the package build reported the referenced readme was missing.

## 2026-07-20 - Backlink Startup and CLI Check Fix

### Investigation

- Reproduced the startup regression with a focused backlink index test.
- Identified that `BacklinkIndex._persist_now` had been dedented out of the class, leaving helper methods such as `_rel` unreachable as instance methods.
- Ran `python -m obsidian_mcp check` and found a separate Windows console encoding failure caused by Unicode check/cross status glyphs.

### Code Changes

- Restored `_persist_now` as a `BacklinkIndex` instance method so `_schedule_persist`, `_read_stems`, and `_rel` remain available on the class.
- Updated `check_config()` status output to ASCII `[OK]` and `[ERROR]` labels for CP1252 console compatibility.
- Cleaned ruff issues in touched files, including an unused import, long lines, import spacing, and ambiguous variable naming.

### Tests and Verification

- Added `_test_/unit/vault/test_index.py` to prove `BacklinkIndex.build()` indexes wikilink backlinks.
- Added `_test_/unit/test_main.py` to prove `check_config()` prints successfully to a CP1252 stdout stream.
- Verified focused tests pass with `.venv\Scripts\python.exe -m pytest _test_\unit\vault\test_index.py _test_\unit\test_main.py -q -p no:cacheprovider`.
- Verified `.venv\Scripts\python.exe -m obsidian_mcp check` passes against the configured vault and REST adapter.
- Verified touched files pass ruff.
- Full `_test_` collection still has pre-existing duplicate basename issues, and importlib-mode full suite has unrelated pre-existing failures.

## 2026-10-26 - Excalidraw: LLM-Safe Diagram Generation

### Investigation

- Root cause (confirmed by the user): the LLM mostly wrote raw `.excalidraw.md` JSON through `create_note`. Reading the existing generators showed they were broken too: labels were inline `text` on rectangles/arrows (ignored by Excalidraw), arrows were one-way bound or unbound, required fields were missing, and `knowledge.analysis.generate_excalidraw_markdown` emitted unlabeled boxes.
- Rendered generated diagrams to images and found a layout defect the tests missed (a long arrow crossing intermediate shapes); fixed with obstacle-avoiding curved arrows and label-aware layer gaps.

### Code Changes

- New `plugins/excalidraw_scene.py` (engine) and rewritten `plugins/excalidraw.py` (service); new tools `excalidraw_get_schema`, `_create_diagram`, `_generate_flowchart`, `_edit_diagram`, `_validate`; `parse_elements(compact=)`.
- Guard in `tools/core.py`; runtime prompt guidance in `web/app.py`; generators in `knowledge/analysis.py` routed through the engine.
- Excalidraw CLI deliberately not used (needs a running Obsidian; the failures were fixable server-side).

### Tests and Verification

- 64 new tests (engine, service, tools). LZString port verified against the real JS library. Not exercised in a running Obsidian.

### Documentation

- Added `DOCS/features/excalidraw-diagrams.md` (examples are generated by running them); updated `codebase_reference.md`, `AICONTEXT.md`, README and doc indexes.


## 2026-10-26 - Main Housekeeping (stale tests, packaging, path safety)

### Investigation

- Ran the full suite on `main`: 102 passed, 4 failed, and collection needed `--import-mode=importlib`.
- Classified each failure instead of adjusting tests blindly: three were stale expectations (relationship-graph tag edges and `read_note` backlinks are opt-in by design; `build_server()` was removed from `__main__`), one was a real bug (`Path("C:/x").is_absolute()` is False on Linux/macOS, so Windows-absolute paths were accepted as relative there).
- Found `mcp>=1.0.0` unpinned (mcp 2.x removed `mcp.server.fastmcp`), `testpaths` pointing at a non-existent `tests/`, a dead duplicate `_default_instructions()` in `server.py`, and `icon.png` referenced by `server.py`/`pyproject.toml`/`setup_wizard.py` but never committed (only `icon.ico`).
- Noted, not changed: the standalone `fastmcp` dependency is never imported; `[tool.uv] dev-dependencies` is deprecated.

### Code Changes

- `pyproject.toml`: `mcp>=1.22,<2` (1.22 is the oldest release verified with the `Icon` API under current pydantic), `testpaths=["_test_"]`, `addopts=--import-mode=importlib`; `uv.lock` refreshed (one-line diff, locked mcp stays 1.27.2).
- `vault/paths.py`: also reject absolute paths under Windows rules on every OS.
- `server.py`: removed the unreachable duplicate `_default_instructions()`; moved imports above `_load_icon()`.
- Added `src/obsidian_mcp/icon.png` as a lossless conversion of the tracked 96x96 `icon.ico` (separate commit so it can be replaced by the original).

### Tests and Verification

- Updated the three stale tests to assert the documented behaviour (both modes), parametrized the absolute-path test (drive, backslash, UNC, POSIX) and added a positive relative-path test and an icon regression test.
- `uv run pytest`: 111 passed, 0 failed, no flags.

### Documentation

- Added `DOCS/development.md`; corrected stale statements in `DOCS/AICONTEXT.md`, `DOCS/codebase_reference.md` and `DOCS/features/core-mcp-tools.md`.


## 2026-12-26 - CI and Lint Cleanup (Prompt 01)

### Investigation

- Verified baseline on Linux / Python 3.12.16 in a clean `.venv` (`pip install -e ".[dev]"`): 243 passed (1 Starlette deprecation warning); Python 3.11 is not installed locally (3.10.22 and 3.12.16 only).
- Verified ruff baseline: 147 findings (99 E501, 12 F401, 10 I001, 5 B006, 4 UP037, 3 E402, 3 E701, 3 F811, plus 2 B023, 1 E741, 1 UP017, 1 UP035, 1 F541, 1 F821, 1 B905).
- Verified mypy baseline: 54 errors in 9 files (39 checked).
- Found a stale duplicate `src/obsidian_mcp/pyproject.toml` (version `0.3.0`, `line-length = 100`) that ruff loads instead of the root `pyproject.toml` when checking `src/`. Left untouched for prompt 13; CI and docs pass `--config pyproject.toml`.
- Confirmed `_test_/test_setup_wizard.py` and `_test_/test_setup_wizard_vaults.py` mock GUI modules before import and run headless.

### Code Changes

- Added `.github/workflows/ci.yml` (push to `main` + PRs): `ubuntu-latest` / `windows-latest` × Python 3.11, 3.12, and non-blocking 3.13, running `ruff check --config pyproject.toml src` and `python -m pytest -q`, plus a non-blocking `mypy src` job. Pinned `cache-dependency-path: pyproject.toml`.
- Safe ruff autofixes (`F401`, `I001`, `UP037`, `UP017`, `UP035`, `F541`) across 15 files in `src/`.
- Manual fixes: removed duplicate imports in `server.py` (`E402`/`F811`), imported `ObsidianMCPSettings` under `TYPE_CHECKING` in `adapters/auto.py` (`F821`), bound `idx` in `nbrs` lambdas and added `strict=True` to `zip()` in `plugins/excalidraw_scene.py` (`B023`/`B905`), replaced 5 mutable list defaults with `None` in `tools/plugins.py` (`B006`), and fixed `E741`/`E701` in `web/app.py`.
- Raised `[tool.ruff] line-length` from `100` to `120` in root `pyproject.toml` (clears 92/99 `E501`) and wrapped the remaining 7 lines > 120 chars across `dataview.py`, `excalidraw_scene.py`, `tools/plugins.py`, and `vault/service.py`.

### Tests and Verification

- Full suite green (243 passed), `ruff check --config pyproject.toml src` reports 0 findings, `mypy src` reports 57 errors in 11 files (was 54 in 9; importing `ObsidianMCPSettings` under `TYPE_CHECKING` in `adapters/auto.py` unmasked 3 pre-existing errors in `adapters/auto.py` and `vault/registry.py`).

### Documentation

- Updated `DOCS/development.md` with local lint/mypy commands, the `--config pyproject.toml` note, and the CI workflow matrix.


## 2026-12-26 - Atomic Writes and Stale-Write Protection (Prompt 02)

### Investigation

- Audited all write paths (`filesystem.py:78,86,91`, `service.py:563`, `index.py:336`, plus non-vault writers in `setup_wizard.py` and `web/app.py`). Kept `index.py:336` as direct write (explicitly documented WinError 5 rationale in `%TEMP%`).
- Confirmed CRLF bug: default `Path.read_text` normalises CRLF to LF on read; default `Path.write_text` writes LF on Linux/macOS (silently stripping CRLF) and converts LF to CRLF on Windows.
- Confirmed `mcp` 1.30.0 executes sync FastMCP tools directly on the event loop, while FastAPI Web UI runs sync routes in worker threads concurrently; added per-path `RLock` registry (`PathLockRegistry`).

### Code Changes

- Added `src/obsidian_mcp/vault/atomic_io.py`: `atomic_write_text`, `is_temp_file`, `detect_line_ending`, `normalize_newlines`, `decode_universal_newlines`, `content_version` (`sha256:<hex>`), `file_version`, and `PathLockRegistry`.
- Added `ConflictError` (`ErrorCode.CONFLICT`) and `PartialOperationError` (`ErrorCode.PARTIAL_OPERATION_FAILED`) to `errors.py`.
- Added optional `version: str | None = None` to `RawNote` (`adapters/base.py`).
- Updated `FilesystemAdapter`, `RestApiAdapter`, `BacklinkIndex` watchdog handlers, `VaultService`, `tools/core.py`, and `ExcalidrawService.write_raw`.

### Documentation

- Updated `DOCS/tools-reference.md`, `DOCS/features/core-mcp-tools.md`, and `DOCS/features/ADAPTER_INTEGRATION.md`.


## 2026-12-26 - Link-Aware Rename and Move (Prompt 03)

### Investigation

- Confirmed `VaultService.rename_note`/`move_note` only moved the file and updated the index (no link rewriting).
- Confirmed `BacklinkIndex` only indexed wikilinks (`\[\[([^\]|#]+)`) — extended `_extract_link_stems` with internal `.md` Markdown links and bumped `_INDEX_VERSION` to `2`.
- Confirmed `MOVE_NOTE` and `RENAME_NOTE` are admin-only in `permissions.py` (tested by `_test_/unit/test_permissions.py`).

### Code Changes

- Added `src/obsidian_mcp/vault/links.py`: pure `rewrite_links_in_text` supporting wikilinks, embeds, aliases (incl. `\|`), `#heading`/`#^block`, path-qualified links, Markdown links with URL-encoding / angle brackets / relative `../` paths, and frontmatter wikilinks; skips fenced code blocks, inline code, and `%%...%%` comments; case-insensitive matching; ambiguity handling.
- Updated `src/obsidian_mcp/vault/index.py` to index `.md` Markdown links (`_INDEX_VERSION = 2`).
- Updated `src/obsidian_mcp/vault/service.py` (`move_note`, `rename_note`, `_move_with_links`, `_link_candidates`, `_rollback_edits`) and `src/obsidian_mcp/tools/core.py` (`update_links=True`, `dry_run=False`, `exception_rules`).
- Added `_test_/unit/vault/test_links.py` and updated `test_move_and_rename_note` in `_test_/unit/vault/test_service.py` for the extended return dict.

### Documentation

- Updated `DOCS/tools-reference.md` and `DOCS/features/core-mcp-tools.md`.


## 2026-12-26 - Soft Delete and Trash (Prompt 04)

### Investigation

- Verified Obsidian `.obsidian/app.json` `trashOption` values: `system`, `local` (`.trash/`), `none` (permanent).
- Verified `.trash` is already in `_EXCLUDED_DIR_NAMES` (`adapters/filesystem.py`), excluding it from `list_files`, `list_folders`, `search_notes`, `BacklinkIndex`, and all downstream scans.
- Noted discrepancy with prompt return shape: existing `delete_note` returns `{"path": vault_rel, "deleted": True}` (asserted in `test_service.py`). Preserved both keys and extended with `trashed_to`, `mode`, and `orphaned_links_from`.

### Code Changes

- Added `DeleteMode` (`trash` | `permanent`) and `delete_mode` setting (`OBSIDIAN_MCP_DELETE_MODE`, default `trash`) to `config.py` and `.env.example`; forwarded through `__main__.py`, `vault/registry.py`, and `tools/core.py`.
- Added `LIST_TRASH` (`read_only`+) and `RESTORE_NOTE` (`safe_write`+) to `permissions.py`.
- Updated `VaultService.delete_note` to move to `.trash/` with UTC timestamp collision suffix (or unlink in `permanent` mode) and report `orphaned_links_from`.
- Added `VaultService.list_trash` (filesystem only; explicit unsupported error on REST) and `VaultService.restore_note` (refuses overwrite).
- Filtered `.trash/` defensively in `RestApiAdapter.list_files` / `list_folders`.
- Registered `list_trash` and `restore_note` in `tools/core.py`.
- Added `_test_/unit/vault/test_soft_delete.py` and updated `test_service.py`.

### Documentation

- Updated `DOCS/tools-reference.md`.


## 2026-12-26 - MCP Tool Annotations (Prompt 05)

### Investigation

- Verified installed `mcp` (1.30.0) `FastMCP.tool(...)` accepts both `title=` and `annotations=ToolAnnotations(...)` (`title`, `readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`).
- Listed all 78 registered tools in multi-vault mode via `server.list_tools()`.
- Verified via `inspect.getsource` that `excalidraw_validate` writes when `repair=True` (classified as write), `omnisearch_optimise_note` / `omnisearch_bulk_optimise` and `graph_*_block` are read-only, and `refactor_large_note` writes when `create_notes=True`.

### Code Changes

- Added `src/obsidian_mcp/tools/annotations.py` (`TOOL_ACTION_MAP`, `DESTRUCTIVE_TOOLS`, `IDEMPOTENT_WRITE_TOOLS`, `human_title`, `get_tool_annotations`, `AnnotatedToolServer`).
- Wrapped single-vault and multi-vault tool registration in `src/obsidian_mcp/server.py` with `AnnotatedToolServer`.
- Added `_test_/unit/tools/test_annotations.py` verifying every tool has annotations/title, `readOnlyHint` matches `READ_ACTIONS`, destructive set is exact, and unmapped tools fail fast.

### Documentation

- Updated `DOCS/tools-reference.md` clarifying annotations are client hints, not enforcement.


## 2026-12-26 - CI Mypy Fix, FTS5 Search Index (06), and Properties/Tags (07)

### Code Changes

- Fixed all 64 `mypy src` errors across 10 files (`adapters/auto.py`, `logging.py`, `plugins/excalidraw_scene.py`, `plugins/templater.py`, `server.py`, `tools/core.py`, `tools/knowledge.py`, `tools/plugins.py`, `vault/index.py`, `web/app.py`).
- Prompt 06: added `src/obsidian_mcp/vault/search_index.py` (persistent SQLite FTS5, WAL mode, query sanitization, BM25 title boost normalised to `[50, 100)`, title/path rapidfuzz zero-hit fallback, corrupt DB rebuild, automatic fallback when FTS5 missing), `OBSIDIAN_MCP_SEARCH_BACKEND`, single watchdog observer callback in `BacklinkIndex`, `search_index` summary in `vault_status`, `_test_/bench/bench_search.py`, and `_test_/unit/vault/test_search_index.py`.
- Measured benchmark (Linux / Py 3.12): `n=1000` fuzzy p50 `263.6ms` → FTS5 `0.14ms`; `n=5000` fuzzy p50 `1369.6ms` → FTS5 `0.15ms`.
- Prompt 07: added `src/obsidian_mcp/vault/properties.py` (surgical YAML frontmatter edits preserving comments/order/quotes/literal blocks; Obsidian tag validation and nested rename skipping code/comments), 8 new `PermissionAction`s and `TOOL_ACTION_MAP` entries, 8 tools registered in `tools/core.py` (`get_properties`, `set_properties`, `delete_properties`, `list_tags`, `find_notes_by_tag`, `add_tags`, `remove_tags`, `rename_tag`), and `_test_/unit/vault/test_properties.py`.

### Documentation

- Updated `DOCS/tools-reference.md` with search index details, benchmark numbers, and all 8 property/tag tools.

## 2026-12-26 - Daily and Periodic Notes (08)

### Code Changes

- Added `src/obsidian_mcp/vault/periodic.py` (read-only `.obsidian/plugins/periodic-notes/data.json` and `.obsidian/daily-notes.json` config loader, cross-platform Moment.js date formatter raising explicit errors on unsupported tokens, ISO `YYYY-MM-DD` validation in server-local TZ, core `{{date}}`/`{{time}}`/`{{title}}` placeholder expansion, heading-aware `append_to_section`).
- Added `DAILY_NOTE_GET` (read), `DAILY_NOTE_CREATE` / `DAILY_NOTE_APPEND` (safe_write) in `permissions.py`; mapped `daily_note_get/create/append` and `periodic_note_get/create/append` in `tools/annotations.py` (create tools marked idempotent).
- Added methods on `VaultService` (`src/obsidian_mcp/vault/service.py`) and registered all 6 tools in `src/obsidian_mcp/tools/core.py`.
- Added `_test_/unit/vault/test_periodic.py` covering format table, unsupported tokens, missing/invalid config defaults, custom folder/format/template, Templater delegation, section append, CRLF preservation, `expected_version`, and permissions/annotations.

### Documentation

- Updated `DOCS/tools-reference.md` with config precedence, supported tokens, timezone rules, and examples.

## 2026-12-26 - Attachments and JSON Canvas 1.0 (09)

### Code Changes

- Hardened `VaultPathResolver` (`src/obsidian_mcp/vault/paths.py`) with `resolve_file_path`, NUL-byte rejection, `//` UNC check, and `PureWindowsPath.parts` traversal check for backslash paths on POSIX.
- Extracted `atomic_write_bytes` in `src/obsidian_mcp/vault/atomic_io.py` (reused by `atomic_write_text`).
- Added `read_bytes`, `write_bytes`, and `list_attachments` to `ObsidianAdapter`, `FilesystemAdapter`, `AutoAdapter`, and `RestApiAdapter` (`RestApiAdapter.list_attachments` raises explicit unsupported `VaultOperationError`).
- Added `src/obsidian_mcp/vault/attachments.py` (`.obsidian/app.json` `attachmentFolderPath` reader, safe default allowlist, MIME mapping, orphan detection ignoring code/comments), `OBSIDIAN_MCP_ATTACHMENT_MAX_BYTES` / `OBSIDIAN_MCP_ATTACHMENT_ALLOWED_EXTENSIONS` settings, and 4 tools (`list_attachments`, `read_attachment` returning `ImageContent` up to byte cap, `save_attachment`, `find_orphan_attachments`).
- Added `src/obsidian_mcp/plugins/canvas.py` (Pydantic JSON Canvas 1.0 models, strict validation with unambiguous repairs only, deterministic `grid`/`radial` layouts, `CanvasService`) and 5 tools (`canvas_read`, `canvas_create`, `canvas_add_node`, `canvas_add_edge`, `canvas_from_notes`).
- Extended `tools/core.py` note-tool guards to route `.canvas` writes in `create_note`/`update_note` through `CanvasService.write_raw` and block `append_note`/`str_replace_note` on `.canvas`.
- Added `_test_/unit/vault/test_attachments.py` and `_test_/unit/plugins/test_canvas.py`.

### Documentation & Verification Note

- Updated `DOCS/tools-reference.md` and `.env.example` with defaults, limits, and an explicit note that `.canvas` files were validated against spec rules in unit tests, not opened in a live Obsidian desktop client.

## 2026-12-26 - Web UI Auth and Hardening (10)

### Code Changes

- Added reusable `src/obsidian_mcp/auth.py` (constant-time bearer token check, `generate_token`, `is_loopback_host`, `validate_bind_host`, `build_allowed_hosts`, `is_host_allowed`, `is_origin_allowed`, `mask_secret`, `redact_secrets`) designed for reuse in Prompt 12.
- Added `OBSIDIAN_MCP_AUTH_TOKEN`, `OBSIDIAN_MCP_ALLOW_REMOTE`, and `OBSIDIAN_MCP_ALLOWED_HOSTS` in `config.py` / `.env.example`.
- Hardened `src/obsidian_mcp/web/app.py`: Host allowlist (403), Origin check on state-changing requests (403), bearer token auth on `/api/*` (401 with `WWW-Authenticate: Bearer`), security headers (`X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`), write-only key masking (`{"set", "hint"}`), and secret redaction in error strings.
- Updated `src/obsidian_mcp/web/static/app.js` to move `#token=` fragment to `sessionStorage`, strip it via `history.replaceState`, send `Authorization: Bearer`, display clear 401 guidance, and use `s.set`/`s.hint`.
- Updated `web_main()` in `src/obsidian_mcp/__main__.py` to enforce `validate_bind_host`, support `--allow-remote` / `--open`, and print the tokenized URL once to stdout without logging it.
- Noted honestly that `server_launcher.py` only starts the stdio MCP server (not the Web UI) and `setup_wizard.py` only writes web host/port to `.env`.
- Updated `_test_/unit/web/test_app.py` and `_test_/unit/web/test_web_multi_vault.py`.

### Documentation

- Updated `DOCS/features/permissions-and-web-ui.md` with threat model, auth flow, and manual checklist.

## 2026-12-26 - MCP Resources and Prompts (11)

### Code Changes

- Added `src/obsidian_mcp/tools/resources.py` exposing read-only resources (`obsidian://vaults`, `obsidian://{vault}/note/{path}`, `obsidian://{vault}/tags`) with `PermissionService` checks, `VaultPathResolver` traversal rejection, hidden-dir exclusions, and byte/count caps (`200 KB` note cap, `200` tags, `50` vaults).
- Added 6 parameterized workflow prompts (`daily_review`, `weekly_synthesis`, `inbox_triage`, `find_orphans`, `moc_for_topic`, `vault_health_check`).
- Wired `register_resources_and_prompts` into `create_server()` (`src/obsidian_mcp/server.py`) and added a single line mentioning resources/prompts to `_default_instructions()`.
- Added `_test_/unit/tools/test_resources_and_prompts.py` covering resource listing/reading, percent-encoded nested paths, traversal rejection, multi-vault selection, size/tag caps, `read_only` profile, prompt rendering, and tool-name anti-drift verification.

### Documentation

- Updated `DOCS/tools-reference.md` with URI encoding rules, caps, and client-support caveats.

## 2026-12-26 - Streamable HTTP Transport (12)

### Step 0 Findings

- Verified `mcp` 1.30.0 `FastMCP.streamable_http_app()` supports `TransportSecuritySettings` with exact and `:*` port patterns for `allowed_hosts`/`allowed_origins`.
- Verified `VaultRegistry._active` was process-global; verified stateful `StreamableHTTPSessionManager` runs tool handlers with `request_ctx.get().request.headers["mcp-session-id"]` pointing to the caller's session (whereas middleware `ContextVar` values are pinned to the `initialize` request).

### Code Changes

- Added `src/obsidian_mcp/http_transport.py` (`build_transport_security`, `create_http_mcp_app`) reusing `obsidian_mcp.auth` alongside SDK `TransportSecuritySettings`.
- Updated `VaultRegistry` (`src/obsidian_mcp/vault/registry.py`) to isolate active vault per MCP session ID on Streamable HTTP while preserving global active vault for stdio/Web UI.
- Added optional `--transport stdio|streamable-http`, `--host`, `--port`, `--path`, `--allow-remote` CLI flags and matching `OBSIDIAN_MCP_*` settings in `config.py` / `server.py` / `__main__.py`.
- Added `_test_/unit/test_http_transport.py` verifying init/`tools/list`/`tools/call`, 401/403 checks, two-session vault isolation, and CLI defaults.

### Documentation

- Added `DOCS/features/streamable-http.md` and updated `.env.example` (explicitly noting external HTTP MCP clients were not live-tested and TLS must be terminated externally).

## 2026-12-26 - Dependency Cleanup, Changelog, and Release Prep (13)

### Findings & Changes

- Verified zero standalone `fastmcp` imports across the repo (all imports use `mcp.server.fastmcp`); removed `fastmcp>=0.1.0` from `pyproject.toml`, dropping 40 transitive packages from `uv.lock` via `uv lock`.
- Verified stale `src/obsidian_mcp/pyproject.toml` (`0.3.0`) was both shadowing root config for `ruff` and packaged inside built wheels; deleted it (`git rm src/obsidian_mcp/pyproject.toml`). Plain `ruff check src` now uses root `pyproject.toml`.
- Evaluated (did not change) moving `fastapi`/`uvicorn` to a `[web]` extra: `uvicorn` is a transitive dependency of `mcp`, so only `fastapi` is Web-UI-only; moving them would break `install.sh`, `install.ps1`, `README.md`, and `Run.txt`.
- Created `CHANGELOG.md` (Keep a Changelog) summarizing Prompts 01–13 and flagging default behaviour changes under **Changed**.
- Left `pyproject.toml` version at `0.3.1` (no bump/tag without approval); proposed next version: `0.4.0`.
- Added `wheel-smoke` job (Ubuntu + Windows, `uv lock --check`, wheel cleanliness check, clean-venv `obsidian-mcp --help` and `python -m obsidian_mcp check`) to `.github/workflows/ci.yml`.





