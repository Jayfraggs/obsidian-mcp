# 02 — Atomic writes and stale-write protection
Branch `feat/atomic-writes` · Depends on: 01 · Risk: medium

## Goal
A crash, kill, or concurrent Obsidian edit can't corrupt or silently clobber a note.

## Verified facts (re-verify)
- `FilesystemAdapter.write_note` / `append_note` use `Path.write_text` (truncate-then-write, not atomic).
- No check that the file changed between the LLM's read and its write.
- REST adapter `move_note` is read → write → delete (no atomic move); `write_note` is a PUT.
- A watchdog-based `BacklinkIndex` observes the vault and reacts to file events.

## Step 0 (read-only)
1. Find every write path (`write_text`, `open(..., "w")`, adapter methods, plugin services that write).
   List them in the PR; the helper must be used by all vault-note writers.
2. **Check (unverified, medium suspicion):** `Path.write_text` with default newline handling converts
   `\n` to `\r\n` on Windows. Write a test or script proving what happens, and whether existing CRLF
   notes get normalised. Report the result either way.
3. Check `RawNote` fields and what `read_note` returns; check whether tools can run concurrently
   (thread pool?) in the installed `mcp` FastMCP.

## Work items
1. `atomic_write_text(path, content, *, newline_policy)` helper (new module under `vault/` or
   `adapters/`): temp file in the **same directory** with a non-`.md` hidden name; write; flush;
   `os.fsync`; `os.replace`; cleanup on any failure; preserve file mode. On Windows retry
   `os.replace` on `PermissionError` (e.g. 3 tries with short backoff) before raising a clear error.
   Make sure the watchdog handler and `_is_excluded` ignore temp files.
2. Preserve line endings: detect the existing file's style on read and keep it; new files use `\n`.
   Add tests for LF and CRLF round-trips.
3. Version tokens: `read_note` returns a `version` (e.g. `mtime_ns:size` or content sha256 — choose,
   justify). Add optional `expected_version: str | None = None` to `update_note`, `append_note`,
   `str_replace_note`, `delete_note`, `move_note`, `rename_note`. Mismatch → new `ConflictError` in
   `errors.py` whose message tells the LLM to re-read and retry. `None` preserves current behaviour.
4. REST adapter has no mtime: compare a content hash by re-reading just before writing. Document
   honestly that this narrows but doesn't eliminate the race.
5. REST `move_note`: if write succeeds and delete fails, raise a distinct partial-success error that
   names both paths, rather than leaving a silent duplicate.
6. If tools can run concurrently, add a per-path lock around read-modify-write sequences.

## Tests
Simulate failure after temp write / before replace (monkeypatch `os.replace`) → original intact, no
temp left behind. Conflict detected when the file is modified between read and write. Windows retry
path (mock `PermissionError`). Line-ending preservation. Index not confused by temp files.

## Acceptance
All writers use the helper; new tests pass; docs describe `version`/`expected_version` and the
REST limitation; no existing test changed.

Follow the Finish protocol in `00_CONTEXT.md`.
