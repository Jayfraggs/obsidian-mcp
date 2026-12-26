"""Tests for U05 /api/permissions/matrix endpoint."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from obsidian_mcp.config import ObsidianMCPSettings
from obsidian_mcp.permissions import READ_ACTIONS, PermissionProfile, PermissionService
from obsidian_mcp.tools.annotations import DESTRUCTIVE_TOOLS, TOOL_ACTION_MAP
from obsidian_mcp.web.app import create_web_app

_TOKEN = "test-perm-matrix-token-123456"
_AUTH = {"Authorization": f"Bearer {_TOKEN}"}
_BASE = "http://127.0.0.1:8765"


def _client(tmp_path: Path) -> TestClient:
    settings = ObsidianMCPSettings(
        vault_path=tmp_path,
        activity_db_path=str(tmp_path / "activity.sqlite3"),
    )
    return TestClient(create_web_app(settings, auth_token=_TOKEN), base_url=_BASE)


def test_matrix_contains_exact_tool_set_and_destructive_group(tmp_path: Path) -> None:
    client = _client(tmp_path)
    resp = client.get("/api/permissions/matrix", headers=_AUTH)
    assert resp.status_code == 200
    body = resp.json()

    assert body["per_tool_overrides_supported"] is False
    tools = body["tools"]
    returned_names = {t["tool"] for t in tools}
    assert returned_names == set(TOOL_ACTION_MAP.keys())
    assert body["total"] == len(TOOL_ACTION_MAP)

    destructive_names = {t["tool"] for t in tools if t["group"] == "destructive"}
    assert destructive_names == set(DESTRUCTIVE_TOOLS)

    for entry in tools:
        action = TOOL_ACTION_MAP[entry["tool"]]
        assert entry["action"] == action.value
        if entry["tool"] in DESTRUCTIVE_TOOLS:
            assert entry["group"] == "destructive"
        elif action in READ_ACTIONS:
            assert entry["group"] == "read"
        else:
            assert entry["group"] == "write"


@pytest.mark.parametrize(
    "profile",
    [PermissionProfile.READ_ONLY, PermissionProfile.SAFE_WRITE, PermissionProfile.ADMIN],
)
def test_matrix_matches_permission_service_for_every_profile(
    tmp_path: Path, profile: PermissionProfile
) -> None:
    client = _client(tmp_path)
    upd = client.put("/api/permissions/profile", json={"profile": profile.value}, headers=_AUTH)
    assert upd.status_code == 200

    body = client.get("/api/permissions/matrix", headers=_AUTH).json()
    assert body["active_profile"] == profile.value

    pm = PermissionService(profile)
    for entry in body["tools"]:
        expected = pm.is_allowed(TOOL_ACTION_MAP[entry["tool"]])
        assert entry["allowed"][profile.value] is expected, entry["tool"]

    prof_card = next(p for p in body["profiles"] if p["id"] == profile.value)
    expected_count = sum(1 for a in TOOL_ACTION_MAP.values() if pm.is_allowed(a))
    assert prof_card["allowed_count"] == expected_count
    assert prof_card["total_count"] == len(TOOL_ACTION_MAP)
