"""Tests for U08 core view backend support: expected_version 409 conflicts and include_tag_edges."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from obsidian_mcp.config import ObsidianMCPSettings
from obsidian_mcp.web.app import create_web_app

_TOKEN = "test-core-views-token-123456"
_AUTH = {"Authorization": f"Bearer {_TOKEN}"}
_BASE = "http://127.0.0.1:8765"


def _client(tmp_path: Path) -> TestClient:
    settings = ObsidianMCPSettings(
        vault_path=tmp_path,
        activity_db_path=str(tmp_path / "activity.sqlite3"),
    )
    return TestClient(create_web_app(settings, auth_token=_TOKEN), base_url=_BASE)


def test_note_update_expected_version_returns_409_on_conflict(tmp_path: Path) -> None:
    note = tmp_path / "Alpha.md"
    note.write_text("v1 content", encoding="utf-8")
    client = _client(tmp_path)

    initial = client.get("/api/notes/Alpha.md", headers=_AUTH).json()
    v1 = initial["version"]
    assert v1

    # Simulate an external edit on disk
    note.write_text("external edit", encoding="utf-8")

    # Stale expected_version -> 409 Conflict
    conflict = client.put(
        "/api/notes/Alpha.md",
        json={"content": "my stale edit", "expected_version": v1},
        headers=_AUTH,
    )
    assert conflict.status_code == 409
    assert "conflict" in conflict.json()["detail"]["code"].lower()
    assert note.read_text(encoding="utf-8") == "external edit"

    # Overwrite without expected_version succeeds
    overwrite = client.put(
        "/api/notes/Alpha.md",
        json={"content": "forced overwrite"},
        headers=_AUTH,
    )
    assert overwrite.status_code == 200
    assert note.read_text(encoding="utf-8") == "forced overwrite"


def test_relationship_graph_supports_include_tag_edges_param(tmp_path: Path) -> None:
    (tmp_path / "A.md").write_text("---\ntags: [shared]\n---\nHello world.", encoding="utf-8")
    (tmp_path / "B.md").write_text("---\ntags: [shared]\n---\nSecond note.", encoding="utf-8")
    client = _client(tmp_path)

    without_tags = client.get("/api/tools/relationship-graph?include_tag_edges=false", headers=_AUTH)
    with_tags = client.get("/api/tools/relationship-graph?include_tag_edges=true", headers=_AUTH)
    assert without_tags.status_code == 200
    assert with_tags.status_code == 200
    assert len(without_tags.json()["edges"]) == 0
    assert len(with_tags.json()["edges"]) >= 1
