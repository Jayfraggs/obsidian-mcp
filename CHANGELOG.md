# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

Proposed next version: **0.4.0** (pre-1.0 minor bump for major new capabilities and
intentional default-behaviour changes). Current `pyproject.toml` version remains `0.3.1`
pending release approval.

### Added
- **CI and linting:** GitHub Actions matrix (`ubuntu-latest` / `windows-latest` × Python
  3.11 / 3.12 / 3.13, non-blocking `mypy` job, lockfile check, and clean-wheel smoke test).
- **Atomic writes & optimistic concurrency:** `src/obsidian_mcp/vault/atomic_io.py` with
  temp-file + `fsync` + retry `os.replace`, CRLF preservation, per-path locking,
  content-addressed `sha256:` version tokens (`expected_version`), `ConflictError`, and
  `PartialOperationError`.
- **Link-aware rename/move:** `src/obsidian_mcp/vault/links.py` rewriting incoming
  wikilinks, embeds, and `.md` Markdown links (skipping code blocks and `%%...%%`
  comments) with `dry_run`, `exception_rules`, ambiguity reporting, and reverse-order
  rollback.
- **Soft delete & recovery:** `OBSIDIAN_MCP_DELETE_MODE=trash|permanent`, `list_trash`,
  `restore_note`, `.trash/` exclusions, and `orphaned_links_from` reporting on delete.
- **MCP ToolAnnotations:** `src/obsidian_mcp/tools/annotations.py` attaching human-readable
  `title` and `readOnlyHint` / `destructiveHint` / `idempotentHint` / `openWorldHint`
  hints derived from `permissions.py` (hints only; `PermissionService` remains enforcement).
- **Persistent SQLite FTS5 search index:** `src/obsidian_mcp/vault/search_index.py` with
  WAL mode, `(mtime_ns, size)` incremental sync, query sanitization, BM25 title/heading/tag
  boost, rapidfuzz title/path zero-hit fallback, corrupt-DB rebuild, shared watchdog
  observer, `OBSIDIAN_MCP_SEARCH_BACKEND=fts|fuzzy`, and `vault_status` summary.
- **Surgical frontmatter properties & tags:** `src/obsidian_mcp/vault/properties.py` and
  8 tools (`get_properties`, `set_properties`, `delete_properties`, `list_tags`,
  `find_notes_by_tag`, `add_tags`, `remove_tags`, `rename_tag`).
- **Daily and periodic notes:** `src/obsidian_mcp/vault/periodic.py` and 6 tools
  (`daily_note_get/create/append`, `periodic_note_get/create/append`) reading
  `.obsidian/plugins/periodic-notes/data.json` and `.obsidian/daily-notes.json` read-only,
  with cross-platform Moment.js date formatting, core template placeholders, Templater
  delegation, and heading-aware section append.
- **Attachments & JSON Canvas 1.0:**
  - `VaultPathResolver.resolve_file_path`, `atomic_write_bytes`, adapter binary methods
    (`read_bytes`, `write_bytes`, `list_attachments`), safe extension allowlist, size cap
    (`OBSIDIAN_MCP_ATTACHMENT_MAX_BYTES`, default 5 MiB), and 4 tools (`list_attachments`,
    `read_attachment`, `save_attachment`, `find_orphan_attachments`).
  - `src/obsidian_mcp/plugins/canvas.py` with Pydantic JSON Canvas 1.0 models, strict
    validation, deterministic `grid`/`radial` layouts, note-tool `.canvas` write guards,
    and 5 tools (`canvas_read`, `canvas_create`, `canvas_add_node`, `canvas_add_edge`,
    `canvas_from_notes`).
- **Web UI authentication & hardening:** reusable `src/obsidian_mcp/auth.py` with
  constant-time bearer token auth (`Authorization: Bearer`), `#token=` fragment bootstrap
  in `app.js`, Host allowlist and Origin checks (no wildcard CORS), non-loopback bind
  guard (`--allow-remote` / `OBSIDIAN_MCP_ALLOW_REMOTE`), security headers, write-only
  masked API key responses (`{"set", "hint"}`), and secret redaction in error strings.
- **MCP resources and prompts:** read-only resources (`obsidian://vaults`,
  `obsidian://{vault}/note/{path}`, `obsidian://{vault}/tags`) with traversal/hidden-dir
  protection and size/count caps, plus 6 parameterized prompts (`daily_review`,
  `weekly_synthesis`, `inbox_triage`, `find_orphans`, `moc_for_topic`,
  `vault_health_check`) covered by a tool-name anti-drift test.
- **Optional Streamable HTTP transport:** `src/obsidian_mcp/http_transport.py`,
  `--transport stdio|streamable-http` CLI flags, SDK `TransportSecuritySettings`,
  reused bearer-token/Host/Origin auth, and per-MCP-session active vault isolation.

### Changed
- **Link-aware `move_note` / `rename_note` default (`update_links=True`):** moving or
  renaming a note now rewrites incoming links across the vault by default. Pass
  `update_links=False` to restore legacy move-only behaviour.
- **Soft-delete default (`OBSIDIAN_MCP_DELETE_MODE=trash`):** `delete_note` now moves
  notes to `<vault>/.trash/` instead of permanently unlinking them. Set
  `OBSIDIAN_MCP_DELETE_MODE=permanent` to opt out.
- **Default search backend (`OBSIDIAN_MCP_SEARCH_BACKEND=fts`):** local filesystem vaults
  now use persistent SQLite FTS5 search with automatic fuzzy fallback instead of scanning
  every file per query. Set `OBSIDIAN_MCP_SEARCH_BACKEND=fuzzy` to opt out.
- **Web UI requires bearer authentication on `/api/*`:** open the tokenized URL printed
  by `obsidian-mcp-web` (`/#token=…`). `GET /api/settings/adapter` now returns
  `{"set": bool, "hint": "••••last4"}` instead of `key_set`/`key_preview`.
- **Hardened `VaultPathResolver`:** rejects NUL bytes, `//` UNC paths, and backslash
  `..` traversal on POSIX in addition to existing POSIX/Windows absolute-path checks.

### Fixed
- Resolved all 147 `ruff` lint findings and all 64 `mypy src` type errors.
- Fixed Windows `PermissionError: [WinError 32]` in `SearchIndex._conn()` when opening a
  corrupt SQLite DB by closing the connection before re-raising.

### Removed
- Removed unused standalone `fastmcp>=0.1.0` dependency from `pyproject.toml` (all
  imports use `mcp.server.fastmcp` from `mcp>=1.22,<2`).
- Removed stale duplicate `src/obsidian_mcp/pyproject.toml` (`0.3.0`), which previously
  shadowed the root config for `ruff` and was packaged inside built wheels.

## [0.3.1] — Prior release
- Baseline before the 13-part improvement series.
