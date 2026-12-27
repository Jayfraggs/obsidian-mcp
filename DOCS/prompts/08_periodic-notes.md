# 08 — Daily and periodic notes
Branch `feat/periodic-notes` · Depends on: 02 · Risk: low

## Goal
Let the LLM get/create/append to daily (and optionally weekly/monthly) notes using the vault's own
configuration.

## Verified facts (re-verify)
- No daily/periodic-note tool exists in `src/` (only mentions in web UI/README text).
- A Templater service exists (`plugins/templater.py`).

## Step 0 (read-only)
Verify the config sources from primary documentation or real files (**do not assume the formats**):
core Daily Notes (`.obsidian/daily-notes.json`: folder, format, template) and the Periodic Notes
community plugin (`.obsidian/plugins/periodic-notes/data.json`). If you can't verify, say so, use
defaults (folder = vault root, format `YYYY-MM-DD`), and make config overridable via env/settings.

## Work items
1. Config reader per vault (multi-vault aware), tolerant of missing/invalid files.
2. Moment.js → Python date format converter for the common tokens (`YYYY MM DD ddd dddd [literal]`,
   week tokens if supporting weekly). Unsupported token → explicit error, never a wrong filename.
3. Tools: `daily_note_get(date=None)`, `daily_note_create(date=None)` (idempotent: returns existing),
   `daily_note_append(content, date=None, section=None)` (insert at end of the named heading's
   section; create the heading if missing), and `periodic_note_*` for `weekly`/`monthly` only if the
   config reader makes it cheap — otherwise state it as deferred in the PR.
4. Template: apply the configured template with the core placeholders (`{{date}}`, `{{time}}`,
   `{{title}}` — verify); if Templater syntax is present and Templater support is enabled, delegate
   to the existing service; otherwise leave it untouched and say so.
5. Dates: ISO `YYYY-MM-DD` input, server-local timezone; document it. No natural-language parsing.

## Tests
Format conversion table; missing config; idempotent create; append to existing/missing section;
CRLF; custom folder/format; permissions (get = read, create/append = write).

## Acceptance
Works on a vault with no daily-notes config and on one with custom folder/format fixtures; docs
include examples.

Follow the Finish protocol in `00_CONTEXT.md`.
