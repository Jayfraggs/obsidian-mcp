# 09 — Attachments and Canvas
Branch `feat/attachments-canvas` · Depends on: 02, 05 · Risk: medium

## Goal
Read/list/save non-note files safely, and create valid `.canvas` files via validated tools.

## Verified facts (re-verify)
- `ObsidianAdapter` is text-oriented (`read_note`/`write_note`); no binary methods.
- Path resolver exposes `resolve_note_path` (check whether it permits non-`.md` files).
- `create_note`/`update_note` already validate-or-reject Excalidraw content (`tools/core.py`
  ~L60–72). Earlier Excalidraw failures were the LLM hand-writing JSON — the same risk applies to
  `.canvas`.
- `list_files` — check whether it lists only markdown.

## Step 0 (read-only)
Verify the JSON Canvas spec (jsoncanvas.org v1.0): node types `text`/`file`/`link`/`group`, required
fields, id format, color values, edge fields. Verify the `attachmentFolderPath` key in
`.obsidian/app.json`. Check the REST API's binary GET/PUT behaviour.

## Work items — attachments
1. Resolver: `resolve_file_path` with the same traversal and absolute-path rejection (including
   Windows-style) as notes. Add a unit test per rejection class.
2. Adapter ABC: `read_bytes`, `write_bytes`, `list_attachments`; implement for filesystem and REST
   (or raise a clear unsupported error).
3. Tools: `list_attachments(folder=None, ext=None)`; `read_attachment(path)` → image content for
   common image types up to a configurable byte cap (default conservative, e.g. 5 MB), metadata
   only for everything else; `save_attachment(path, data_base64)` with a size cap, extension
   allowlist (configurable; no executables/scripts), refuse overwrite unless explicit;
   `find_orphan_attachments()` (read-only; parses `![[x]]` and `![](x)`).
4. Default save location from `attachmentFolderPath` when no folder is given; otherwise vault root.
5. Exclude `.obsidian`, `.trash`, temp files from listings.

## Work items — canvas
1. Pydantic models for the canvas spec; `canvas_read(path)`, `canvas_create(path, nodes, edges)`,
   `canvas_add_node`, `canvas_add_edge`, `canvas_from_notes(paths, layout="grid"|"radial")`.
2. Validate: unique 16-hex ids, integer geometry, edges reference existing nodes, colours
   (`"1"`–`"6"` or hex). Repair only unambiguous issues; otherwise reject with a precise error.
3. Extend the Excalidraw-style guard so raw `.canvas` writes through note tools are validated or
   rejected (only if those tools can write `.canvas`; otherwise state that and skip).
4. Simple deterministic layouts; no overlap in the grid layout (test it).

## Tests
Traversal rejection; size/extension caps; image return; orphan detection; canvas validation
(spec examples + malformed), layout non-overlap; permissions and annotations (prompt 05 rules).

## Acceptance
Generated `.canvas` files open in Obsidian (state whether you could test this or not — don't claim
it if you couldn't); docs include limits and defaults.

Follow the Finish protocol in `00_CONTEXT.md`.
