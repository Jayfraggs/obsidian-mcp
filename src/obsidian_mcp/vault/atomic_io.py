"""Atomic file writes, line-ending preservation, version tokens, and per-path locking."""

from __future__ import annotations

import hashlib
import logging
import os
import stat
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from obsidian_mcp.errors import VaultOperationError

logger = logging.getLogger("obsidian_mcp.vault.atomic_io")

TEMP_PREFIX = ".obsidian-mcp-tmp-"
TEMP_SUFFIX = ".tmp"

NewlinePolicy = Literal["preserve", "lf", "crlf", "raw"]


def is_temp_file(path: Path | str) -> bool:
    """Return True if *path* is a hidden temporary file created by ``atomic_write_text``."""
    name = path.name if isinstance(path, Path) else Path(path).name
    return name.startswith(TEMP_PREFIX) and name.endswith(TEMP_SUFFIX)


def detect_line_ending(path: Path) -> Literal["\r\n", "\n"]:
    """Detect whether an existing file predominantly uses CRLF or LF line endings.

    Returns ``"\\n"`` for new files or files without line endings.
    """
    if not path.exists() or not path.is_file():
        return "\n"
    try:
        data = path.read_bytes()
    except OSError:
        return "\n"
    crlf = data.count(b"\r\n")
    lf = data.count(b"\n") - crlf
    if crlf > 0 and crlf >= lf:
        return "\r\n"
    return "\n"


def normalize_newlines(content: str, eol: str) -> str:
    """Normalize all line endings in *content* to *eol*."""
    lf_text = content.replace("\r\n", "\n").replace("\r", "\n")
    if eol == "\n":
        return lf_text
    return lf_text.replace("\n", eol)


def decode_universal_newlines(data: bytes, encoding: str = "utf-8") -> str:
    """Decode *data* and convert CRLF/CR to LF (matching ``Path.read_text`` semantics)."""
    return data.decode(encoding).replace("\r\n", "\n").replace("\r", "\n")


def content_version(data: bytes | str, encoding: str = "utf-8") -> str:
    """Return a stable content-addressed version token (``sha256:<hex>``).

    Chosen over ``mtime_ns:size`` because it works identically across both
    filesystem and REST API adapters, is immune to coarse mtime granularity
    and clock skew, and does not produce spurious conflicts when sync clients
    touch mtime without changing bytes.
    """
    raw = data if isinstance(data, bytes) else data.encode(encoding)
    return f"sha256:{hashlib.sha256(raw).hexdigest()}"


def file_version(path: Path) -> str | None:
    """Return the version token for *path*'s exact on-disk bytes, or None if missing."""
    try:
        if not path.exists() or not path.is_file():
            return None
        return content_version(path.read_bytes())
    except OSError:
        return None


def atomic_write_bytes(
    path: Path,
    payload: bytes,
    *,
    max_retries: int = 3,
    retry_delay: float = 0.05,
) -> bytes:
    """Atomically write raw *payload* bytes to *path* and return them."""
    path.parent.mkdir(parents=True, exist_ok=True)

    existing_mode: int | None = None
    try:
        existing_mode = stat.S_IMODE(path.stat().st_mode)
    except OSError:
        existing_mode = None

    fd, tmp_name = tempfile.mkstemp(
        prefix=TEMP_PREFIX,
        suffix=TEMP_SUFFIX,
        dir=str(path.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())

        if existing_mode is not None:
            try:
                os.chmod(tmp_path, existing_mode)
            except OSError:
                logger.debug("Could not preserve file mode on %s", tmp_path)

        attempts = max(1, max_retries)
        for attempt in range(attempts):
            try:
                os.replace(tmp_path, path)
                return payload
            except PermissionError as exc:
                if attempt + 1 >= attempts:
                    raise VaultOperationError(
                        f"Could not write '{path.name}' after {attempts} attempts because the file "
                        "is locked or access was denied (is Obsidian or a sync client holding it open?).",
                        internal_detail=str(exc),
                    ) from exc
                time.sleep(retry_delay * (2**attempt))
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Failed to remove temp file %s", tmp_path)
        raise

    return payload


def atomic_write_text(
    path: Path,
    content: str,
    *,
    encoding: str = "utf-8",
    newline_policy: NewlinePolicy = "preserve",
    max_retries: int = 3,
    retry_delay: float = 0.05,
) -> bytes:
    """Atomically write *content* to *path* and return the exact bytes written.

    Writes to a hidden non-``.md`` temp file in ``path.parent``, flushes and
    ``os.fsync``s it, copies the existing file's POSIX mode if present, then
    replaces *path* via ``os.replace``. On ``PermissionError`` (common on
    Windows when Obsidian or a sync client momentarily holds a handle),
    ``os.replace`` is retried up to *max_retries* times with exponential
    backoff before raising ``VaultOperationError``.

    Temp files are always cleaned up on failure.
    """
    if newline_policy == "preserve":
        eol = detect_line_ending(path)
        payload = normalize_newlines(content, eol).encode(encoding)
    elif newline_policy == "lf":
        payload = normalize_newlines(content, "\n").encode(encoding)
    elif newline_policy == "crlf":
        payload = normalize_newlines(content, "\r\n").encode(encoding)
    elif newline_policy == "raw":
        payload = content.encode(encoding)
    else:
        raise ValueError(f"Unsupported newline_policy: {newline_policy!r}")

    return atomic_write_bytes(
        path,
        payload,
        max_retries=max_retries,
        retry_delay=retry_delay,
    )


class PathLockRegistry:
    """Thread-safe registry of re-entrant per-path locks.

    Protects read-modify-write sequences when the same ``VaultService`` is
    accessed concurrently (for example from FastAPI's worker thread pool
    alongside MCP calls).
    """

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._locks: dict[str, threading.RLock] = {}

    def _get(self, key: str) -> threading.RLock:
        with self._guard:
            lock = self._locks.get(key)
            if lock is None:
                lock = threading.RLock()
                self._locks[key] = lock
            return lock

    @contextmanager
    def lock(self, *keys: str) -> Iterator[None]:
        """Acquire locks for one or more path keys in deterministic sorted order."""
        ordered = sorted(set(keys))
        acquired = [self._get(k) for k in ordered]
        for lk in acquired:
            lk.acquire()
        try:
            yield
        finally:
            for lk in reversed(acquired):
                lk.release()
