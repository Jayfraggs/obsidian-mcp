"""Service layer for Obsidian vault note and file operations.

``VaultService`` is now adapter-backed: all raw filesystem (or REST API)
I/O is delegated to an ``ObsidianAdapter``.  The public method signatures
and return shapes are **identical** to the original implementation so that
``KnowledgeService``, all MCP tools, and the Web UI need zero changes.

Construction
------------
    # Original (still works – uses FilesystemAdapter automatically):
    svc = VaultService(vault_path)

    # Adapter-aware (preferred from __main__ / web app):
    adapter = AutoAdapter.from_settings(settings)
    svc = VaultService(vault_path, adapter=adapter)

PERF FIXES (2026-06):
- BacklinkIndex (vault/index.py) provides O(1) find_backlinks via an
  inverted dict built once at startup and kept live by a watchdog thread.
- read_note defaults include_backlinks=False; callers opt in explicitly.
- list_files has a 5-second TTL cache to avoid repeated rglob calls.
- write/move/delete mutations notify the index directly so it stays
  consistent even if watchdog events arrive with a small delay.

FIND-REPLACE UPDATE:
- str_replace_vault now accepts exception_rules, dry_run, backup,
  and whole_word parameters. See method docstring for full details.
"""

from __future__ import annotations

import base64
import binascii
import logging
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypedDict

from obsidian_mcp.adapters.base import ObsidianAdapter, RawNote
from obsidian_mcp.adapters.filesystem import FilesystemAdapter
from obsidian_mcp.errors import (
    ConflictError,
    NoteAlreadyExistsError,
    NoteNotFoundError,
    PartialOperationError,
    StringNotFoundError,
    StringNotUniqueError,
    VaultOperationError,
    VaultPathError,
)
from obsidian_mcp.vault.atomic_io import (
    PathLockRegistry,
    atomic_write_text,
    content_version,
    file_version,
    is_temp_file,
)
from obsidian_mcp.vault.attachments import (
    DEFAULT_ATTACHMENT_MAX_BYTES,
    IMAGE_MIME_TYPES,
    guess_mime_type,
    load_attachment_folder,
    parse_allowed_extensions,
    validate_attachment_extension,
)
from obsidian_mcp.vault.attachments import find_orphan_attachments as compute_orphan_attachments
from obsidian_mcp.vault.index import BacklinkIndex
from obsidian_mcp.vault.links import rewrite_links_in_text
from obsidian_mcp.vault.metadata import extract_note_metadata
from obsidian_mcp.vault.paths import VaultPathResolver
from obsidian_mcp.vault.periodic import (
    append_to_section,
    expand_core_placeholders,
    has_templater_syntax,
    load_periodic_config,
    normalize_period,
    parse_iso_date,
    periodic_note_relpath,
)
from obsidian_mcp.vault.properties import (
    coerce_tags_list,
    delete_properties_in_text,
    extract_all_tags,
    parse_frontmatter_dict,
    rename_tag_in_text,
    set_properties_in_text,
    tag_matches,
    validate_tag,
)
from obsidian_mcp.vault.search_index import SearchIndex, fts5_available

logger = logging.getLogger("obsidian_mcp.vault.service")

_WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)")

# Backup folder name at vault root (hidden from Obsidian file explorer).
_BACKUP_DIR = ".mcp-backups"

# Obsidian-compatible local trash folder at vault root.
_TRASH_DIR = ".trash"

# Upper bound for fallback vault scan when BacklinkIndex is unavailable (e.g. REST adapter).
_MAX_LINK_SCAN_FILES = 500


class ExceptionRule(TypedDict):
    """A single exception rule for str_replace_vault.

    type:
        One of: "folder", "tag", "frontmatter", "path_glob", "contains_string"
    value:
        The value to match against for that rule type.

    Examples
    --------
    {"type": "folder",          "value": "30-References"}
    {"type": "tag",             "value": "#archived"}
    {"type": "frontmatter",     "value": "status: locked"}
    {"type": "path_glob",       "value": "Templates"}
    {"type": "contains_string", "value": "DO NOT EDIT"}
    """

    type: str
    value: str


def _note_matches_exception(
    vault_rel: str,
    content: str,
    rules: list[ExceptionRule],
) -> tuple[bool, str]:
    """Return (True, reason) if any exception rule matches; (False, "") otherwise.

    Rules use OR logic: the first matching rule wins and the note is skipped.

    Parameters
    ----------
    vault_rel:
        Vault-relative path of the note (e.g. "Projects/Foo.md").
    content:
        Full text content of the note.
    rules:
        List of ExceptionRule dicts supplied by the caller.
    """
    for rule in rules:
        rule_type = rule.get("type", "")
        rule_value = rule.get("value", "")

        if rule_type == "folder":
            # Match if the note's path starts with the given folder prefix.
            prefix = rule_value.rstrip("/") + "/"
            if vault_rel.startswith(prefix) or f"/{rule_value.rstrip('/')}/" in f"/{vault_rel}":
                return True, f"folder rule matched '{rule_value}'"

        elif rule_type == "tag":
            # Match Obsidian inline tags: #tagname (space or end-of-line boundary).
            tag = rule_value if rule_value.startswith("#") else f"#{rule_value}"
            # Simple check: tag appears in content followed by space, newline, or EOF.
            pattern = re.escape(tag) + r"(?=[\s,\]]|$)"
            if re.search(pattern, content, re.MULTILINE):
                return True, f"tag rule matched '{rule_value}'"

        elif rule_type == "frontmatter":
            # Match a key: value substring inside the YAML frontmatter block.
            fm_match = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
            if fm_match and rule_value in fm_match.group(1):
                return True, f"frontmatter rule matched '{rule_value}'"

        elif rule_type == "path_glob":
            # Match if vault_rel contains the given substring.
            if rule_value in vault_rel:
                return True, f"path_glob rule matched '{rule_value}'"

        elif rule_type == "contains_string":
            # Match if the note body contains the sentinel string.
            if rule_value in content:
                return True, f"contains_string rule matched '{rule_value}'"

        else:
            logger.warning("Unknown exception rule type '%s' — skipping", rule_type)

    return False, ""


def _build_search_pattern(old_str: str, *, whole_word: bool, case_sensitive: bool) -> re.Pattern[str]:
    """Compile a search pattern for the given options.

    For whole_word=True on hyphenated strings (e.g. "DeepSeek-V4-Flash"),
    \\b anchors are unreliable because hyphens break word boundaries.
    Instead we assert that the match is not immediately preceded or followed
    by an alphanumeric character, which is the correct semantic for
    model-name–style identifiers.
    """
    escaped = re.escape(old_str)
    if whole_word:
        # Exclude alphanumeric AND hyphen from boundaries so that
        # "DeepSeek-V4-Flash" does not match inside "DeepSeek-V4-Flash-Lite".
        pattern = rf"(?<![A-Za-z0-9\-]){escaped}(?![A-Za-z0-9\-])"
    else:
        pattern = escaped
    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile(pattern, flags)


