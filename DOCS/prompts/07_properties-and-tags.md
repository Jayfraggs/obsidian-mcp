# 07 — Properties (frontmatter) and tags tools
Branch `feat/properties-tags` · Depends on: 02 · Risk: medium

## Goal
First-class, diff-minimal tools for frontmatter properties and tags.

## Verified facts (re-verify)
- Deps include `python-frontmatter` and `pyyaml`. `vault/metadata.py` exists (not inspected).
- Related tools already exist: `auto_tag`, `dataview_extract_fields`, `dataview_add_fields`. Read
  them first; **do not duplicate** — reuse or compose.

## Step 0 (read-only)
1. Read `metadata.py`, the Dataview field tools, and `auto_tag`; list overlaps.
2. Prove with a test what `python-frontmatter` + PyYAML do to a note with comments, key order,
   quoting style, and multi-line strings on round trip. (Expect churn; measure it.)

## Work items
1. Decide the write strategy and justify it in the PR: (a) surgical text edits of the frontmatter
   block, or (b) `ruamel.yaml` round-trip (new dependency — acceptable only if round-trip tests
   prove preservation of comments/order/quotes). Fall back to full rewrite only with an explicit
   `"reformatted": true` flag in the result.
2. Tools:
   - `get_properties(path)`
   - `set_properties(path, properties, merge=True)`
   - `delete_properties(path, keys)`
   - `list_tags(min_count=1, nested=True)` and `find_notes_by_tag(tag, include_nested=True)`
   - `add_tags(path, tags)` / `remove_tags(path, tags)` (frontmatter `tags`)
   - `rename_tag(old, new, dry_run=True)` — **dry_run defaults to True**.
3. Tag semantics (verify against Obsidian docs): frontmatter `tags` may be a list or a
   comma/space-separated string; inline `#tag` only outside code and not a heading marker; nested
   `a/b`; case-insensitive matching; purely numeric tags are invalid.
4. `rename_tag` updates frontmatter and inline occurrences, honours nested children (`old/child` →
   `new/child`), skips code, honours the skip rules from `str_replace_vault`, and reports per-note.
5. All writes use the atomic helper and accept `expected_version` (prompt 02). Reads are in
   `READ_ACTIONS`; writes require safe_write.

## Tests
Round-trip preservation; string vs list `tags`; nested tags; inline vs code-fenced; rename dry run =
no writes; locked note skipped; invalid YAML → clear error, file untouched; permissions.

## Acceptance
Property/tag edits produce minimal diffs on fixtures with comments; docs list every tool.

Follow the Finish protocol in `00_CONTEXT.md`.
