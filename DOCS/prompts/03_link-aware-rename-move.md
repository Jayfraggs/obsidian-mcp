# 03 — Link-aware rename and move
Branch `feat/link-aware-rename` · Depends on: 02 · Risk: HIGH (rewrites many notes)

## Goal
`rename_note` and `move_note` keep every incoming link valid, safely and reportably.

## Verified facts (re-verify)
- `VaultService.rename_note` / `move_note` (`vault/service.py`, ~L484–509) move the file and update
  the backlink index only. A code comment says broken links are "a user concern".
- `BacklinkIndex` (`vault/index.py`) maps notes → link **stems** via `_extract_link_stems`;
  `find(target_path)` returns linking notes. Check precisely what it keys on and returns.
- `str_replace_vault` already has skip rules (tag / frontmatter lock) in `tools/core.py`.

## Step 0 (read-only)
Read the index and link-extraction code. Write down the exact Obsidian link forms to support and
verify each against Obsidian's documented behaviour: `[[Note]]`, `[[Note|alias]]`, `[[Note#Heading]]`,
`[[Note#^block]]`, `[[folder/Note]]`, `![[Note]]` embeds, Markdown links `[t](Note.md)` /
`(folder/Note.md)` incl. URL-encoded spaces, and wikilinks inside frontmatter strings (`"[[Note]]"`).
Obsidian link matching is case-insensitive; confirm and handle.

## Work items
1. Link rewriter (pure function + tests): given content, old identity, new identity → new content
   and a count. Must skip fenced code blocks, inline code, and `%%comments%%`. Preserve alias,
   heading, and block suffixes. Rename: stem changes. Move: stem same → only path-qualified links
   change; do not rewrite stem-only links unless needed.
2. **Ambiguity rule:** if the old stem is shared by another note, stem-only links can't be attributed
   safely. Do not rewrite them; return them under `ambiguous`. State this in docs.
3. Service flow: compute all edits first (using the index for candidates, then verifying by actually
   parsing each candidate), apply via the atomic writer from 02, keep prior contents in memory and
   roll back already-written notes if a later write fails; if rollback itself fails, report the
   exact partial state. Move the note itself last.
4. Tool changes (`tools/core.py`): add `update_links: bool = True` and `dry_run: bool = False` to
   `rename_note` and `move_note`. Return `{"from","to","links_updated":[{"path","count"}],
   "skipped":[...],"ambiguous":[...]}` (extend, don't remove existing keys). Default `update_links=True`
   is an intentional behaviour change — flag it.
5. Reuse the str_replace_vault skip rules so locked notes are reported as `skipped`, never rewritten.
6. Permissions: rewriting other notes is a write — verify rename/move's action/profile covers it, or
   add an action. `dry_run` should work under read_only? Decide, justify, test.
7. REST adapter: works through `read_note`/`write_note`; check whether the index exists under REST
   and what supplies candidates there. If no index, fall back to a bounded vault scan and say so.
8. Keep the index consistent afterwards (update entries for every rewritten note).

## Tests (many)
Each link form; code-fence/inline-code exclusion; alias/heading/block preservation; case-insensitive
match; ambiguous stems; folder move with path-qualified links; embeds; frontmatter links; dry run =
no writes; rollback on injected failure; locked note skipped; CRLF notes; Unicode and spaces in names;
rename to existing name → clear error, nothing changed.

## Acceptance
Zero broken links after rename/move in the test vault fixtures; dry-run output matches real run;
docs explain forms covered, ambiguity handling, and rollback.

Follow the Finish protocol in `00_CONTEXT.md`.
