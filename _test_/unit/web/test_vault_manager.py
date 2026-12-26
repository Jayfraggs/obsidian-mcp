"""Tests for U04 Vault Manager CRUD, persistence, validation, masking, and connection probing."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from obsidian_mcp.config import AdapterMode, ObsidianMCPSettings, VaultConfig, parse_vaults_spec
from obsidian_mcp.permissions import PermissionProfile
from obsidian_mcp.vault.registry import VaultRegistry
from obsidian_mcp.web.app import _persist_vaults_env, create_web_app

_TOKEN = "test-vault-mgr-token-123456"
_AUTH = {"Authorization": f"Bearer {_TOKEN}"}
_BASE = "http://127.0.0.1:8765"


def _make_multi_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, Path, Path, Path]:
    monkeypatch.chdir(tmp_path)
    work = tmp_path / "work"
    personal = tmp_path / "personal"
    work.mkdir()
    personal.mkdir()
    (work / "W.md").write_text("work note", encoding="utf-8")
    (personal / "P.md").write_text("personal note", encoding="utf-8")
    cfgs = [
        VaultConfig(name="work", path=work, adapter_mode=AdapterMode.AUTO, adapter_api_key="SECRET-WORK-1111"),
        VaultConfig(name="personal", path=personal, adapter_mode=AdapterMode.FILESYSTEM),
    ]
    reg = VaultRegistry(cfgs, default="work")
    settings = ObsidianMCPSettings(
        vault_path=work,
        activity_db_path=str(tmp_path / "activity.sqlite3"),
    )
    app = create_web_app(settings, vault_registry=reg, auth_token=_TOKEN)
    return TestClient(app, base_url=_BASE), work, personal, tmp_path


def test_vault_crud_persistence_and_key_masking(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client, work, personal, root = _make_multi_client(tmp_path, monkeypatch)
    extra = root / "lab"
    extra.mkdir()

    # Initial GET masks key
    resp = client.get("/api/vaults", headers=_AUTH)
    assert resp.status_code == 200
    assert "SECRET-WORK-1111" not in resp.text
    work_entry = next(v for v in resp.json()["vaults"] if v["name"] == "work")
    assert work_entry["rest_key_set"] is True
    assert work_entry["rest_key_hint"].endswith("1111")

    # POST adds a third vault and persists to .env
    create = client.post(
        "/api/vaults",
        json={
            "name": "lab",
            "path": str(extra),
            "description": "Experiments",
            "adapter_mode": "auto",
            "adapter_host": "127.0.0.1",
            "adapter_port": 27125,
            "adapter_api_key": "SECRET-LAB-9999",
        },
        headers=_AUTH,
    )
    assert create.status_code == 201
    assert "SECRET-LAB-9999" not in create.text
    assert [v["name"] for v in create.json()["vaults"]] == ["work", "personal", "lab"]

    env_text = (root / ".env").read_text(encoding="utf-8")
    raw_line = next(ln for ln in env_text.splitlines() if ln.startswith("OBSIDIAN_MCP_VAULTS="))
    raw_val = raw_line.split("=", 1)[1].strip("'")
    parsed = parse_vaults_spec(raw_val)
    assert [e["name"] for e in parsed] == ["work", "personal", "lab"]

    # PUT with adapter_api_key omitted (None) keeps existing key and updates description
    upd = client.put(
        "/api/vaults/lab",
        json={"description": "Renamed lab", "adapter_port": 27126},
        headers=_AUTH,
    )
    assert upd.status_code == 200
    lab_entry = next(v for v in upd.json()["vaults"] if v["name"] == "lab")
    assert lab_entry["description"] == "Renamed lab"
    assert lab_entry["rest_port"] == 27126
    assert lab_entry["rest_key_set"] is True
    assert lab_entry["rest_key_hint"].endswith("9999")

    # DELETE active vault switches active to remaining and never deletes files on disk
    client.put("/api/vaults/active", json={"name": "work"}, headers=_AUTH)
    removed = client.delete("/api/vaults/work", headers=_AUTH)
    assert removed.status_code == 200
    assert removed.json()["active"] == "personal"
    assert [v["name"] for v in removed.json()["vaults"]] == ["personal", "lab"]
    assert (work / "W.md").exists()  # never deleted!

    # Delete down to 1, then refuse removing last vault
    assert client.delete("/api/vaults/lab", headers=_AUTH).status_code == 200
    last = client.delete("/api/vaults/personal", headers=_AUTH)
    assert last.status_code == 400
    assert last.json()["detail"]["code"] == "last_vault"


def test_vault_validation_rejects_bad_duplicate_nested_and_missing_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, work, _personal, root = _make_multi_client(tmp_path, monkeypatch)
    nested = work / "sub_vault"
    nested.mkdir()
    fresh = root / "fresh"
    fresh.mkdir()

    # Duplicate name
    assert (
        client.post("/api/vaults", json={"name": "WORK", "path": str(fresh)}, headers=_AUTH).status_code == 400
    )
    # Duplicate path
    assert (
        client.post("/api/vaults", json={"name": "dup", "path": str(work)}, headers=_AUTH).status_code == 400
    )
    # Nested path
    nested_resp = client.post(
        "/api/vaults",
        json={"name": "nested", "path": str(nested)},
        headers=_AUTH,
    )
    assert nested_resp.status_code == 400
    assert "nested" in nested_resp.json()["detail"]["message"].lower()

    # Non-existent path
    assert (
        client.post("/api/vaults", json={"name": "ghost", "path": str(root / "missing")}, headers=_AUTH).status_code
        == 400
    )
    # REST mode without key
    no_key = client.post(
        "/api/vaults",
        json={"name": "restonly", "path": str(fresh), "adapter_mode": "rest", "adapter_api_key": ""},
        headers=_AUTH,
    )
    assert no_key.status_code == 400
    assert no_key.json()["detail"]["code"] == "missing_api_key"


def test_vault_test_connection_mocked_rest_and_filesystem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _work, _personal, _root = _make_multi_client(tmp_path, monkeypatch)

    # Filesystem probe
    fs = client.post("/api/vaults/personal/test", headers=_AUTH)
    assert fs.status_code == 200
    assert fs.json()["ok"] is True
    assert fs.json()["mode"] == "filesystem"

    # Mocked REST probe success
    ok_resp = MagicMock(status_code=200)
    with patch("httpx.get", return_value=ok_resp) as mock_get:
        rest = client.post("/api/vaults/work/test", headers=_AUTH)
    assert rest.status_code == 200
    assert rest.json()["ok"] is True
    assert rest.json()["mode"] == "rest"
    assert rest.json()["status_code"] == 200
    assert "SECRET-WORK-1111" not in rest.text
    mock_get.assert_called_once()

    # Mocked REST probe failure never leaks secret key
    with patch("httpx.get", side_effect=RuntimeError("boom SECRET-WORK-1111")):
        fail = client.post("/api/vaults/work/test", headers=_AUTH)
    assert fail.status_code == 200
    assert fail.json()["ok"] is False
    assert "SECRET-WORK-1111" not in fail.text


def test_vault_mutations_denied_in_read_only_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    v = tmp_path / "v"
    v.mkdir()
    extra = tmp_path / "extra"
    extra.mkdir()
    settings = ObsidianMCPSettings(
        vault_path=v,
        permission_profile=PermissionProfile.READ_ONLY,
        activity_db_path=str(tmp_path / "activity.sqlite3"),
    )
    client = TestClient(create_web_app(settings, auth_token=_TOKEN), base_url=_BASE)
    assert client.post("/api/vaults", json={"name": "extra", "path": str(extra)}, headers=_AUTH).status_code == 403


def test_persist_vaults_env_uses_posix_slashes_for_windows_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    class _FakePath:
        def as_posix(self) -> str:
            return "C:/Users/Alice/Vaults/Work"

    class _FakeCfg:
        name = "work"
        path = _FakePath()
        description = "Windows vault"
        adapter_mode = AdapterMode.AUTO
        adapter_api_key = "KEY-WIN-1234"
        adapter_host = "127.0.0.1"
        adapter_port = 27123

    _persist_vaults_env([_FakeCfg()])
    env_line = (tmp_path / ".env").read_text(encoding="utf-8").strip()
    assert "\\\\" not in env_line
    payload = json.loads(env_line.split("=", 1)[1].strip("'"))
    assert payload[0]["path"] == "C:/Users/Alice/Vaults/Work"
