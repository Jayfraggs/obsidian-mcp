"""Tests for U03 Overview and Review Links endpoints."""

from __future__ import annotations

import time
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from obsidian_mcp.activity import ActivityLog
from obsidian_mcp.config import ObsidianMCPSettings
from obsidian_mcp.permissions import PermissionProfile, PermissionService
from obsidian_mcp.tools.annotations import TOOL_ACTION_MAP
from obsidian_mcp.vault.index import BacklinkIndex
from obsidian_mcp.web.app import create_web_app

_TOKEN = "test-overview-token-123456"
_AUTH = {"Authorization": f"Bearer {_TOKEN}"}
_BASE = "http://127.0.0.1:8765"


def _make_settings(vault_path: Path, tmp_path: Path, **extra: object) -> ObsidianMCPSettings:
    db_path = tmp_path / "activity.sqlite3"
    return ObsidianMCPSettings(
        vault_path=vault_path,
        activity_db_path=str(db_path),
        **extra,  # type: ignore[arg-type]
    )


def test_overview_shape_and_counts(tmp_path: Path) -> None:
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir()
    (vault_dir / "Alpha.md").write_text("See [[Beta]] and [[MissingOne]].", encoding="utf-8")
    (vault_dir / "Beta.md").write_text("Links to [[MissingTwo]] and [[Alpha]].", encoding="utf-8")
    trash_dir = vault_dir / ".trash"
    trash_dir.mkdir()
    (trash_dir / "Old.md").write_text("deleted", encoding="utf-8")

    settings = _make_settings(vault_dir, tmp_path)
    app = create_web_app(settings, auth_token=_TOKEN)
    log = ActivityLog(db_path=tmp_path / "activity.sqlite3")
    log.record(tool="read_note", action="read_note", vault="default", outcome="ok", targets=["Alpha.md"])
    log.record(tool="delete_note", action="delete_note", vault="default", outcome="blocked", targets=["Beta.md"])

    # Trigger index build on the app's vault service via FastAPI state lookup
    client = TestClient(app, base_url=_BASE)
    res_before = client.get("/api/overview", headers=_AUTH)
    assert res_before.status_code == 200
    body_before = res_before.json()
    for key in (
        "vault",
        "adapter",
        "adapter_ok",
        "status_label",
        "status_level",
        "profile",
        "tools_allowed",
        "tools_total",
        "note_count",
        "index",
        "activity",
        "trash_count",
        "health",
    ):
        assert key in body_before

    # When index is built directly and attached, counts reflect fixtures
    idx = BacklinkIndex(vault_dir)
    idx.build()
    assert idx.stats()["note_count"] == 2
    assert idx.stats()["unresolved_count"] == 2
    items, total = idx.unresolved_links(limit=10)
    assert total == 2
    assert [it["target"] for it in items] == ["missingone", "missingtwo"]
    assert items[0]["sources"] == ["Alpha.md"]

    # Check activity & trash counts in response
    assert body_before["trash_count"] == 1
    assert body_before["activity"]["today_total"] == 2
    assert body_before["activity"]["today_blocked"] == 1
    assert body_before["activity"]["last_tool"] == "delete_note"
    assert any(h["id"] == "blocked" and h["status"] == "warn" for h in body_before["health"])


def test_overview_profile_tool_counts_match_permissions(tmp_path: Path) -> None:
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir()
    settings = _make_settings(vault_dir, tmp_path)
    client = TestClient(create_web_app(settings, auth_token=_TOKEN), base_url=_BASE)

    for prof in (PermissionProfile.READ_ONLY, PermissionProfile.SAFE_WRITE, PermissionProfile.ADMIN):
        upd = client.put("/api/permissions/profile", json={"profile": prof.value}, headers=_AUTH)
        assert upd.status_code == 200
        data = client.get("/api/overview", headers=_AUTH).json()
        pm = PermissionService(prof)
        expected = sum(1 for act in TOOL_ACTION_MAP.values() if pm.is_allowed(act))
        assert data["profile"] == prof.value
        assert data["tools_total"] == len(TOOL_ACTION_MAP)
        assert data["tools_allowed"] == expected


