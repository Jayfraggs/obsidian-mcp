# Obsidian MCP — Web UI Prompt Pack

Companion to the main improvement pack. Implements the approved "control room" redesign of the web UI
(`src/obsidian_mcp/web/`). Concept: https://claude.ai/artifact/7ugWuyXaf1BN4uzBUbLoRG (private to the
owner; the agent may not be able to open it — `reference/concept/*.dc.html` holds the same three
screens as source, and `reference/tokens.md` holds the design tokens).

## How to use
1. Give the agent `00_UI_CONTEXT.md` as standing context (plus the main pack's `00_CONTEXT.md`).
2. Run prompts in order, one fresh session and one branch each. `REVIEW_UI_PROMPT.md` in a separate session per PR.
3. You merge. The agent never pushes to `main`.

## Order, branches, dependencies

| #   | Prompt                         | Branch                 | Needs (main pack) | Risk   |
|-----|--------------------------------|------------------------|-------------------|--------|
| U01 | Tokens, shell, icon, routing   | `ui/shell-tokens`      | 10 merged first   | medium |
| U02 | Activity log (backend + feed)  | `feat/activity-log`    | 05 helpful        | high   |
| U03 | Overview page                  | `ui/overview`          | U01, U02          | medium |
| U04 | Vault manager                  | `ui/vault-manager`     | U01, 10           | high   |
| U05 | Permissions screen             | `ui/permissions`       | U01, U02, 05      | medium |
| U06 | Command palette (Ctrl K)       | `ui/command-palette`   | U01               | low    |
| U07 | Plugin workbench               | `ui/plugin-workbench`  | U01               | medium |
| U08 | Notes / Search / Graph views   | `ui/core-views`        | U01 (02, 06 nice) | medium |
| U09 | Accessibility, responsive, QA  | `ui/polish-a11y`       | all               | low    |

## Key findings baked in
- The icon exists in the repo (`src/obsidian_mcp/icon.png`, `icon.ico`) and the web UI uses neither.
  U01 tells the agent to find and use it, and to derive the accent colour from it.
- The concept's "Claude Desktop connected" can't be known by the web UI as-is. U02/U03 must derive
  health from real signals, not claim it.
- The MCP server and web UI are likely separate processes, so an in-memory activity log won't be shared.
  U02 must persist to a shared store.
- The concept loads Inter from Google Fonts for convenience only. The shipped UI must not.
