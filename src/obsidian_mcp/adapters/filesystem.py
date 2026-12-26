"""Filesystem adapter – direct pathlib access to vault .md files.

Replicates the raw I/O that ``VaultService`` previously did inline,
using the project's own ``VaultPathResolver`` and error types so
behaviour is identical to the original code.

PERF FIXES (2026-06):
- list_files / list_folders now skip .git, .obsidian internals, and
  any directory starting with '.' plus the copilot/ folder.
- search_notes scores path+content but skips excluded dirs.
- Added _EXCLUDED_DIRS constant for easy tuning.
"""

from __future__ import annotations

import logging
from pathlib import Path
from shutil import move

from rapidfuzz import fuzz

from obsidian_mcp.errors import NoteAlreadyExistsError, NoteNotFoundError
from obsidian_mcp.vault.atomic_io import (
    atomic_write_bytes,
    atomic_write_text,
    content_version,
    decode_universal_newlines,
    is_temp_file,
)
from obsidian_mcp.vault.paths import VaultPathResolver

from .base import ObsidianAdapter, RawNote, RawSearchResult

logger = logging.getLogger("obsidian_mcp.adapters.filesystem")

# Directories (by name) to skip during any recursive scan.
_EXCLUDED_DIR_NAMES: frozenset[str] = frozenset({
    ".git",
    ".obsidian",   # Obsidian config; not user notes
    "copilot",     # GitHub Copilot cache
    ".trash",      # Obsidian trash
    "node_modules",
})


def _is_excluded(path: Path, vault_root: Path) -> bool:
    """Return True if *path* is inside (or is) an excluded directory or is an atomic temp file."""
    if is_temp_file(path):
        return True
    try:
        rel = path.relative_to(vault_root)
    except ValueError:
        return False
    # Check every path component against the excluded set.
    return any(part in _EXCLUDED_DIR_NAMES or part.startswith(".") for part in rel.parts[:-1])


class FilesystemAdapter(ObsidianAdapter):
    """Read/write vault notes directly from disk via pathlib."""

    def __init__(self, vault_path: Path) -> None:
        self.resolver = VaultPathResolver(vault_path)
        self._vault = vault_path.resolve()
        logger.info("FilesystemAdapter active → %s", self._vault)

    # ------------------------------------------------------------------ #
    # Note CRUD
    # ------------------------------------------------------------------ #

    def read_note(self, path: str) -> RawNote:
        note_path = self.resolver.resolve_note_path(path)
        if not note_path.exists() or not note_path.is_file():
            return RawNote(
                path=self.resolver.to_vault_relative(note_path),
                content="",
                exists=False,
            )
        raw_bytes = note_path.read_bytes()
        content = decode_universal_newlines(raw_bytes, encoding="utf-8")
        return RawNote(
            path=self.resolver.to_vault_relative(note_path),
            content=content,
            version=content_version(raw_bytes),
        )

    def write_note(self, path: str, content: str) -> None:
        note_path = self.resolver.resolve_note_path(path)
        atomic_write_text(note_path, content, encoding="utf-8", newline_policy="preserve")
        logger.debug("Wrote note: %s", path)

    def append_note(self, path: str, content: str) -> None:
        note_path = self.resolver.resolve_note_path(path)
        self._require_exists(note_path)
        current = decode_universal_newlines(note_path.read_bytes(), encoding="utf-8")
        separator = "" if current.endswith("\n") or not current else "\n"
        atomic_write_text(
            note_path,
            current + separator + content,
            encoding="utf-8",
            newline_policy="preserve",
        )

    def delete_note(self, path: str) -> None:
        note_path = self.resolver.resolve_note_path(path)
        self._require_exists(note_path)
        note_path.unlink()
        logger.debug("Deleted note: %s", path)

    def move_note(self, source: str, destination: str) -> None:
        src = self.resolver.resolve_note_path(source)
        dst = self.resolver.resolve_note_path(destination)
        self._require_exists(src)
        if dst.exists():
            raise NoteAlreadyExistsError("Destination note already exists.")
        dst.parent.mkdir(parents=True, exist_ok=True)
        move(str(src), str(dst))
        logger.debug("Moved note: %s → %s", source, destination)

    # ------------------------------------------------------------------ #
    # Discovery
    # ------------------------------------------------------------------ #

    def list_files(self) -> list[str]:
        return sorted(
            self.resolver.to_vault_relative(p)
            for p in self._vault.rglob("*")
            if p.is_file() and not _is_excluded(p, self._vault)
        )

    def list_folders(self) -> list[str]:
        return sorted(
            self.resolver.to_vault_relative(p)
            for p in self._vault.rglob("*")
            if p.is_dir() and not _is_excluded(p, self._vault)
            # Also skip the excluded dirs themselves
            and p.name not in _EXCLUDED_DIR_NAMES
            and not p.name.startswith(".")
        )

    def search_notes(self, query: str, limit: int = 10) -> list[RawSearchResult]:
        normalized = query.strip()
        if not normalized:
            return []
        results: list[RawSearchResult] = []
        for note_path in self._vault.rglob("*.md"):
            if not note_path.is_file():
                continue
            if _is_excluded(note_path, self._vault):
                continue
            try:
                content = note_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            score = fuzz.partial_ratio(normalized.lower(), content.lower())
            if score <= 0:
                continue
            results.append(RawSearchResult(
                path=self.resolver.to_vault_relative(note_path),
                score=round(float(score), 2),
                preview=self._preview(content, normalized),
            ))
        return sorted(results, key=lambda r: (-r.score, r.path))[:limit]

    # ------------------------------------------------------------------ #
    # Binary / attachments
    # ------------------------------------------------------------------ #

    def read_bytes(self, path: str) -> bytes | None:
        file_path = self.resolver.resolve_file_path(path)
        if not file_path.exists() or not file_path.is_file():
            return None
        return file_path.read_bytes()

    def write_bytes(self, path: str, data: bytes) -> None:
        file_path = self.resolver.resolve_file_path(path)
        atomic_write_bytes(file_path, data)
        logger.debug("Wrote binary file: %s (%d bytes)", path, len(data))

    def list_attachments(self, folder: str | None = None, ext: str | None = None) -> list[str]:
        if folder is not None and folder.strip():
            root = self.resolver.resolve_relative_path(folder)
            if not root.exists() or not root.is_dir():
                return []
        else:
            root = self._vault

        wanted_ext: str | None = None
        if ext is not None and ext.strip():
            e = ext.strip().lower()
            wanted_ext = e if e.startswith(".") else f".{e}"

        results: list[str] = []
        for p in root.rglob("*"):
            if not p.is_file() or _is_excluded(p, self._vault):
                continue
            if p.suffix.lower() == ".md":
                continue
            if wanted_ext is not None and p.suffix.lower() != wanted_ext:
                continue
            results.append(self.resolver.to_vault_relative(p))
        return sorted(results)

    # ------------------------------------------------------------------ #
    # Health
    # ------------------------------------------------------------------ #

    def health_check(self) -> bool:
        return self._vault.exists() and self._vault.is_dir()

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #

    @staticmethod
    def _require_exists(note_path: Path) -> None:
        if not note_path.exists() or not note_path.is_file():
            raise NoteNotFoundError("Note was not found.")

    @staticmethod
    def _preview(content: str, query: str) -> str:
        lower = content.lower()
        idx = lower.find(query.lower())
        if idx == -1:
            return content[:120]
        start = max(idx - 40, 0)
        end = min(idx + len(query) + 80, len(content))
        return content[start:end]
