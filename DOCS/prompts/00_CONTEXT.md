# 00 — Standing context (read before every task)

## Project
`obsidian-mcp`: Python (>=3.11, hatchling, `src/obsidian_mcp/`) MCP server exposing an Obsidian vault
to LLM clients (Claude Desktop etc.), plus a FastAPI web UI and Tk setup wizard / launcher.
Windows is a first-class target (`install.ps1`, `WINDOWS_SETUP_FIX.md`; a prior commit rejects
Windows-absolute paths on every OS). Linux/macOS must keep working.

## Layout (verified at 615717d — re-verify what you rely on)
- `src/obsidian_mcp/adapters/`: `base.py` (`ObsidianAdapter` ABC: read_note, write_note, append_note,
  delete_note, move_note, list_files, list_folders, search_notes, health_check), `filesystem.py`,
  `rest_api.py` (Obsidian Local REST API), `auto.py` (probe REST, fall back to filesystem).
- `src/obsidian_mcp/vault/`: `service.py` (`VaultService`, wraps adapter + backlink index),
  `index.py` (`BacklinkIndex`: watchdog + persisted cache + incremental updates), `registry.py`
  (multi-vault), `metadata.py`.
- `src/obsidian_mcp/tools/`: `core.py`, `knowledge.py`, `multivault.py`, `plugins.py`. Tools are
  registered with `@server.tool("name")` inside `register_*_tools(...)` (~76 registrations).
  `ToolServer` Protocol in these files only declares `tool(name)`.
- `src/obsidian_mcp/permissions.py`: `PermissionProfile` (read_only / safe_write / admin),
  `PermissionAction` enum, `READ_ACTIONS` frozenset. Every tool must map to an action.
- `src/obsidian_mcp/plugins/` (dataview, tasks, templater, excalidraw*, graphs, omnisearch),
  `knowledge/` (analysis, service), `web/app.py` (FastAPI) + `web/static/`.
- Root: `server_launcher.py`, `setup_wizard.py`, `.vault-rules` (AI rules — do not edit),
  `agent_logs.md` (read it; if it is an agent work log, append an entry in its format).
- Tests: `_test_/` (`unit/...` and `test_*.py`). Baseline: **243 passed** (Python 3.12, Linux, fresh
  venv, `pip install -e ".[dev]"`, `python -m pytest -q`).
- Lint: ruff, line-length 100, select E,F,I,UP,B. Baseline: 147 findings (99 are E501).
- Docs: `README.md`, `DOCS/` (`tools-reference.md`, `codebase_reference.md`, `development.md`,
  `AICONTEXT.md`, `features/*.md`), `src/obsidian_mcp/README.md` (package readme).
- Existing safety mechanism to reuse: `str_replace_vault` supports skip rules (by tag / frontmatter);
  `create_note`/`update_note` validate-or-reject Excalidraw drawings.

## Agent contract
1. **Verify before relying.** Any "fact" in a prompt may be stale or wrong. Check it in code or against
   a primary source (installed package source, official docs). If wrong in a way that changes the
   design, stop and report.
2. **Label confidence** (high/medium/low) in PRs. Separate verified facts from assumptions; state
   assumptions explicitly. Prefer "I don't know" to plausible guessing.
3. **Minimal diffs.** No drive-by refactors, no mass reformatting, no unrelated file edits.
4. **Branching.** One branch per prompt, off `main` (or stacked per the README). Push the branch.
   Never push to or merge into `main`.
5. **Backward compatibility.** Existing tool names/params/return keys unchanged. New params optional.
   Any intentional behaviour change is called out in the PR and in its CHANGELOG entry.
6. **Adapter parity.** Implement for filesystem and REST adapters, or explicitly raise a clear
   "unsupported on REST adapter" error and document it. Do not silently degrade.
7. **Multi-vault.** Never assume a single global vault; respect the registry/active-vault model.
8. **Portability.** `pathlib`, no POSIX-only calls, test with CRLF and Unicode paths. Windows file
   locking (Obsidian holding a file open) is a real failure mode.
9. **Permissions.** New tools get a `PermissionAction`, are classified read vs write, and have tests
   proving read_only blocks writes. Once prompt 05 is merged, new tools also need annotations.
10. **Tests.** Add tests with the change. Never skip/xfail/loosen an existing test to get green.
    Run the full suite, not only your tests.
11. **Docs for everything built** (README tool sections, `DOCS/tools-reference.md`,
    `codebase_reference.md`, `AICONTEXT.md`, relevant `features/*.md`).
12. **Security.** No secrets in logs/responses; no new network listener without auth; reject path
    traversal and absolute paths (incl. Windows-style) for every new path parameter.
13. **Stop conditions** (stop and report with options, don't guess): suite red before you change
    anything; a verified fact contradicts the prompt; the change needs a heavy new dependency or a
    breaking change; you can't verify an external behaviour (Obsidian config format, REST API).

## Finish protocol (every prompt ends with this)
1. Full test suite green; `ruff check` clean on files you touched (whole `src/` after prompt 01).
2. Docs updated (contract item 11). `agent_logs.md` entry if applicable.
3. Conventional commits in logical chunks (repo style: `feat(vault):`, `fix:`, `test:`, `docs:`, `build:`).
4. Push branch. Open a draft PR if `gh` is available; otherwise print the PR body.
5. PR body sections: **Summary · What changed · Verified facts · Assumptions · Behaviour changes ·
   Testing (commands + counts) · Docs updated · Risks/rollback · Open questions · CHANGELOG entry**.
