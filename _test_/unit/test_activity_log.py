"""Tests for cross-process SQLite ActivityLog, tool wrapper, privacy, retention, and API (U02)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from obsidian_mcp.activity import ActivityLog
from obsidian_mcp.config import ObsidianMCPSettings
from obsidian_mcp.errors import PermissionDeniedError
from obsidian_mcp.server import create_server
from obsidian_mcp.tools.annotations import AnnotatedToolServer
from obsidian_mcp.tools.core import register_core_tools
from obsidian_mcp.web.app import create_web_app

_TOKEN = "activity-test-token"
_AUTH = {"Authorization": f"Bearer {_TOKEN}"}


def test_cross_process_write_read_retention_and_privacy(tmp_path: Path) -> None:
    db = tmp_path / "activity.sqlite3"
    writer = ActivityLog(db, retention_days=1, max_rows=10)
    reader = ActivityLog(db, retention_days=1, max_rows=10)

    # Stale event pruned by retention_days
    writer.record(
        vault="work",
        tool="read_note",
        action="read_note",
        targets=["Old.md"],
        outcome="ok",
        ts=time.time() - 3 * 86400,
    )
    # Secret-like string redacted
    writer.record(
        vault="work",
        tool="update_note",
        action="update_note",
        targets=["Secret.md"],
        outcome="error",
        summary="Authorization: Bearer supersecret12345 failed",
    )
    rows = reader.query(vault="work")
    assert len(rows) == 1
    assert "supersecret12345" not in json.dumps(rows)
    assert "[REDACTED]" in rows[0]["summary"]

    # max_rows pruning
    for i in range(15):
        writer.record(vault="work", tool="read_note", action="read_note", targets=[f"N{i}.md"], outcome="ok")
    assert len(reader.query(limit=50)) == 10


def test_wrapper_records_ok_blocked_error_and_swallows_log_failures(tmp_path: Path) -> None:
    db = tmp_path / "activity.sqlite3"
    log = ActivityLog(db)

    class FakeServer:
        def __init__(self):
            self.fns = {}

        def tool(self, name, **kwargs):
            def dec(fn):
                self.fns[name] = fn
                return fn

            return dec

    fake = FakeServer()
    wrapped = AnnotatedToolServer(fake, activity_log=log, vault_name_fn=lambda: "myvault")

    @wrapped.tool("read_note")
    def read_note(path: str):
        return {"path": path, "content": "PRIVATE BODY TEXT"}

    @wrapped.tool("delete_note")
    def delete_note(path: str):
        raise PermissionDeniedError("blocked by read_only")

    @wrapped.tool("update_note")
    def update_note(path: str, content: str):
        raise RuntimeError("disk full")

    res = fake.fns["read_note"](path="Doc.md")
    assert res == {"path": "Doc.md", "content": "PRIVATE BODY TEXT"}

    with pytest.raises(PermissionDeniedError):
        fake.fns["delete_note"](path="Keep.md")
    with pytest.raises(RuntimeError, match="disk full"):
        fake.fns["update_note"](path="Fail.md", content="NEVER LOG THIS")

    events = log.query(limit=10)
    assert [e["outcome"] for e in events] == ["error", "blocked", "ok"]
    dump = json.dumps(events)
    assert "PRIVATE BODY TEXT" not in dump
    assert "NEVER LOG THIS" not in dump

    # Failing log write must not break the tool call
    class BrokenLog:
        def record(self, **kwargs):
            raise OSError("sqlite locked")

    fake2 = FakeServer()
    wrapped2 = AnnotatedToolServer(fake2, activity_log=BrokenLog())

    @wrapped2.tool("read_note")
    def read_ok(path: str):
        return "still-works"

    assert fake2.fns["read_note"](path="X.md") == "still-works"


async def test_mcp_tool_call_appears_in_web_activity_api(tmp_path: Path) -> None:
    db = tmp_path / "activity.sqlite3"
    (tmp_path / "Hello.md").write_text("# Hi\n", encoding="utf-8")
    settings = ObsidianMCPSettings(vault_path=tmp_path, activity_db_path=str(db))

    mcp = create_server(settings, tool_registrars=(register_core_tools,))
    await mcp.call_tool("read_note", {"path": "Hello.md"})

    app = create_web_app(settings, auth_token=_TOKEN)
    client = TestClient(app, base_url="http://127.0.0.1:8765", headers=_AUTH)

    assert client.get("/api/activity").status_code == 200
    events = client.get("/api/activity").json()["events"]
    assert len(events) == 1
    assert events[0]["tool"] == "read_note"
    assert events[0]["targets"] == ["Hello.md"]
    assert events[0]["outcome"] == "ok"

    # since_id polling returns empty until a new event arrives
    first_id = events[0]["id"]
    assert client.get(f"/api/activity?since_id={first_id}").json()["events"] == []

    await mcp.call_tool("list_files", {})
    fresh = client.get(f"/api/activity?since_id={first_id}").json()["events"]
    assert len(fresh) == 1 and fresh[0]["tool"] == "list_files"

    # before_id pagination
    older = client.get(f"/api/activity?before_id={fresh[0]['id']}").json()["events"]
    assert len(older) == 1 and older[0]["id"] == first_id

    # filters & summary
    assert len(client.get("/api/activity?tool=list_files").json()["events"]) == 1
    assert len(client.get("/api/activity?outcome=blocked").json()["events"]) == 0
    summary = client.get("/api/activity/summary").json()
    assert summary["today_total"] == 2
    assert summary["today_ok"] == 2
    assert summary["today_blocked"] == 0

    # clear
    cleared = client.delete("/api/activity")
    assert cleared.status_code == 200 and cleared.json()["deleted"] == 2
    assert client.get("/api/activity").json()["events"] == []
