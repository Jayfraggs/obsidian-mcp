"""Cross-process SQLite (WAL) MCP tool activity log (U02).

Shared on disk at ``<tempdir>/obsidian-mcp/activity.sqlite3`` (matching
``vault/index.py``'s cache directory convention so it never pollutes synced
vaults) so the stdio/HTTP MCP server process can write events and the
``obsidian-mcp-web`` process can read them live.

Privacy defaults:
- Stores tool name, action, vault, target paths, outcome, short summary,
  duration, and client label.
- **Never** stores note contents or binary payloads.
- Key-like tokens and secret values are redacted before persistence.
- Retention defaults to 30 days or 5,000 rows, pruned on write.
- Logging failures are swallowed and logged at ``DEBUG`` so they never break
  or alter a tool call.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger("obsidian_mcp.activity")

DEFAULT_RETENTION_DAYS = 30
DEFAULT_MAX_ROWS = 5000

_PATH_KEYS = ("path", "source", "destination", "trash_path", "note_path", "output_path")
_SECRET_KV_RE = re.compile(
    r"(?i)(bearer\s+[A-Za-z0-9._\-]{8,}|(?:api[_-]?key|token|secret|password)\s*[=:]\s*['\"]?[^\s'\"]{6,})"
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          REAL    NOT NULL,
    vault       TEXT    NOT NULL,
    tool        TEXT    NOT NULL,
    action      TEXT    NOT NULL,
    targets     TEXT    NOT NULL,
    outcome     TEXT    NOT NULL,
    summary     TEXT    NOT NULL,
    duration_ms REAL    NOT NULL,
    client      TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_vault_id ON events (vault, id);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events (ts);
"""


def default_activity_db_path() -> Path:
    cache_dir = Path(tempfile.gettempdir()) / "obsidian-mcp"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / "activity.sqlite3"


def _redact(text: str) -> str:
    return _SECRET_KV_RE.sub("[REDACTED]", text)


def extract_targets(kwargs: dict[str, Any]) -> list[str]:
    """Extract only safe path-like target arguments — never note content."""
    found: list[str] = []
    for key in _PATH_KEYS:
        val = kwargs.get(key)
        if isinstance(val, str) and val.strip():
            found.append(_redact(val.strip()[:240]))
    paths_val = kwargs.get("paths")
    if isinstance(paths_val, list):
        for item in paths_val[:10]:
            if isinstance(item, str) and item.strip():
                found.append(_redact(item.strip()[:240]))
    return found


def build_summary(tool: str, outcome: str, result: Any, exc: BaseException | None) -> str:
    """Build a short, privacy-safe summary without storing note body content."""
    if exc is not None:
        return _redact(f"{type(exc).__name__}: {str(exc)[:180]}")
    if isinstance(result, dict):
        if "trashed_to" in result and result["trashed_to"]:
            return _redact(f"trashed_to={result['trashed_to']}")
        if "from" in result and "to" in result:
            return _redact(f"{result['from']} -> {result['to']}")
        if "created" in result and "path" in result:
            return _redact(f"{'created' if result['created'] else 'opened'} {result['path']}")
        if "updated" in result and isinstance(result["updated"], list):
            return f"updated={len(result['updated'])}"
        if "added" in result and isinstance(result["added"], list):
            return f"added={len(result['added'])}"
        if "removed" in result and isinstance(result["removed"], list):
            return f"removed={len(result['removed'])}"
        if "path" in result and isinstance(result["path"], str):
            return _redact(result["path"][:180])
    if isinstance(result, list):
        return f"{len(result)} item(s)"
    return outcome


