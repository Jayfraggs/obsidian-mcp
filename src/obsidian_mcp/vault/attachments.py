"""Attachment helpers: config reader, extension allowlist, MIME mapping, and orphan detection."""

from __future__ import annotations

import json
import logging
import mimetypes
import posixpath
import re
from pathlib import Path
from urllib.parse import unquote

from obsidian_mcp.errors import VaultOperationError
from obsidian_mcp.vault.links import _split_protected_segments

logger = logging.getLogger("obsidian_mcp.vault.attachments")

DEFAULT_ATTACHMENT_MAX_BYTES = 5 * 1024 * 1024  # 5 MiB conservative default

# Safe default allowlist: common media, documents, data, and archives.
# Executables and active scripts (.exe, .sh, .bat, .ps1, .py, .js, .html, .svg, etc.)
# are excluded by default; override via OBSIDIAN_MCP_ATTACHMENT_ALLOWED_EXTENSIONS.
DEFAULT_ALLOWED_ATTACHMENT_EXTENSIONS: frozenset[str] = frozenset({
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".bmp",
    ".ico",
    ".tif",
    ".tiff",
    ".avif",
    ".pdf",
    ".txt",
    ".csv",
    ".json",
    ".canvas",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".odt",
    ".mp3",
    ".wav",
    ".m4a",
    ".ogg",
    ".flac",
    ".mp4",
    ".mov",
    ".webm",
    ".mkv",
    ".zip",
})

# Common image types returned directly as MCP ImageContent (up to max_bytes).
IMAGE_MIME_TYPES: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}

_WIKILINK_RE = re.compile(r"\[\[([^\]\r\n]+)\]\]")
_MDLINK_RE = re.compile(r"\[([^\[\]\r\n]*)\]\((<[^>\r\n]+>|[^)\r\n]+)\)")
_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:")


def parse_allowed_extensions(raw: str | None) -> frozenset[str]:
    """Parse a comma-separated extension allowlist, or return the safe default when empty."""
    if raw is None or not raw.strip():
        return DEFAULT_ALLOWED_ATTACHMENT_EXTENSIONS
    parsed: set[str] = set()
    for chunk in raw.split(","):
        ext = chunk.strip().lower()
        if not ext:
            continue
        if not ext.startswith("."):
            ext = f".{ext}"
        parsed.add(ext)
    return frozenset(parsed) if parsed else DEFAULT_ALLOWED_ATTACHMENT_EXTENSIONS


def validate_attachment_extension(path: str, allowed_extensions: frozenset[str]) -> str:
    """Validate that *path*'s extension is in *allowed_extensions* and return it lowercased."""
    ext = Path(path).suffix.lower()
    if not ext or ext not in allowed_extensions:
        raise VaultOperationError(
            f"Attachment extension {ext or '(none)'!r} is not allowed. "
            f"Allowed extensions: {', '.join(sorted(allowed_extensions))}."
        )
    return ext


def guess_mime_type(path: str) -> str:
    """Return a MIME type for *path*, falling back to ``application/octet-stream``."""
    ext = Path(path).suffix.lower()
    if ext in IMAGE_MIME_TYPES:
        return IMAGE_MIME_TYPES[ext]
    if ext == ".canvas":
        return "application/json"
    guessed, _ = mimetypes.guess_type(path)
    return guessed or "application/octet-stream"


def load_attachment_folder(vault_path: Path) -> str:
    """Read ``attachmentFolderPath`` from ``.obsidian/app.json`` (read-only).

    Returns a normalized vault-relative POSIX folder string, or ``""`` for
    vault root (including when missing, invalid, ``"/"``, or ``"./"``).
    """
    app_json = vault_path / ".obsidian" / "app.json"
    if not app_json.exists() or not app_json.is_file():
        return ""
    try:
        data = json.loads(app_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        logger.warning("Ignoring unreadable/invalid %s: %s", app_json, exc)
        return ""
    if not isinstance(data, dict):
        return ""
    raw = data.get("attachmentFolderPath")
    if not isinstance(raw, str):
        return ""
    cleaned = raw.strip().replace("\\", "/")
    if cleaned in ("", "/", ".", "./"):
        return ""
    if cleaned.startswith("./"):
        # Relative-to-current-note subfolder like "./assets" has no note context at vault level;
        # strip leading "./" only when callers want a concrete folder? Fall back to root safely.
        return ""
    return cleaned.strip("/")


def extract_embedded_targets(content: str) -> set[str]:
    """Extract normalized non-empty link/embed target paths (lowercased) from Markdown *content*.

    Skips fenced code blocks, inline code spans, and ``%%...%%`` Obsidian comments.
    Parses ``![[x]]``, ``[[x.ext]]`` (any wikilink with a file extension),
    ``![alt](x)``, and ``[text](x)`` for local non-scheme paths.
    """
    targets: set[str] = set()
    for is_code, segment in _split_protected_segments(content):
        if is_code:
            continue
        for match in _WIKILINK_RE.finditer(segment):
            start = match.start()
            is_embed = start > 0 and segment[start - 1] == "!"
            inner = match.group(1)
            target = inner.split("|", 1)[0].split("#", 1)[0].strip()
            target = target.rstrip("\\").replace("\\", "/").lstrip("/")
            if not target:
                continue
            if is_embed or posixpath.splitext(target)[1]:
                norm = posixpath.normpath(target).lstrip("/")
                if norm and norm != ".":
                    targets.add(norm.lower())
        for match in _MDLINK_RE.finditer(segment):
            raw_dest = match.group(2)
            dest = raw_dest[1:-1] if raw_dest.startswith("<") and raw_dest.endswith(">") else raw_dest
            dest = dest.strip()
            if not raw_dest.startswith("<"):
                ws = re.search(r"\s+[\"'(]", dest)
                if ws:
                    dest = dest[: ws.start()]
            if not dest or dest.startswith("#") or _SCHEME_RE.match(dest):
                continue
            path_part = unquote(dest.split("#", 1)[0].split("?", 1)[0]).replace("\\", "/")
            if not path_part:
                continue
            norm = posixpath.normpath(path_part).lstrip("/")
            while norm.startswith("../"):
                norm = norm[3:]
            if norm and norm != ".":
                targets.add(norm.lower())
    return targets


def find_orphan_attachments(
    attachments: list[str],
    note_contents: list[str],
) -> list[str]:
    """Return sorted attachment paths not referenced by any note in *note_contents*."""
    referenced_paths: set[str] = set()
    referenced_basenames: set[str] = set()
    for content in note_contents:
        for target in extract_embedded_targets(content):
            referenced_paths.add(target)
            referenced_basenames.add(posixpath.basename(target))

    orphans: list[str] = []
    for att in attachments:
        norm = att.replace("\\", "/").lstrip("/").lower()
        base = posixpath.basename(norm)
        if norm in referenced_paths or base in referenced_basenames:
            continue
        orphans.append(att)
    return sorted(orphans)