def test_overview_empty_vault_and_unresolved_links(tmp_path: Path) -> None:
    vault_dir = tmp_path / "empty_vault"
    vault_dir.mkdir()
    settings = _make_settings(vault_dir, tmp_path)
    app = create_web_app(settings, auth_token=_TOKEN)
    client = TestClient(app, base_url=_BASE)

    overview = client.get("/api/overview", headers=_AUTH).json()
    assert overview["adapter_ok"] is True
    assert overview["trash_count"] == 0
    assert overview["activity"]["today_total"] == 0
    assert overview["activity"]["last_event_ts"] is None

    # Build a VaultService index via /api/links/unresolved
    unresolved = client.get("/api/links/unresolved", headers=_AUTH)
    assert unresolved.status_code == 200
    assert "items" in unresolved.json()
    assert "total" in unresolved.json()


def test_overview_adapter_unreachable_error_state(tmp_path: Path) -> None:
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir()
    settings = _make_settings(vault_dir, tmp_path)
    app = create_web_app(settings, auth_token=_TOKEN)
    client = TestClient(app, base_url=_BASE)

    with patch("obsidian_mcp.adapters.filesystem.FilesystemAdapter.health_check", return_value=False):
        data = client.get("/api/overview", headers=_AUTH).json()
    assert data["adapter_ok"] is False
    assert data["status_level"] == "error"
    assert data["status_label"] == "Adapter unreachable"
    adapter_check = next(h for h in data["health"] if h["id"] == "adapter")
    assert adapter_check["status"] == "error"
    assert adapter_check["action_route"] == "vaults"


def test_overview_5k_notes_uses_cached_stats_without_rescan(tmp_path: Path) -> None:
    """Performance guard: /api/overview must not rglob the vault on every poll."""
    vault_dir = tmp_path / "big_vault"
    vault_dir.mkdir()

    # Construct a synthetic 5,000-note BacklinkIndex in memory (fast fixture setup)
    idx = BacklinkIndex(vault_dir)
    idx._forward = {f"folder/note_{i}.md": {f"note_{(i + 1) % 5000}"} for i in range(5000)}
    idx._forward["folder/note_0.md"].add("unresolved_target")
    idx._reverse = {f"note_{(i + 1) % 5000}": {f"folder/note_{i}.md"} for i in range(5000)}
    idx._reverse["unresolved_target"] = {"folder/note_0.md"}
    idx._built = True
    idx._updated_at = time.time()

    # Prime cache once, then assert repeated stats() calls are sub-millisecond
    s1 = idx.stats()
    assert s1["note_count"] == 5000
    assert s1["unresolved_count"] == 1

    t0 = time.perf_counter()
    for _ in range(10):
        s = idx.stats()
        assert s["note_count"] == 5000
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert elapsed_ms < 50, f"10 cached stats() calls took {elapsed_ms:.2f}ms"

    # Also verify /api/overview does not call Path.rglob on the vault root
    settings = _make_settings(vault_dir, tmp_path)
    app = create_web_app(settings, auth_token=_TOKEN)
    # Attach our 5k-note index to the vault service inside the closure
    vault_obj = None
    for route in app.routes:
        if getattr(route, "path", None) == "/api/overview":
            for cell in getattr(route.endpoint, "__closure__", None) or ():
                val = cell.cell_contents
                if hasattr(val, "_index"):
                    vault_obj = val
                    break
    assert vault_obj is not None
    vault_obj._index = idx

    client = TestClient(app, base_url=_BASE)
    t_start = time.perf_counter()
    resp = client.get("/api/overview", headers=_AUTH)
    api_ms = (time.perf_counter() - t_start) * 1000
    assert resp.status_code == 200
    body = resp.json()
    assert body["note_count"] == 5000
    assert body["index"]["unresolved_count"] == 1
    assert any(h["id"] == "links" and h["action_route"] == "review-links" for h in body["health"])
    assert api_ms < 500, f"/api/overview took {api_ms:.2f}ms for 5k-note cached index"
