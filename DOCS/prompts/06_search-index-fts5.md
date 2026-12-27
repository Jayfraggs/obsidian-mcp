# 06 — Persistent full-text search index (SQLite FTS5)
Branch `feat/fts-search` · Depends on: 01 · Risk: medium

## Goal
Vault search cost stops scaling with vault size per query, and ranking improves.

## Verified facts (re-verify)
- `FilesystemAdapter.search_notes`: `rglob("*.md")`, reads every file, `rapidfuzz.fuzz.partial_ratio`
  over the full lowercased content, per call.
- REST adapter delegates to Obsidian's `/search/simple/` (this task does **not** change REST search).
- `BacklinkIndex` already has: watchdog observer, persisted cache (`_cache_path_for_vault`),
  incremental rebuild, debounced persistence. Reuse its lifecycle conventions.
- `semantic_search` (knowledge service) is described as "deterministic local semantic-style search"
  using cached in-memory reads. **Not inspected.** Do not change it; report whether it could reuse
  the index.

## Step 0 (read-only)
1. Benchmark the current search on a synthetic vault (5k and 20k notes; script goes in
   `_test_/bench/` or `scripts/`, not the package). Record p50/p95. **Do not claim speedups you
   haven't measured.**
2. Confirm `sqlite3` FTS5 availability on the supported Pythons/OSes (including Windows builds).
   Design a fallback to the current implementation if FTS5 is missing.

## Work items
1. Index module (per vault, stored beside the existing backlink cache): table `notes(path PK,
   mtime_ns, size)` + FTS5 virtual table over `title, headings, tags, body`; `bm25()` with a title
   boost. WAL mode; one connection per thread.
2. Build/refresh: on startup, stat-scan and update only changed/new/removed files. Live updates via
   the existing watchdog handler if feasible (prefer one observer, not two). Exclude `.obsidian`,
   `.trash`, temp files (see 02/04).
3. Query handling: sanitize user input for FTS syntax (quotes, `*`, `:` `-` `^`, unbalanced quotes);
   support phrase queries and prefix. If zero hits, fall back to rapidfuzz over **titles/paths only**.
4. Keep the return shape `RawSearchResult(path, score, preview)`. Define and document score
   normalisation. Snippets via FTS `snippet()` or the existing `_preview`.
5. Config `OBSIDIAN_MCP_SEARCH_BACKEND = fts | fuzzy` (default `fts` with automatic fallback).
   Corrupt/locked DB → delete and rebuild, log once.
6. Surface index state (note count, last update, backend) in `vault_status`. Optional
   `search_reindex` tool (write-class permission, justify).

## Tests
Build; incremental create/modify/delete/move; special-character and Unicode queries; excluded
folders; corrupt DB rebuild; fallback when FTS5 missing (monkeypatch); result parity smoke test vs
old implementation on a fixture (top hit is the same for exact-title queries).

## Acceptance
Measured before/after numbers in the PR; no existing search test changed; docs updated.

Follow the Finish protocol in `00_CONTEXT.md`.
