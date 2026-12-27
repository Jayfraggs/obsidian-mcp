# 11 — MCP resources and prompts
Branch `feat/resources-prompts` · Depends on: 05 · Risk: low

## Goal
Expose notes as MCP resources and ship reusable prompt templates, without making tools secondary.

## Verified facts (re-verify)
- No `@server.resource` / `@server.prompt` usage found. Server-level `instructions` are built in
  `server.py` and extended with the vault registry block.
- Client support for resources varies; tools stay the primary interface.

## Step 0 (read-only)
Check the installed `mcp` FastMCP API for `resource()` URI templates, `prompt()`, and list-change
notifications. Check how multi-vault selection could be encoded in a URI.

## Work items
1. Resources (all read-only, permission-checked as `READ_NOTE`/`LIST_FILES`):
   - `obsidian://vaults` — vault list
   - `obsidian://{vault}/note/{path}` — markdown, `text/markdown`
   - `obsidian://{vault}/tags` — tag counts (capped)
   Reuse the resolver for traversal protection; cap size and listing length; never expose files
   outside the vault or in `.obsidian`/`.trash`.
2. Prompts (parameterised): `daily_review`, `weekly_synthesis`, `inbox_triage`, `find_orphans`,
   `moc_for_topic(topic)`, `vault_health_check`. Each prompt names the tools to use.
3. **Anti-drift test:** parse every tool name referenced in prompt text and assert it exists in the
   registered tool list (so renames can't silently break prompts).
4. Keep `instructions` short; mention resources/prompts in one line at most.

## Tests
Resource read, traversal rejection, vault selection, read_only profile still allows reads,
large-note cap, prompt rendering, anti-drift test.

## Acceptance
Resources/prompts show up in `list_resources`/`list_prompts` over the stdio test harness; docs include
usage and the client-support caveat (state only what you tested).

Follow the Finish protocol in `00_CONTEXT.md`.