def _apply_replacement(
    content: str,
    pattern: re.Pattern[str],
    new_str: str,
    *,
    require_unique_per_note: bool,
) -> tuple[str | None, str | None]:
    """Return (new_content, None) on success or (None, error_reason) on skip.

    Returns None for new_content if the content would be unchanged.
    """
    matches = list(pattern.finditer(content))
    count = len(matches)

    if count == 0:
        return None, None  # unchanged — not an error

    if count > 1 and require_unique_per_note:
        return None, f"ambiguous — {count} occurrences found"

    new_content = (
        pattern.sub(new_str, content)
        if not require_unique_per_note
        else content[:matches[0].start()] + new_str + content[matches[0].end():]
    )
    return new_content, None


class VaultService:
    """Perform safe operations inside an Obsidian vault."""

    _FILE_LIST_TTL = 5.0  # seconds

    def __init__(
        self,
        vault_path: Path,
        adapter: ObsidianAdapter | None = None,
        *,
        delete_mode: str = "trash",
        search_backend: str = "fts",
        attachment_max_bytes: int = DEFAULT_ATTACHMENT_MAX_BYTES,
        attachment_allowed_extensions: str | None = None,
    ) -> None:
        self.resolver = VaultPathResolver(vault_path)
        self._vault_path = vault_path
        self._attachment_max_bytes = max(1, int(attachment_max_bytes))
        self._attachment_allowed_extensions = parse_allowed_extensions(
            attachment_allowed_extensions
        )
        self._adapter: ObsidianAdapter = (
            adapter if adapter is not None else FilesystemAdapter(vault_path)
        )
        normalized_mode = str(delete_mode).lower()
        if normalized_mode not in ("trash", "permanent"):
            raise ValueError(f"Unsupported delete_mode: {delete_mode!r}")
        self._delete_mode: str = normalized_mode
        normalized_search = str(search_backend).lower()
        if normalized_search not in ("fts", "fuzzy"):
            raise ValueError(f"Unsupported search_backend: {search_backend!r}")
        self._search_backend_requested = normalized_search
        self._search_index: SearchIndex | None = None
        if (
            normalized_search == "fts"
            and self._uses_local_filesystem()
            and fts5_available()
        ):
            self._search_index = SearchIndex(vault_path)
        self._file_list_cache: tuple[list[str], float] | None = None
        self._index = BacklinkIndex(vault_path, on_change=self._on_file_change)
        self._locks = PathLockRegistry()

    def _on_file_change(self, kind: str, rel: str, abs_path: Path | None) -> None:
        if self._search_index is None or not self._search_index.is_ready():
            return
        if kind == "remove":
            self._search_index.remove_file(rel)
        elif abs_path is not None:
            self._search_index.update_file(abs_path)

    # ------------------------------------------------------------------ #
    # Lifecycle  (call from __main__.py around server.run())
    # ------------------------------------------------------------------ #

    def start(self) -> None:
        """Build the backlink (and optional FTS5 search) index and start the watchdog observer.

        Must be called once before serving MCP requests.
        """
        self._index.build()
        if self._search_index is not None:
            self._search_index.build()
        self._index.start()
        logger.info("VaultService started (index ready, watcher running)")

    def stop(self) -> None:
        """Shut down the watchdog observer thread and close the search index cleanly."""
        self._index.stop()
        if self._search_index is not None:
            self._search_index.close()
        logger.info("VaultService stopped")

    # ------------------------------------------------------------------ #
    # Note CRUD
    # ------------------------------------------------------------------ #

    def create_note(self, path: str, content: str) -> dict[str, Any]:
        """Create a new markdown note."""
        note_path = self.resolver.resolve_note_path(path)
        vault_rel = self.resolver.to_vault_relative(note_path)
        with self._locks.lock(vault_rel):
            existing = self._adapter.read_note(vault_rel)
            if existing.exists:
                raise NoteAlreadyExistsError("Note already exists.")
            self._adapter.write_note(vault_rel, content)
            version = self._current_version(note_path, content)
        self._invalidate_file_list()
        # Eagerly update index (watchdog may lag by ~100 ms)
        self._index._add_file(note_path)
        return self._note_payload(vault_rel, content, version=version)

    def read_note(self, path: str, *, include_backlinks: bool = False) -> dict[str, Any]:
        """Read a markdown note with metadata and content-hash ``version`` token.

        Backlinks default to an empty list. Pass ``include_backlinks=True``
        only when the caller explicitly needs them — the index makes it O(1)
        but it still adds a dict lookup + set copy per call.
        """
        note_path = self.resolver.resolve_note_path(path)
        vault_rel = self.resolver.to_vault_relative(note_path)
        raw = self._adapter.read_note(vault_rel)
        if not raw.exists:
            raise NoteNotFoundError("Note was not found.")
        version = raw.version or content_version(raw.content)
        payload = self._note_payload(vault_rel, raw.content, version=version)
        payload["backlinks"] = self.find_backlinks(path) if include_backlinks else []
        return payload

    def update_note(
        self,
        path: str,
        content: str,
        *,
        expected_version: str | None = None,
    ) -> dict[str, Any]:
        """Replace the full contents of a markdown note."""
        note_path = self.resolver.resolve_note_path(path)
        vault_rel = self.resolver.to_vault_relative(note_path)
        with self._locks.lock(vault_rel):
            raw = self._adapter.read_note(vault_rel)
            if not raw.exists:
                raise NoteNotFoundError("Note was not found.")
            self._check_version(vault_rel, raw, expected_version)
            self._adapter.write_note(vault_rel, content)
            version = self._current_version(note_path, content)
        # Update index with new link set for this note
        self._index._update_file(note_path)
        return self._note_payload(vault_rel, content, version=version)

    def append_note(
        self,
        path: str,
        content: str,
        *,
        expected_version: str | None = None,
    ) -> dict[str, Any]:
        """Append content to a markdown note."""
        note_path = self.resolver.resolve_note_path(path)
        vault_rel = self.resolver.to_vault_relative(note_path)
        with self._locks.lock(vault_rel):
            raw = self._adapter.read_note(vault_rel)
            if not raw.exists:
                raise NoteNotFoundError("Note was not found.")
            self._check_version(vault_rel, raw, expected_version)
            self._adapter.append_note(vault_rel, content)
            updated = self._adapter.read_note(vault_rel)
            version = updated.version or content_version(updated.content)
        # Re-index: appended content may add new wikilinks
        self._index._update_file(note_path)
        return self._note_payload(vault_rel, updated.content, version=version)

    def str_replace_note(
        self,
        path: str,
        old_str: str,
        new_str: str = "",
        *,
        expected_version: str | None = None,
    ) -> dict[str, Any]:
        """Replace one exact occurrence of *old_str* with *new_str* in a note.

        Mirrors the computer-use str_replace tool: *old_str* must match the
        raw note content exactly and appear exactly once. This avoids the
        cost and risk of resending an entire note via update_note just to
        change one line — and the uniqueness check prevents silently
        editing the wrong occurrence when a phrase repeats.

        Raises
        ------
        NoteNotFoundError
            If the note does not exist.
        ConflictError
            If *expected_version* is provided and does not match current version.
        StringNotFoundError
            If old_str does not occur anywhere in the note.
        StringNotUniqueError
            If old_str occurs more than once — the caller must supply
            more surrounding context to make the match unique.
        """
        note_path = self.resolver.resolve_note_path(path)
        vault_rel = self.resolver.to_vault_relative(note_path)
        with self._locks.lock(vault_rel):
            raw = self._adapter.read_note(vault_rel)
            if not raw.exists:
                raise NoteNotFoundError("Note was not found.")
            self._check_version(vault_rel, raw, expected_version)

            occurrences = raw.content.count(old_str)
            if occurrences == 0:
                raise StringNotFoundError(
                    f"old_str was not found in '{vault_rel}'.",
                    internal_detail=f"old_str={old_str!r}",
                )
            if occurrences > 1:
                raise StringNotUniqueError(
                    f"old_str occurs {occurrences} times in '{vault_rel}' — it must be unique. "
                    "Include more surrounding context in old_str to disambiguate.",
                    internal_detail=f"old_str={old_str!r} occurrences={occurrences}",
                )

            new_content = raw.content.replace(old_str, new_str, 1)
            self._adapter.write_note(vault_rel, new_content)
            version = self._current_version(note_path, new_content)
        self._index._update_file(note_path)
        return self._note_payload(vault_rel, new_content, version=version)

    def str_replace_vault(
        self,
        old_str: str,
        new_str: str = "",
        *,
        require_unique_per_note: bool = True,
        path_glob: str | None = None,
        whole_word: bool = False,
        case_sensitive: bool = True,
        dry_run: bool = True,
        backup: bool = False,
        exception_rules: list[ExceptionRule] | None = None,
    ) -> dict[str, Any]:
        """Replace *old_str* with *new_str* across every matching note in the vault.

        Unlike str_replace_note, this is a best-effort batch operation:
        one note failing to match does not abort the rest. Every note is
        attempted and the outcome is reported per-path.

        Parameters
        ----------
        old_str:
            Exact text to search for in each note.
        new_str:
            Replacement text.
        require_unique_per_note:
            If True (default), a note where old_str occurs more than once
            is skipped and reported under "ambiguous" rather than guessing
            which occurrence to replace. If False, ALL occurrences in a
            matching note are replaced.
        path_glob:
            Optional substring filter — only notes whose vault-relative
            path contains this substring are considered.
        whole_word:
            If True, only match old_str when it is not immediately preceded
            or followed by an alphanumeric character. Safe for hyphenated
            strings like "DeepSeek-V4-Flash" (unlike \\b anchors).
        case_sensitive:
            If False, matching is case-insensitive. Default True.
        dry_run:
            If True (default), no files are written or backed up. Returns
            a full preview of what would be changed and skipped.
            Always run dry_run=True first to verify before committing.
        backup:
            If True (and dry_run=False), copies each affected note to
            .mcp-backups/<timestamp>/<vault-relative-path> before writing.
            Backups are never created during a dry run.
        exception_rules:
            List of rules. If a note matches ANY rule it is skipped.
            Each rule is a dict with keys "type" and "value".

            Supported types:
              "folder"          — skip notes inside this folder
                                  e.g. {"type": "folder", "value": "30-References"}
              "tag"             — skip notes containing this Obsidian tag
                                  e.g. {"type": "tag", "value": "#archived"}
              "frontmatter"     — skip notes whose YAML frontmatter contains
                                  this key:value substring
                                  e.g. {"type": "frontmatter", "value": "status: locked"}
              "path_glob"       — skip notes whose path contains this substring
                                  e.g. {"type": "path_glob", "value": "Templates"}
              "contains_string" — skip notes that contain this sentinel string
                                  e.g. {"type": "contains_string", "value": "DO NOT EDIT"}

        Returns
        -------
        dict with keys:
            dry_run        — bool, whether this was a preview run
            updated        — list of vault-relative paths changed (or would change)
            skipped        — list of {path, reason} dicts for exception-skipped notes
            ambiguous      — list of paths skipped due to >1 occurrence
                             (only when require_unique_per_note=True)
            unchanged_count — count of notes scanned with zero occurrences
            backup_dir     — str path of backup directory (None if backup=False or dry_run)
        """
        rules: list[ExceptionRule] = exception_rules or []
        pattern = _build_search_pattern(old_str, whole_word=whole_word, case_sensitive=case_sensitive)

        updated: list[str] = []
        skipped: list[dict[str, str]] = []
        ambiguous: list[str] = []
        unchanged_count = 0
        backup_dir: str | None = None

        # Determine backup directory once per call (timestamp-stamped).
        if backup and not dry_run:
            ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            backup_root = self._vault_path / _BACKUP_DIR / ts
            backup_dir = str(backup_root)

        for file_path in self.list_files():
            if not file_path.endswith(".md"):
                continue
            if path_glob and path_glob not in file_path:
                continue

            raw = self._adapter.read_note(file_path)
            if not raw.exists:
                continue

            # --- Exception rules check ---
            matched_exception, reason = _note_matches_exception(file_path, raw.content, rules)
            if matched_exception:
                skipped.append({"path": file_path, "reason": reason})
                continue

            # --- Replacement logic ---
            new_content, error_reason = _apply_replacement(
                raw.content,
                pattern,
                new_str,
                require_unique_per_note=require_unique_per_note,
            )

            if error_reason:
                ambiguous.append(file_path)
                continue

            if new_content is None:
                # No occurrences found in this note.
                unchanged_count += 1
                continue

            # Content would/will change.
            if not dry_run:
                # Optionally back up before writing.
                if backup and backup_dir:
                    self._backup_note(file_path, raw.content, backup_root)

                self._adapter.write_note(file_path, new_content)
                note_path = self.resolver.resolve_note_path(file_path)
                self._index._update_file(note_path)

            updated.append(file_path)

        if updated and not dry_run:
            self._invalidate_file_list()

        return {
            "dry_run": dry_run,
            "updated": updated,
            "skipped": skipped,
            "ambiguous": ambiguous,
            "unchanged_count": unchanged_count,
            "backup_dir": backup_dir,
        }

    def delete_note(
        self,
        path: str,
        *,
        expected_version: str | None = None,
    ) -> dict[str, Any]:
        """Delete a markdown note (moves to ``.trash/`` by default; unlink in permanent mode).

        Returns existing ``path`` and ``deleted`` keys extended with
        ``trashed_to``, ``mode``, and ``orphaned_links_from``.
        """
        note_path = self.resolver.resolve_note_path(path)
        vault_rel = self.resolver.to_vault_relative(note_path)
        with self._locks.lock(vault_rel):
            raw = self._adapter.read_note(vault_rel)
            if not raw.exists:
                raise NoteNotFoundError("Note was not found.")
            self._check_version(vault_rel, raw, expected_version)
            orphaned = self._find_orphans(vault_rel)
            trashed_to: str | None = None
            if self._delete_mode == "permanent":
                self._adapter.delete_note(vault_rel)
            else:
                trashed_to = self._trash_destination(vault_rel)
                with self._locks.lock(trashed_to):
                    self._adapter.move_note(vault_rel, trashed_to)
        self._invalidate_file_list()
        self._index._remove_file(vault_rel)
        return {
            "path": vault_rel,
            "deleted": True,
            "trashed_to": trashed_to,
            "mode": self._delete_mode,
            "orphaned_links_from": orphaned,
        }

    def list_trash(self, limit: int = 100) -> list[dict[str, Any]]:
        """List files currently inside ``<vault>/.trash/``.

        Raises ``VaultOperationError`` on the REST adapter because the Obsidian
        Local REST API hides dot-folders from directory listings.
        """
        if not self._uses_local_filesystem():
            raise VaultOperationError(
                "list_trash is unsupported on the REST adapter because the Obsidian "
                "Local REST API does not list dot-folders like '.trash/'."
            )
        trash_root = self._vault_path / _TRASH_DIR
        if not trash_root.exists() or not trash_root.is_dir():
            return []
        entries: list[dict[str, Any]] = []
        for item in sorted(trash_root.rglob("*")):
            if not item.is_file() or is_temp_file(item):
                continue
            rel_in_trash = item.relative_to(trash_root).as_posix()
            stat_info = item.stat()
            entries.append({
                "trash_path": f"{_TRASH_DIR}/{rel_in_trash}",
                "original_path": rel_in_trash,
                "size": stat_info.st_size,
                "deleted_at": datetime.fromtimestamp(stat_info.st_mtime, UTC).isoformat(),
            })
            if len(entries) >= max(0, limit):
                break
        return entries

    def restore_note(
        self,
        trash_path: str,
        destination: str | None = None,
    ) -> dict[str, Any]:
        """Restore a file from ``.trash/`` back into the vault without overwriting."""
        trash_abs = self.resolver.resolve_relative_path(trash_path)
        trash_rel = self.resolver.to_vault_relative(trash_abs)
        prefix = f"{_TRASH_DIR}/"
        if not trash_rel.startswith(prefix) or len(trash_rel) <= len(prefix):
            raise VaultPathError(f"trash_path must be inside '{_TRASH_DIR}/': {trash_path!r}")

        if destination is not None:
            dest_abs = self.resolver.resolve_note_path(destination)
        else:
            dest_abs = self.resolver.resolve_relative_path(trash_rel[len(prefix) :])
        dest_rel = self.resolver.to_vault_relative(dest_abs)
        if dest_rel == _TRASH_DIR or dest_rel.startswith(prefix):
            raise VaultPathError("Restore destination must be outside '.trash/'.")

        with self._locks.lock(trash_rel, dest_rel):
            raw_trash = self._adapter.read_note(trash_rel)
            if not raw_trash.exists:
                raise NoteNotFoundError(f"Trashed note not found: '{trash_rel}'.")
            raw_dest = self._adapter.read_note(dest_rel)
            if raw_dest.exists:
                raise NoteAlreadyExistsError(
                    f"Cannot restore to '{dest_rel}' because a note already exists there."
                )
            self._adapter.move_note(trash_rel, dest_rel)

        self._invalidate_file_list()
        if self._uses_local_filesystem():
            self._index._add_file(dest_abs)
        return {
            "restored_from": trash_rel,
            "path": dest_rel,
            "restored": True,
        }

    def _trash_destination(self, vault_rel: str) -> str:
        """Return a collision-free path under ``.trash/`` preserving relative layout."""
        candidate = f"{_TRASH_DIR}/{vault_rel}"
        if not self._adapter.read_note(candidate).exists:
            return candidate
        ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        rel_path = Path(vault_rel)
        suffix = "".join(rel_path.suffixes)
        base_name = rel_path.name[: -len(suffix)] if suffix else rel_path.name
        parent = rel_path.parent.as_posix()
        parent_prefix = "" if parent == "." else f"{parent}/"
        for attempt in range(1, 1000):
            tag = ts if attempt == 1 else f"{ts}-{attempt}"
            numbered = f"{_TRASH_DIR}/{parent_prefix}{base_name}-{tag}{suffix}"
            if not self._adapter.read_note(numbered).exists:
                return numbered
        raise VaultOperationError(f"Could not find a unique trash path for '{vault_rel}'.")

    def _find_orphans(self, vault_rel: str) -> list[str]:
        """Return sorted vault paths linking to *vault_rel* (excluding itself)."""
        if self._uses_local_filesystem() and self._index.is_ready():
            return [p for p in self._index.find(vault_rel) if p != vault_rel]
        return self._find_backlinks_linear(vault_rel)

    def move_note(
        self,
        source: str,
        destination: str,
        *,
        expected_version: str | None = None,
        update_links: bool = True,
        dry_run: bool = False,
        exception_rules: list[ExceptionRule] | None = None,
    ) -> dict[str, Any]:
        """Move a markdown note to another vault-relative path, optionally updating links."""
        src_path = self.resolver.resolve_note_path(source)
        dst_path = self.resolver.resolve_note_path(destination)
        return self._move_with_links(
            src_path,
            dst_path,
            expected_version=expected_version,
            update_links=update_links,
            dry_run=dry_run,
            exception_rules=exception_rules,
        )

    def rename_note(
        self,
        path: str,
        new_name: str,
        *,
        expected_version: str | None = None,
        update_links: bool = True,
        dry_run: bool = False,
        exception_rules: list[ExceptionRule] | None = None,
    ) -> dict[str, Any]:
        """Rename a markdown note within its current folder, optionally updating links."""
        src_path = self.resolver.resolve_note_path(path)
        dst_path = src_path.with_name(self._note_filename(new_name))
        return self._move_with_links(
            src_path,
            dst_path,
            expected_version=expected_version,
            update_links=update_links,
            dry_run=dry_run,
            exception_rules=exception_rules,
        )

    def _move_with_links(
        self,
        src_path: Path,
        dst_path: Path,
        *,
        expected_version: str | None,
        update_links: bool,
        dry_run: bool,
        exception_rules: list[ExceptionRule] | None,
    ) -> dict[str, Any]:
        src_rel = self.resolver.to_vault_relative(src_path)
        dst_rel = self.resolver.to_vault_relative(dst_path)
        rules: list[ExceptionRule] = exception_rules or []

        with self._locks.lock(src_rel, dst_rel):
            raw_src = self._adapter.read_note(src_rel)
            if not raw_src.exists:
                raise NoteNotFoundError("Note was not found.")
            self._check_version(src_rel, raw_src, expected_version)
            if src_rel.lower() != dst_rel.lower():
                raw_dst = self._adapter.read_note(dst_rel)
                if raw_dst.exists:
                    raise NoteAlreadyExistsError("Destination note already exists.")

            planned_edits: list[tuple[str, str, str, int]] = []
            skipped: list[dict[str, str]] = []
            ambiguous: list[dict[str, Any]] = []

            if update_links and src_rel != dst_rel:
                all_md = [p for p in self.list_files() if p.lower().endswith(".md")]
                old_stem_lower = Path(src_rel).stem.lower()
                stem_matches = [p for p in all_md if Path(p).stem.lower() == old_stem_lower]
                stem_ambiguous = len(stem_matches) > 1

                candidates = self._link_candidates(src_rel, all_md)
                for cand_rel in candidates:
                    raw = self._adapter.read_note(cand_rel)
                    if not raw.exists:
                        continue
                    matched_exception, reason = _note_matches_exception(cand_rel, raw.content, rules)
                    if matched_exception:
                        skipped.append({"path": cand_rel, "reason": reason})
                        continue
                    result = rewrite_links_in_text(
                        raw.content,
                        old_path=src_rel,
                        new_path=dst_rel,
                        source_path=cand_rel,
                        stem_ambiguous=stem_ambiguous,
                    )
                    if result.ambiguous_count > 0:
                        ambiguous.append({
                            "path": cand_rel,
                            "count": result.ambiguous_count,
                            "reason": f"old stem '{Path(src_rel).stem}' is shared by multiple notes",
                        })
                    if result.count > 0:
                        planned_edits.append((cand_rel, raw.content, result.content, result.count))

            links_updated = [{"path": p, "count": c} for p, _, _, c in planned_edits]
            if dry_run:
                return {
                    "from": src_rel,
                    "to": dst_rel,
                    "links_updated": links_updated,
                    "skipped": skipped,
                    "ambiguous": ambiguous,
                }

            # Apply link updates first; move the target note LAST so a failed write
            # leaves the original path intact after rollback.
            applied: list[tuple[str, str]] = []
            for cand_rel, orig_content, new_content, _ in planned_edits:
                try:
                    self._adapter.write_note(cand_rel, new_content)
                except Exception as exc:
                    self._rollback_edits(applied, exc, src_rel=src_rel, dst_rel=dst_rel)
                    raise
                applied.append((cand_rel, orig_content))

            try:
                self._adapter.move_note(src_rel, dst_rel)
            except Exception as exc:
                self._rollback_edits(applied, exc, src_rel=src_rel, dst_rel=dst_rel)
                raise

        self._invalidate_file_list()
        if self._uses_local_filesystem():
            self._index._remove_file(src_rel)
            self._index._add_file(dst_path)
            for cand_rel, _, _, _ in planned_edits:
                self._index._update_file(self.resolver.resolve_note_path(cand_rel))

        return {
            "from": src_rel,
            "to": dst_rel,
            "links_updated": links_updated,
            "skipped": skipped,
            "ambiguous": ambiguous,
        }

    def _link_candidates(self, src_rel: str, all_md: list[str]) -> list[str]:
        """Return sorted candidate note paths that may contain links to *src_rel*.

        Uses the BacklinkIndex when running on the local filesystem and ready;
        otherwise falls back to a bounded scan (e.g. REST adapter).
        """
        if self._uses_local_filesystem() and self._index.is_ready():
            return [p for p in self._index.find(src_rel) if p != src_rel]

        others = [p for p in all_md if p != src_rel]
        if len(others) > _MAX_LINK_SCAN_FILES:
            logger.warning(
                "BacklinkIndex unavailable for link-aware move/rename; scanning first %d of %d notes",
                _MAX_LINK_SCAN_FILES,
                len(others),
            )
            others = others[:_MAX_LINK_SCAN_FILES]
        return sorted(others)

    def _rollback_edits(
        self,
        applied: list[tuple[str, str]],
        original_exc: Exception,
        *,
        src_rel: str,
        dst_rel: str,
    ) -> None:
        if not applied:
            return
        failed_rollbacks: list[str] = []
        for path_rel, orig_content in reversed(applied):
            try:
                self._adapter.write_note(path_rel, orig_content)
            except Exception as rb_exc:  # noqa: BLE001
                logger.error("Rollback failed for %s: %s", path_rel, rb_exc)
                failed_rollbacks.append(path_rel)
        if failed_rollbacks:
            restored = [p for p, _ in applied if p not in failed_rollbacks]
            raise PartialOperationError(
                f"Failed moving '{src_rel}' to '{dst_rel}' ({original_exc}) and failed to roll back "
                f"link updates in {failed_rollbacks}. Restored: {restored}.",
                internal_detail=str(original_exc),
            ) from original_exc

    # ------------------------------------------------------------------ #
    # Discovery
    # ------------------------------------------------------------------ #

    def list_files(self) -> list[str]:
        """List all files in the vault (cached for _FILE_LIST_TTL seconds)."""
        now = time.monotonic()
        if self._file_list_cache is not None:
            files, ts = self._file_list_cache
            if now - ts < self._FILE_LIST_TTL:
                return files
        files = self._adapter.list_files()
        self._file_list_cache = (files, now)
        return files

    def list_folders(self) -> list[str]:
        """List all folders in the vault."""
        return self._adapter.list_folders()

    def search_notes(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        """Search markdown notes using the FTS5 index (when ready) or adapter fallback."""
        if self._search_index is not None and self._search_index.is_ready():
            raw_results = self._search_index.search(query, limit)
        else:
            raw_results = self._adapter.search_notes(query, limit)
        return [
            {"path": r.path, "score": r.score, "preview": r.preview}
            for r in raw_results
        ]

    def search_index_status(self) -> dict[str, Any]:
        """Return search backend status for ``vault_status``."""
        if self._search_index is not None:
            return self._search_index.status()
        backend = "rest" if not self._uses_local_filesystem() else "fuzzy"
        return {
            "backend": backend,
            "ready": False,
            "note_count": None,
            "last_updated": None,
        }

    # ------------------------------------------------------------------ #
    # Frontmatter properties & tags (Prompt 07)
    # ------------------------------------------------------------------ #

    def get_properties(self, path: str) -> dict[str, Any]:
        """Return YAML frontmatter properties and version token for a note."""
        note_path = self.resolver.resolve_note_path(path)
        vault_rel = self.resolver.to_vault_relative(note_path)
        raw = self._adapter.read_note(vault_rel)
        if not raw.exists:
            raise NoteNotFoundError("Note was not found.")
        _, props = parse_frontmatter_dict(raw.content)
        return {
            "path": vault_rel,
            "properties": props,
            "version": raw.version or content_version(raw.content),
        }

    def set_properties(
        self,
        path: str,
        properties: dict[str, Any],
        *,
        merge: bool = True,
        expected_version: str | None = None,
    ) -> dict[str, Any]:
        """Set YAML frontmatter properties surgically (preserving comments/order)."""
        note_path = self.resolver.resolve_note_path(path)
        vault_rel = self.resolver.to_vault_relative(note_path)
        with self._locks.lock(vault_rel):
            raw = self._adapter.read_note(vault_rel)
            if not raw.exists:
                raise NoteNotFoundError("Note was not found.")
            self._check_version(vault_rel, raw, expected_version)
            new_content, final_props, reformatted = set_properties_in_text(
                raw.content,
                properties,
                merge=merge,
            )
            self._adapter.write_note(vault_rel, new_content)
            version = self._current_version(note_path, new_content)
        if self._uses_local_filesystem():
            self._index._update_file(note_path)
        return {
            "path": vault_rel,
            "properties": final_props,
            "reformatted": reformatted,
            "version": version,
        }

    def delete_properties(
        self,
        path: str,
        keys: list[str],
        *,
        expected_version: str | None = None,
    ) -> dict[str, Any]:
        """Remove top-level YAML frontmatter keys surgically."""
        note_path = self.resolver.resolve_note_path(path)
        vault_rel = self.resolver.to_vault_relative(note_path)
        with self._locks.lock(vault_rel):
            raw = self._adapter.read_note(vault_rel)
            if not raw.exists:
                raise NoteNotFoundError("Note was not found.")
            self._check_version(vault_rel, raw, expected_version)
            new_content, removed, remaining = delete_properties_in_text(raw.content, keys)
            if removed:
                self._adapter.write_note(vault_rel, new_content)
                if self._uses_local_filesystem():
                    self._index._update_file(note_path)
            version = self._current_version(note_path, new_content)
        return {
            "path": vault_rel,
            "removed": removed,
            "properties": remaining,
            "reformatted": False,
            "version": version,
        }

    def list_tags(self, min_count: int = 1, nested: bool = True) -> list[dict[str, Any]]:
        """List tags across the vault with note counts (case-insensitive)."""
        counts: dict[str, int] = {}
        canonical: dict[str, str] = {}
        for file_path in self.list_files():
            if not file_path.lower().endswith(".md"):
                continue
            raw = self._adapter.read_note(file_path)
            if not raw.exists:
                continue
            try:
                fm_tags, inline_tags = extract_all_tags(raw.content)
            except VaultOperationError:
                continue
            seen_in_note: set[str] = set()
            for tag in fm_tags + inline_tags:
                parts = tag.split("/")
                candidates = [tag]
                if nested and len(parts) > 1:
                    candidates = ["/".join(parts[:i]) for i in range(1, len(parts) + 1)]
                for cand in candidates:
                    key = cand.lower()
                    if key in seen_in_note:
                        continue
                    seen_in_note.add(key)
                    canonical.setdefault(key, cand)
                    counts[key] = counts.get(key, 0) + 1
        items = [
            {"tag": canonical[k], "count": c}
            for k, c in counts.items()
            if c >= max(1, min_count)
        ]
        return sorted(items, key=lambda x: (-int(str(x["count"])), str(x["tag"]).lower()))

    def find_notes_by_tag(self, tag: str, include_nested: bool = True) -> list[str]:
        """Return sorted vault paths containing *tag* (case-insensitive)."""
        target = validate_tag(tag)
        hits: list[str] = []
        for file_path in self.list_files():
            if not file_path.lower().endswith(".md"):
                continue
            raw = self._adapter.read_note(file_path)
            if not raw.exists:
                continue
            try:
                fm_tags, inline_tags = extract_all_tags(raw.content)
            except VaultOperationError:
                continue
            if any(tag_matches(t, target, include_nested=include_nested) for t in fm_tags + inline_tags):
                hits.append(file_path)
        return sorted(hits)

    def add_tags(
        self,
        path: str,
        tags: list[str],
        *,
        expected_version: str | None = None,
    ) -> dict[str, Any]:
        """Add validated tags to a note's frontmatter ``tags`` list (deduped, case-insensitive)."""
        validated = [validate_tag(t) for t in tags]
        note_path = self.resolver.resolve_note_path(path)
        vault_rel = self.resolver.to_vault_relative(note_path)
        with self._locks.lock(vault_rel):
            raw = self._adapter.read_note(vault_rel)
            if not raw.exists:
                raise NoteNotFoundError("Note was not found.")
            self._check_version(vault_rel, raw, expected_version)
            _, meta = parse_frontmatter_dict(raw.content)
            current = coerce_tags_list(meta.get("tags"))
            existing_lower = {t.lower() for t in current}
            added: list[str] = []
            for t in validated:
                if t.lower() not in existing_lower:
                    current.append(t)
                    existing_lower.add(t.lower())
                    added.append(t)
            new_content = raw.content
            if added:
                new_content, _, _ = set_properties_in_text(raw.content, {"tags": current}, merge=True)
                self._adapter.write_note(vault_rel, new_content)
                if self._uses_local_filesystem():
                    self._index._update_file(note_path)
            version = self._current_version(note_path, new_content)
        return {"path": vault_rel, "tags": current, "added": added, "version": version}

    def remove_tags(
        self,
        path: str,
        tags: list[str],
        *,
        expected_version: str | None = None,
    ) -> dict[str, Any]:
        """Remove tags from a note's frontmatter ``tags`` list (case-insensitive)."""
        targets = {validate_tag(t).lower() for t in tags}
        note_path = self.resolver.resolve_note_path(path)
        vault_rel = self.resolver.to_vault_relative(note_path)
        with self._locks.lock(vault_rel):
            raw = self._adapter.read_note(vault_rel)
            if not raw.exists:
                raise NoteNotFoundError("Note was not found.")
            self._check_version(vault_rel, raw, expected_version)
            _, meta = parse_frontmatter_dict(raw.content)
            current = coerce_tags_list(meta.get("tags"))
            kept = [t for t in current if t.lower() not in targets]
            removed = [t for t in current if t.lower() in targets]
            new_content = raw.content
            if removed:
                new_content, _, _ = set_properties_in_text(raw.content, {"tags": kept}, merge=True)
                self._adapter.write_note(vault_rel, new_content)
                if self._uses_local_filesystem():
                    self._index._update_file(note_path)
            version = self._current_version(note_path, new_content)
        return {"path": vault_rel, "tags": kept, "removed": removed, "version": version}

    def rename_tag(
        self,
        old: str,
        new: str,
        *,
        dry_run: bool = True,
        exception_rules: list[ExceptionRule] | None = None,
    ) -> dict[str, Any]:
        """Rename a tag (and nested children) across the vault. ``dry_run=True`` by default."""
        old_norm = validate_tag(old)
        new_norm = validate_tag(new)
        rules: list[ExceptionRule] = exception_rules or []
        updated: list[dict[str, Any]] = []
        skipped: list[dict[str, str]] = []

        for file_path in self.list_files():
            if not file_path.lower().endswith(".md"):
                continue
            raw = self._adapter.read_note(file_path)
            if not raw.exists:
                continue
            matched, reason = _note_matches_exception(file_path, raw.content, rules)
            if matched:
                skipped.append({"path": file_path, "reason": reason})
                continue
            try:
                new_content, fm_count, inline_count = rename_tag_in_text(
                    raw.content,
                    old_norm,
                    new_norm,
                )
            except VaultOperationError as exc:
                skipped.append({"path": file_path, "reason": str(exc)})
                continue
            if fm_count + inline_count == 0:
                continue
            if not dry_run:
                note_path = self.resolver.resolve_note_path(file_path)
                with self._locks.lock(file_path):
                    self._adapter.write_note(file_path, new_content)
                if self._uses_local_filesystem():
                    self._index._update_file(note_path)
            updated.append({
                "path": file_path,
                "frontmatter_count": fm_count,
                "inline_count": inline_count,
            })

        return {
            "dry_run": dry_run,
            "old": old_norm,
            "new": new_norm,
            "updated": updated,
            "skipped": skipped,
        }

    # ------------------------------------------------------------------ #
    # Daily and periodic notes
    # ------------------------------------------------------------------ #

    def daily_note_get(self, date: str | None = None) -> dict[str, Any]:
        """Return today's (or ISO *date*'s) daily note using the vault's config."""
        return self.periodic_note_get("daily", date=date)

    def daily_note_create(self, date: str | None = None) -> dict[str, Any]:
        """Idempotently create today's (or ISO *date*'s) daily note."""
        return self.periodic_note_create("daily", date=date)

    def daily_note_append(
        self,
        content: str,
        date: str | None = None,
        section: str | None = None,
        *,
        expected_version: str | None = None,
    ) -> dict[str, Any]:
        """Append *content* to a daily note (optionally under heading *section*)."""
        return self.periodic_note_append(
            "daily",
            content,
            date=date,
            section=section,
            expected_version=expected_version,
        )

    def periodic_note_get(self, period: str, date: str | None = None) -> dict[str, Any]:
        """Return the ``daily``/``weekly``/``monthly`` note for ISO *date* (default: today, local TZ)."""
        kind = normalize_period(period)
        target_date = parse_iso_date(date)
        cfg = load_periodic_config(self._vault_path, kind)
        rel = periodic_note_relpath(cfg, target_date)
        note_path = self.resolver.resolve_note_path(rel)
        vault_rel = self.resolver.to_vault_relative(note_path)
        raw = self._adapter.read_note(vault_rel)
        if not raw.exists:
            raise NoteNotFoundError(
                f"{kind.capitalize()} note '{vault_rel}' does not exist yet."
            )
        version = raw.version or content_version(raw.content)
        payload = self._note_payload(vault_rel, raw.content, version=version)
        payload["period"] = kind
        payload["date"] = target_date.isoformat()
        payload["config_source"] = cfg.source
        return payload

    def periodic_note_create(self, period: str, date: str | None = None) -> dict[str, Any]:
        """Idempotently create the periodic note for ISO *date*; returns existing note if present."""
        kind = normalize_period(period)
        target_date = parse_iso_date(date)
        cfg = load_periodic_config(self._vault_path, kind)
        rel = periodic_note_relpath(cfg, target_date)
        note_path = self.resolver.resolve_note_path(rel)
        vault_rel = self.resolver.to_vault_relative(note_path)
        title = note_path.stem
        with self._locks.lock(vault_rel):
            existing = self._adapter.read_note(vault_rel)
            if existing.exists:
                version = existing.version or content_version(existing.content)
                payload = self._note_payload(vault_rel, existing.content, version=version)
                payload["created"] = False
                payload["period"] = kind
                payload["date"] = target_date.isoformat()
                payload["config_source"] = cfg.source
                return payload
            rendered, templater_applied = self._render_periodic_template(
                cfg.template,
                target_date=target_date,
                title=title,
            )
            self._adapter.write_note(vault_rel, rendered)
            version = self._current_version(note_path, rendered)
        self._invalidate_file_list()
        self._index._add_file(note_path)
        payload = self._note_payload(vault_rel, rendered, version=version)
        payload["created"] = True
        payload["period"] = kind
        payload["date"] = target_date.isoformat()
        payload["config_source"] = cfg.source
        if templater_applied:
            payload["templater_applied"] = True
        return payload

    def periodic_note_append(
        self,
        period: str,
        content: str,
        date: str | None = None,
        section: str | None = None,
        *,
        expected_version: str | None = None,
    ) -> dict[str, Any]:
        """Append *content* to a periodic note (creating it if missing) and optional heading *section*."""
        kind = normalize_period(period)
        target_date = parse_iso_date(date)
        cfg = load_periodic_config(self._vault_path, kind)
        rel = periodic_note_relpath(cfg, target_date)
        note_path = self.resolver.resolve_note_path(rel)
        vault_rel = self.resolver.to_vault_relative(note_path)
        title = note_path.stem
        created = False
        templater_applied = False
        with self._locks.lock(vault_rel):
            raw = self._adapter.read_note(vault_rel)
            if raw.exists:
                self._check_version(vault_rel, raw, expected_version)
                base_content = raw.content
            else:
                if expected_version is not None:
                    raise ConflictError(
                        vault_rel,
                        expected_version=expected_version,
                        actual_version=None,
                    )
                base_content, templater_applied = self._render_periodic_template(
                    cfg.template,
                    target_date=target_date,
                    title=title,
                )
                created = True
            new_content = append_to_section(base_content, content, section=section)
            self._adapter.write_note(vault_rel, new_content)
            version = self._current_version(note_path, new_content)
        if created:
            self._invalidate_file_list()
            self._index._add_file(note_path)
        else:
            self._index._update_file(note_path)
        payload = self._note_payload(vault_rel, new_content, version=version)
        payload["created"] = created
        payload["period"] = kind
        payload["date"] = target_date.isoformat()
        payload["section"] = section
        payload["config_source"] = cfg.source
        if templater_applied:
            payload["templater_applied"] = True
        return payload

    def _render_periodic_template(
        self,
        template_path: str | None,
        *,
        target_date: Any,
        title: str,
    ) -> tuple[str, bool]:
        if not template_path:
            return f"# {title}\n", False
        tpl_note_path = self.resolver.resolve_note_path(template_path)
        tpl_rel = self.resolver.to_vault_relative(tpl_note_path)
        raw = self._adapter.read_note(tpl_rel)
        if not raw.exists:
            raise VaultOperationError(
                f"Configured periodic note template '{tpl_rel}' was not found."
            )
        rendered = expand_core_placeholders(
            raw.content,
            target_date=target_date,
            title=title,
        )
        templater_applied = False
        if has_templater_syntax(rendered):
            from obsidian_mcp.plugins.templater import TemplaterService

            rendered = TemplaterService(self).render_string(rendered, title=title)
            templater_applied = True
        return rendered, templater_applied

    # ------------------------------------------------------------------ #
    # Attachments
    # ------------------------------------------------------------------ #

    def list_attachments(self, folder: str | None = None, ext: str | None = None) -> list[str]:
        """List non-``.md`` attachments (excluding ``.obsidian``, ``.trash``, and temp files)."""
        if folder is not None and folder.strip():
            # Validate folder path safety before delegating to adapter.
            resolved_dir = self.resolver.resolve_relative_path(folder)
            folder = self.resolver.to_vault_relative(resolved_dir)
        return self._adapter.list_attachments(folder=folder, ext=ext)

    def read_attachment(self, path: str) -> dict[str, Any]:
        """Read attachment metadata, plus raw bytes when it is a common image within the byte cap."""
        file_path = self.resolver.resolve_file_path(path)
        vault_rel = self.resolver.to_vault_relative(file_path)
        data = self._adapter.read_bytes(vault_rel)
        if data is None:
            raise NoteNotFoundError(f"Attachment '{vault_rel}' was not found.")
        ext = file_path.suffix.lower()
        mime_type = guess_mime_type(vault_rel)
        size_bytes = len(data)
        is_image = ext in IMAGE_MIME_TYPES
        include_content = is_image and size_bytes <= self._attachment_max_bytes
        payload: dict[str, Any] = {
            "path": vault_rel,
            "mime_type": mime_type,
            "size_bytes": size_bytes,
            "is_image": is_image,
            "content_included": include_content,
        }
        if include_content:
            payload["format"] = "jpeg" if ext == ".jpg" else ext.lstrip(".")
            payload["data"] = data
        elif is_image:
            payload["reason"] = (
                f"Image size ({size_bytes} bytes) exceeds max limit "
                f"({self._attachment_max_bytes} bytes); returning metadata only."
            )
        return payload

    def save_attachment(
        self,
        path: str,
        data_base64: str,
        *,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        """Decode and atomically save a base64 attachment within size and extension rules."""
        cleaned = path.strip().replace("\\", "/")
        if not cleaned:
            raise VaultPathError("Attachment path must not be empty.")
        # Validate raw input before prepending default attachmentFolderPath so traversal
        # and absolute paths are always rejected identically.
        self.resolver.resolve_file_path(cleaned)
        if "/" not in cleaned:
            default_folder = load_attachment_folder(self._vault_path)
            if default_folder:
                cleaned = f"{default_folder}/{cleaned}"

        file_path = self.resolver.resolve_file_path(cleaned)
        vault_rel = self.resolver.to_vault_relative(file_path)
        validate_attachment_extension(vault_rel, self._attachment_allowed_extensions)

        b64_payload = data_base64.strip()
        if b64_payload.startswith("data:") and "," in b64_payload:
            b64_payload = b64_payload.split(",", 1)[1].strip()
        try:
            raw_bytes = base64.b64decode(b64_payload, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise VaultOperationError(
                f"Invalid base64 attachment payload: {exc}"
            ) from exc

        if len(raw_bytes) > self._attachment_max_bytes:
            raise VaultOperationError(
                f"Attachment size ({len(raw_bytes)} bytes) exceeds maximum allowed "
                f"size ({self._attachment_max_bytes} bytes)."
            )

        with self._locks.lock(vault_rel):
            existing = self._adapter.read_bytes(vault_rel)
            if existing is not None and not overwrite:
                raise NoteAlreadyExistsError(
                    f"Attachment '{vault_rel}' already exists. Pass overwrite=True to replace it."
                )
            self._adapter.write_bytes(vault_rel, raw_bytes)
        self._invalidate_file_list()
        return {
            "path": vault_rel,
            "mime_type": guess_mime_type(vault_rel),
            "size_bytes": len(raw_bytes),
            "overwritten": existing is not None,
        }

    def find_orphan_attachments(self) -> list[str]:
        """Return sorted non-``.md`` attachments not embedded/linked in any Markdown note."""
        attachments = self._adapter.list_attachments()
        if not attachments:
            return []
        note_contents: list[str] = []
        for file_path in self.list_files():
            if not file_path.lower().endswith(".md"):
                continue
            raw = self._adapter.read_note(file_path)
            if raw.exists:
                note_contents.append(raw.content)
        return compute_orphan_attachments(attachments, note_contents)

    def find_backlinks(self, target_path: str) -> list[str]:
        """Return sorted paths that link to *target_path*.

        Uses the BacklinkIndex for O(1) lookup when the index is ready.
        Falls back to a linear scan only if called before start() (e.g.
        in tests that don't call the full lifecycle).
        """
        if self._index.is_ready():
            return self._index.find(target_path)

        # Fallback: linear scan (should not happen in production)
        logger.warning("find_backlinks called before index is ready — falling back to linear scan")
        return self._find_backlinks_linear(target_path)

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #

    def _backup_note(self, vault_rel: str, content: str, backup_root: Path) -> None:
        """Write *content* to backup_root / vault_rel atomically."""
        dest = backup_root / vault_rel
        atomic_write_text(dest, content, encoding="utf-8", newline_policy="preserve")
        logger.debug("Backed up note: %s → %s", vault_rel, dest)

    def _check_version(
        self,
        vault_rel: str,
        raw: RawNote,
        expected_version: str | None,
    ) -> None:
        if expected_version is None:
            return
        actual = raw.version or content_version(raw.content)
        if actual != expected_version:
            raise ConflictError(
                vault_rel,
                expected_version=expected_version,
                actual_version=actual,
            )

    def _uses_local_filesystem(self) -> bool:
        adapter = self._adapter
        if isinstance(adapter, FilesystemAdapter):
            return True
        backend = getattr(adapter, "_backend", None)
        return isinstance(backend, FilesystemAdapter)

    def _current_version(self, note_path: Path, content: str) -> str:
        if self._uses_local_filesystem():
            ver = file_version(note_path)
            if ver is not None:
                return ver
        return content_version(content)

    def _find_backlinks_linear(self, target_path: str) -> list[str]:
        """O(N) fallback used only before the index is built."""
        target = self.resolver.resolve_note_path(target_path)
        target_stem = target.stem.lower()
        vault_rel_target = self.resolver.to_vault_relative(target)
        backlinks: list[str] = []
        for file_path in self.list_files():
            if not file_path.endswith(".md"):
                continue
            raw = self._adapter.read_note(file_path)
            if not raw.exists or raw.path == vault_rel_target:
                continue
            for m in _WIKILINK_RE.finditer(raw.content):
                if Path(m.group(1).strip()).stem.lower() == target_stem:
                    backlinks.append(file_path)
                    break
        return sorted(backlinks)

    def _note_payload(
        self,
        vault_rel: str,
        content: str,
        *,
        version: str | None = None,
    ) -> dict[str, Any]:
        metadata = extract_note_metadata(vault_rel, content)
        return {
            "path": vault_rel,
            "content": content,
            "version": version if version is not None else content_version(content),
            "metadata": metadata.to_dict(),
        }

    def _invalidate_file_list(self) -> None:
        self._file_list_cache = None

    @staticmethod
    def _note_filename(name: str) -> str:
        stripped = name.strip()
        return stripped if stripped.endswith(".md") else f"{stripped}.md"