class ActivityLog:
    """Thread- and multi-process-safe SQLite activity log."""

    def __init__(
        self,
        db_path: Path | str | None = None,
        *,
        enabled: bool = True,
        retention_days: int = DEFAULT_RETENTION_DAYS,
        max_rows: int = DEFAULT_MAX_ROWS,
    ) -> None:
        self.db_path = Path(db_path) if db_path else default_activity_db_path()
        self.enabled = enabled
        self.retention_days = max(1, int(retention_days))
        self.max_rows = max(10, int(max_rows))

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=3.0)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=3000")
            conn.executescript(_SCHEMA)
            return conn
        except BaseException:
            conn.close()
            raise

    def record(
        self,
        *,
        vault: str,
        tool: str,
        action: str,
        targets: list[str] | None = None,
        outcome: str,
        summary: str = "",
        duration_ms: float = 0.0,
        client: str = "mcp",
        ts: float | None = None,
    ) -> int | None:
        """Persist one event; swallows all errors so tool execution is never disrupted."""
        if not self.enabled:
            return None
        if outcome not in ("ok", "blocked", "error"):
            outcome = "error"
        now = ts if ts is not None else time.time()
        safe_targets = json.dumps([_redact(str(t))[:240] for t in (targets or [])[:20]])
        safe_summary = _redact(str(summary)[:300])
        try:
            conn = self._connect()
            try:
                cur = conn.execute(
                    """
                    INSERT INTO events (ts, vault, tool, action, targets, outcome, summary, duration_ms, client)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        now,
                        vault or "default",
                        tool,
                        action,
                        safe_targets,
                        outcome,
                        safe_summary,
                        round(float(duration_ms), 2),
                        client or "mcp",
                    ),
                )
                row_id = int(cur.lastrowid) if cur.lastrowid is not None else None
                # Cheap retention pruning on write
                cutoff = now - (self.retention_days * 86400.0)
                conn.execute("DELETE FROM events WHERE ts < ?", (cutoff,))
                conn.execute(
                    """
                    DELETE FROM events WHERE id NOT IN (
                        SELECT id FROM events ORDER BY id DESC LIMIT ?
                    )
                    """,
                    (self.max_rows,),
                )
                conn.commit()
                return row_id
            finally:
                conn.close()
        except Exception as exc:
            logger.debug("ActivityLog.record failed (ignored): %s", exc)
            return None

    def query(
        self,
        *,
        limit: int = 50,
        before_id: int | None = None,
        since_id: int | None = None,
        vault: str | None = None,
        outcome: str | None = None,
        tool: str | None = None,
        text: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return newest-first events matching the supplied filters."""
        capped_limit = max(1, min(int(limit), 200))
        clauses: list[str] = []
        params: list[Any] = []
        if vault:
            clauses.append("vault = ?")
            params.append(vault)
        if outcome:
            clauses.append("outcome = ?")
            params.append(outcome)
        if tool:
            clauses.append("tool LIKE ?")
            params.append(f"%{tool.strip()}%")
        if text:
            like = f"%{text.strip()}%"
            clauses.append("(tool LIKE ? OR targets LIKE ? OR summary LIKE ?)")
            params.extend((like, like, like))
        if before_id is not None:
            clauses.append("id < ?")
            params.append(int(before_id))
        if since_id is not None:
            clauses.append("id > ?")
            params.append(int(since_id))

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM events {where} ORDER BY id DESC LIMIT ?"
        params.append(capped_limit)

        try:
            conn = self._connect()
            try:
                rows = conn.execute(sql, params).fetchall()
            finally:
                conn.close()
        except Exception as exc:
            logger.debug("ActivityLog.query failed: %s", exc)
            return []

        return [self._row_to_dict(r) for r in rows]

    def summary(self, *, vault: str | None = None) -> dict[str, Any]:
        """Return counts for today (server-local midnight) plus latest event metadata."""
        now_dt = datetime.now()
        midnight_ts = datetime(now_dt.year, now_dt.month, now_dt.day).timestamp()

        params_all: list[Any] = []
        where_all = ""
        if vault:
            where_all = "WHERE vault = ?"
            params_all.append(vault)

        params_today = [midnight_ts, *params_all]
        where_today = "WHERE ts >= ?" + (" AND vault = ?" if vault else "")

        try:
            conn = self._connect()
            try:
                total = int(conn.execute(f"SELECT COUNT(*) FROM events {where_all}", params_all).fetchone()[0])
                today_rows = conn.execute(
                    f"SELECT outcome, COUNT(*) FROM events {where_today} GROUP BY outcome",
                    params_today,
                ).fetchall()
                latest = conn.execute(
                    f"SELECT id, ts, tool, outcome FROM events {where_all} ORDER BY id DESC LIMIT 1",
                    params_all,
                ).fetchone()
            finally:
                conn.close()
        except Exception as exc:
            logger.debug("ActivityLog.summary failed: %s", exc)
            return {
                "enabled": self.enabled,
                "total": 0,
                "today_total": 0,
                "today_ok": 0,
                "today_blocked": 0,
                "today_error": 0,
                "last_event_ts": None,
                "last_tool": None,
                "last_id": None,
            }

        by_outcome = {str(r[0]): int(r[1]) for r in today_rows}
        today_ok = by_outcome.get("ok", 0)
        today_blocked = by_outcome.get("blocked", 0)
        today_error = by_outcome.get("error", 0)
        return {
            "enabled": self.enabled,
            "total": total,
            "today_total": today_ok + today_blocked + today_error,
            "today_ok": today_ok,
            "today_blocked": today_blocked,
            "today_error": today_error,
            "last_event_ts": float(latest["ts"]) if latest else None,
            "last_tool": str(latest["tool"]) if latest else None,
            "last_id": int(latest["id"]) if latest else None,
        }

    def clear(self, *, vault: str | None = None) -> int:
        conn = self._connect()
        try:
            if vault:
                cur = conn.execute("DELETE FROM events WHERE vault = ?", (vault,))
            else:
                cur = conn.execute("DELETE FROM events")
            conn.commit()
            return int(cur.rowcount or 0)
        finally:
            conn.close()

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        try:
            targets = json.loads(row["targets"])
            if not isinstance(targets, list):
                targets = []
        except (TypeError, json.JSONDecodeError):
            targets = []
        return {
            "id": int(row["id"]),
            "ts": float(row["ts"]),
            "vault": str(row["vault"]),
            "tool": str(row["tool"]),
            "action": str(row["action"]),
            "targets": targets,
            "outcome": str(row["outcome"]),
            "summary": str(row["summary"]),
            "duration_ms": float(row["duration_ms"]),
            "client": str(row["client"]),
        }
