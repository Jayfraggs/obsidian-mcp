"""Persistent SQLite FTS5 full-text search index with incremental updates and fallback.

Stores one SQLite database (WAL mode) per vault beside the ``BacklinkIndex``
cache in the system temp directory to avoid cloud-sync file locks inside the
vault folder.

Score normalisation
-------------------
SQLite FTS5 ``bm25()`` returns negative values (more negative = stronger match).
Weights apply a 10x title boost, 4x headings boost, 3x tags boost, and 1x body
weight. Scores are normalised monotonically to ``(0, 100)`` with::

    mag = max(0.0, -raw_bm25)
    score = round(50.0 + 50.0 * mag / (mag + 1.0), 2)

Zero-hit queries fall back to ``rapidfuzz`` over cached titles and paths only
(never re-reading note bodies from disk).
"""

from __future__ import annotations

import hashlib
import logging
import re
import sqlite3
import tempfile
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import frontmatter
from rapidfuzz import fuzz

from obsidian_mcp.adapters.base import RawSearchResult
from obsidian_mcp.adapters.filesystem import _is_excluded
from obsidian_mcp.vault.atomic_io import is_temp_file

logger = logging.getLogger("obsidian_mcp.vault.search_index")

_HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*$", re.MULTILINE)
_INLINE_TAG_RE = re.compile(r"(?<!\w)#([A-Za-z][A-Za-z0-9_/-]*)")
_FTS_TOKEN_RE = re.compile(r'"([^"]*)"|([^\s"]+)')
_WORD_RE = re.compile(r"\w+", re.UNICODE)

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notes (
    path TEXT PRIMARY KEY,
    mtime_ns INTEGER NOT NULL,
    size INTEGER NOT NULL,
    title TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
    path UNINDEXED,
    title,
    headings,
    tags,
    body,
    tokenize = 'unicode61 remove_diacritics 2'
);
"""


def fts5_available() -> bool:
    """Return True if the runtime ``sqlite3`` library supports FTS5."""
    try:
        conn = sqlite3.connect(":memory:")
        try:
            conn.execute("CREATE VIRTUAL TABLE _probe USING fts5(x)")
            return True
        finally:
            conn.close()
    except sqlite3.Error:
        return False


def _db_path_for_vault(vault_path: Path) -> Path:
    resolved = str(vault_path.resolve())
    slug = vault_path.resolve().name.lower().replace(" ", "-")[:32]
    hash8 = hashlib.sha1(resolved.encode()).hexdigest()[:8]
    cache_dir = Path(tempfile.gettempdir()) / "obsidian-mcp"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"{slug}-{hash8}.fts.sqlite3"


def _extract_fields(path_rel: str, raw_text: str) -> tuple[str, str, str, str]:
    """Extract ``(title, headings, tags, body)`` for FTS5 indexing."""
    stem = Path(path_rel).stem
    try:
        post = frontmatter.loads(raw_text)
        meta = post.metadata if isinstance(post.metadata, dict) else {}
        body = post.content
    except Exception:  # noqa: BLE001
        meta = {}
        body = raw_text

    fm_title = meta.get("title")
    title = str(fm_title).strip() if fm_title is not None and str(fm_title).strip() else stem
    if stem.lower() not in title.lower():
        title = f"{title} {stem}"

    headings = " ".join(_HEADING_RE.findall(body))

    tag_values: list[str] = []
    fm_tags = meta.get("tags")
    if isinstance(fm_tags, list):
        tag_values.extend(str(t).strip().lstrip("#") for t in fm_tags if str(t).strip())
    elif isinstance(fm_tags, str):
        tag_values.extend(
            part.strip().lstrip("#") for part in re.split(r"[,\s]+", fm_tags) if part.strip()
        )
    tag_values.extend(_INLINE_TAG_RE.findall(body))
    tags = " ".join(sorted(set(tag_values)))
    return title, headings, tags, body


def sanitize_fts_query(query: str) -> str:
    """Convert arbitrary user input into a safe FTS5 ``MATCH`` query string.

    Supports quoted phrases (``"exact phrase"``) and trailing prefix wildcards
    (``proj*``). Punctuation, operators (``:``, ``-``, ``^``), and unbalanced
    quotes are safely neutralized so FTS5 syntax errors cannot occur.
    """
    raw = query.strip()
    if not raw:
        return ""

    # Balance an odd number of double quotes by stripping the trailing unmatched one.
    if raw.count('"') % 2 == 1:
        idx = raw.rfind('"')
        raw = raw[:idx] + " " + raw[idx + 1 :]

    clauses: list[str] = []
    for match in _FTS_TOKEN_RE.finditer(raw):
        phrase, token = match.group(1), match.group(2)
        if phrase is not None:
            words = _WORD_RE.findall(phrase)
            if words:
                clauses.append(f'"{" ".join(words)}"')
        elif token is not None:
            is_prefix = token.endswith("*") and len(token) > 1
            words = _WORD_RE.findall(token)
            if not words:
                continue
            if is_prefix and len(words) == 1:
                clauses.append(f'"{words[0]}"*')
            else:
                for i, w in enumerate(words):
                    if is_prefix and i == len(words) - 1:
                        clauses.append(f'"{w}"*')
                    else:
                        clauses.append(f'"{w}"')
    return " ".join(clauses)


def _normalize_bm25(raw_bm25: float) -> float:
    mag = max(0.0, -float(raw_bm25))
    return round(50.0 + 50.0 * (mag / (mag + 1.0)), 2)


class SearchIndex:
    """Thread-safe SQLite FTS5 search index for a single local vault."""

    def __init__(self, vault_path: Path, db_path: Path | None = None) -> None:
        self._vault = vault_path.resolve()
        self._db_path = db_path if db_path is not None else _db_path_for_vault(vault_path)
        self._local = threading.local()
        self._conns_lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._conns: list[sqlite3.Connection] = []
        self._ready = False
        self._rebuilt_once = False

    @property
    def db_path(self) -> Path:
        return self._db_path

    def is_ready(self) -> bool:
        return self._ready

    def close(self) -> None:
        """Close all thread-local SQLite connections."""
        with self._conns_lock:
            for conn in self._conns:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
            self._conns.clear()
        self._local = threading.local()

    def build(self) -> None:
        """Incrementally synchronize the index by stat-scanning vault ``.md`` files."""
        with self._write_lock:
            try:
                self._sync_unlocked()
                self._ready = True
            except sqlite3.DatabaseError as exc:
                self._recover_corrupt(exc)
                self._sync_unlocked()
                self._ready = True

    def update_file(self, abs_path: Path) -> None:
        """Insert or update a single note if it is not excluded."""
        if _is_excluded(abs_path, self._vault) or is_temp_file(abs_path):
            return
        if not abs_path.exists() or not abs_path.is_file():
            self.remove_file(self._rel(abs_path))
            return
        rel = self._rel(abs_path)
        try:
            st = abs_path.stat()
            text = abs_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return
        title, headings, tags, body = _extract_fields(rel, text)
        with self._write_lock:
            try:
                conn = self._conn()
                self._upsert_row(conn, rel, st.st_mtime_ns, st.st_size, title, headings, tags, body)
                self._set_meta(conn, "last_updated", datetime.now(UTC).isoformat())
                conn.commit()
            except sqlite3.DatabaseError as exc:
                self._recover_corrupt(exc)
                self._sync_unlocked()

    def remove_file(self, rel: str) -> None:
        """Remove a note from the index by vault-relative POSIX path."""
        with self._write_lock:
            try:
                conn = self._conn()
                conn.execute("DELETE FROM notes WHERE path = ?", (rel,))
                conn.execute("DELETE FROM notes_fts WHERE path = ?", (rel,))
                self._set_meta(conn, "last_updated", datetime.now(UTC).isoformat())
                conn.commit()
            except sqlite3.DatabaseError as exc:
                self._recover_corrupt(exc)
                self._sync_unlocked()

    def search(self, query: str, limit: int = 10) -> list[RawSearchResult]:
        """Search notes via FTS5 BM25, falling back to fuzzy title/path match on 0 hits."""
        fts_query = sanitize_fts_query(query)
        if not query.strip():
            return []
        try:
            results = self._search_fts(fts_query, limit) if fts_query else []
        except sqlite3.DatabaseError as exc:
            with self._write_lock:
                self._recover_corrupt(exc)
                self._sync_unlocked()
            results = self._search_fts(fts_query, limit) if fts_query else []

        if results:
            return results
        return self._fallback_title_path(query.strip(), limit)

    def status(self) -> dict[str, Any]:
        """Return index statistics suitable for ``vault_status``."""
        try:
            conn = self._conn()
            count_row = conn.execute("SELECT COUNT(*) FROM notes").fetchone()
            meta_row = conn.execute("SELECT value FROM meta WHERE key = 'last_updated'").fetchone()
            return {
                "backend": "fts",
                "ready": self._ready,
                "note_count": int(count_row[0]) if count_row else 0,
                "last_updated": meta_row[0] if meta_row else None,
            }
        except sqlite3.DatabaseError:
            return {
                "backend": "fts",
                "ready": False,
                "note_count": 0,
                "last_updated": None,
            }

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #

    def _conn(self) -> sqlite3.Connection:
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is not None:
            return conn
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self._db_path), timeout=5.0)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.executescript(_SCHEMA_SQL)
        except BaseException:
            conn.close()
            raise
        self._local.conn = conn
        with self._conns_lock:
            self._conns.append(conn)
        return conn

    def _recover_corrupt(self, exc: Exception) -> None:
        if not self._rebuilt_once:
            logger.warning("SearchIndex DB corrupt/locked (%s); deleting and rebuilding", exc)
            self._rebuilt_once = True
        self.close()
        for suffix in ("", "-wal", "-shm"):
            p = Path(f"{self._db_path}{suffix}")
            try:
                p.unlink(missing_ok=True)
            except OSError:
                pass

    def _sync_unlocked(self) -> None:
        conn = self._conn()
        existing: dict[str, tuple[int, int]] = {
            row[0]: (int(row[1]), int(row[2]))
            for row in conn.execute("SELECT path, mtime_ns, size FROM notes").fetchall()
        }
        seen: set[str] = set()
        changed = False

        for md_path in self._vault.rglob("*.md"):
            if not md_path.is_file() or _is_excluded(md_path, self._vault) or is_temp_file(md_path):
                continue
            rel = self._rel(md_path)
            seen.add(rel)
            try:
                st = md_path.stat()
            except OSError:
                continue
            prev = existing.get(rel)
            if prev == (st.st_mtime_ns, st.st_size):
                continue
            try:
                text = md_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            title, headings, tags, body = _extract_fields(rel, text)
            self._upsert_row(conn, rel, st.st_mtime_ns, st.st_size, title, headings, tags, body)
            changed = True

        removed = set(existing.keys()) - seen
        for rel in removed:
            conn.execute("DELETE FROM notes WHERE path = ?", (rel,))
            conn.execute("DELETE FROM notes_fts WHERE path = ?", (rel,))
            changed = True

        if changed or not conn.execute("SELECT 1 FROM meta WHERE key = 'last_updated'").fetchone():
            self._set_meta(conn, "last_updated", datetime.now(UTC).isoformat())
        conn.commit()

    def _upsert_row(
        self,
        conn: sqlite3.Connection,
        rel: str,
        mtime_ns: int,
        size: int,
        title: str,
        headings: str,
        tags: str,
        body: str,
    ) -> None:
        conn.execute(
            "INSERT INTO notes(path, mtime_ns, size, title) VALUES(?, ?, ?, ?) "
            "ON CONFLICT(path) DO UPDATE SET mtime_ns=excluded.mtime_ns, size=excluded.size, title=excluded.title",
            (rel, mtime_ns, size, title),
        )
        conn.execute("DELETE FROM notes_fts WHERE path = ?", (rel,))
        conn.execute(
            "INSERT INTO notes_fts(path, title, headings, tags, body) VALUES(?, ?, ?, ?, ?)",
            (rel, title, headings, tags, body),
        )

    def _set_meta(self, conn: sqlite3.Connection, key: str, value: str) -> None:
        conn.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

    def _search_fts(self, fts_query: str, limit: int) -> list[RawSearchResult]:
        conn = self._conn()
        # Weights: path(UNINDEXED)=0, title=10, headings=4, tags=3, body=1
        rows = conn.execute(
            "SELECT path, bm25(notes_fts, 0.0, 10.0, 4.0, 3.0, 1.0) AS rank, "
            "snippet(notes_fts, 4, '', '', '…', 24) AS preview, title "
            "FROM notes_fts WHERE notes_fts MATCH ? "
            "ORDER BY rank ASC, path ASC LIMIT ?",
            (fts_query, limit),
        ).fetchall()
        return [
            RawSearchResult(
                path=row[0],
                score=_normalize_bm25(row[1]),
                preview=(row[2] or row[3] or "").strip(),
            )
            for row in rows
        ]

    def _fallback_title_path(self, query: str, limit: int) -> list[RawSearchResult]:
        conn = self._conn()
        needle = query.lower()
        scored: list[RawSearchResult] = []
        for path, title in conn.execute("SELECT path, title FROM notes").fetchall():
            score = max(
                fuzz.partial_ratio(needle, title.lower()),
                fuzz.partial_ratio(needle, path.lower()),
            )
            if score >= 60:
                scored.append(RawSearchResult(path=path, score=round(float(score), 2), preview=title))
        return sorted(scored, key=lambda r: (-r.score, r.path))[:limit]

    def _rel(self, abs_path: Path) -> str:
        try:
            return abs_path.relative_to(self._vault).as_posix()
        except ValueError:
            return abs_path.as_posix()
