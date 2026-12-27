# Obsidian MCP — Agent Prompt Pack

Prompts for a coding agent (Claude Code, Cursor, etc.) to implement the improvements proposed for
`Jayfraggs/obsidian-mcp`. Written against commit `615717d` (2026-12-26). Every "fact" inside is
labelled so the agent re-verifies it instead of trusting it.

## How to use

1. Give the agent `00_CONTEXT.md` as standing context (project instructions, or paste it first).
2. Run prompts **in numeric order**, one per fresh session, one branch each. Or give it
   `00_RUN_ALL.md` to drive the whole sequence with a check-in after each step.
3. After each PR-ready branch, run `REVIEW_PROMPT.md` in a *separate* session against the diff.
4. You merge. The agent never pushes to `main`.

## Order, dependencies, risk

| #  | Prompt                          | Branch                | Depends on | Risk   |
|----|---------------------------------|-----------------------|------------|--------|
| 01 | CI + lint cleanup               | `chore/ci-lint`       | —          | low    |
| 02 | Atomic writes + concurrency     | `feat/atomic-writes`  | 01         | medium |
| 03 | Link-aware rename/move          | `feat/link-aware-rename` | 02      | high   |
| 04 | Soft delete / trash             | `feat/soft-delete`    | 02         | medium |
| 05 | Tool annotations                | `feat/tool-annotations` | 01       | low    |
| 06 | FTS5 search index               | `feat/fts-search`     | 01         | medium |
| 07 | Properties + tags tools         | `feat/properties-tags`| 02         | medium |
| 08 | Daily/periodic notes            | `feat/periodic-notes` | 02         | low    |
| 09 | Attachments + canvas            | `feat/attachments-canvas` | 02, 05 | medium |
| 10 | Web UI auth hardening           | `feat/web-auth`       | 01         | medium |
| 11 | MCP resources + prompts         | `feat/resources-prompts` | 05      | low    |
| 12 | Streamable HTTP transport       | `feat/http-transport` | 10, 11     | high   |
| 13 | Deps cleanup + changelog        | `chore/deps-release`  | all        | low    |

If a dependency isn't merged yet, the agent stacks its branch on the dependency branch and says so
in the PR description.

## Known findings baked into the prompts

- Verified: `rename_note`/`move_note` do not rewrite incoming links (`vault/service.py`).
- Verified: filesystem `delete_note` is a permanent `unlink()`; `write_text` is non-atomic.
- Verified: no tool annotations; stdio only; only CI workflow is a manual TestPyPI publish.
- Unverified (agent must check): CRLF conversion on Windows writes; `vault_switch` being global
  state (matters for HTTP); the duplicate `src/obsidian_mcp/pyproject.toml`.
