# 05 — MCP tool annotations
Branch `feat/tool-annotations` · Depends on: 01 · Risk: low

## Goal
Every tool declares MCP `ToolAnnotations` so clients can prompt appropriately for destructive calls.

## Verified facts (re-verify)
- ~76 `@server.tool("name")` registrations across `tools/core.py`, `knowledge.py`, `multivault.py`,
  `plugins.py`. A grep for annotations found none.
- `ToolServer` Protocol declares only `tool(name)`.
- `pyproject` pins `mcp>=1.22,<2`.

## Step 0 (read-only)
1. In the installed `mcp`, check the signature of `FastMCP.tool(...)`: does it accept `annotations=`
   and `title=`? From which version? If 1.22 lacks it, raise the floor and say so.
2. List all tools (via the server's `list_tools`) with their `PermissionAction` mapping.

## Work items
1. One central table: tool name → annotations, **derived from `permissions.py`**, not hand-tagged:
   - action in `READ_ACTIONS` → `readOnlyHint=True`
   - delete / move / rename / overwrite (`update_note`, `str_replace_vault`, trash purge) →
     `destructiveHint=True`; create/append → `destructiveHint=False`
   - `idempotentHint` where genuinely idempotent (verify each, don't guess)
   - `openWorldHint=False` for all (local vault) — unless a tool touches the network (check
     `wolframscript`/REST calls and decide)
   - human-readable `title`.
2. Apply through registration (extend the `ToolServer` Protocol and any test fakes), not by editing
   76 decorators ad hoc, if a clean wrapper is possible.
3. Tests: (a) fail if any registered tool lacks annotations; (b) any tool with `readOnlyHint=True`
   must map to a read action and vice versa; (c) destructive tools are exactly the expected set.
4. Docs: explain that annotations are hints for clients, **not enforcement**; the permission profile
   remains the enforcement layer. Add a per-tool column to `DOCS/tools-reference.md` if practical.

## Acceptance
Tests above pass; `list_tools` output shows annotations; future new tools fail CI without them.

Follow the Finish protocol in `00_CONTEXT.md`.
