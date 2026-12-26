from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from obsidian_mcp.auth import redact_secrets, validate_bind_host
from obsidian_mcp.config import ObsidianMCPSettings
from obsidian_mcp.errors import ConfigurationError
from obsidian_mcp.permissions import PermissionProfile
from obsidian_mcp.web.app import create_web_app

_TOKEN = "test-bearer-token-123456"
_AUTH = {"Authorization": f"Bearer {_TOKEN}"}
_BASE = "http://127.0.0.1:8765"


def _client(settings: ObsidianMCPSettings) -> TestClient:
    return TestClient(create_web_app(settings, auth_token=_TOKEN), base_url=_BASE)


def test_status_and_permission_profile_routes(tmp_path: Path) -> None:
    settings = ObsidianMCPSettings(vault_path=tmp_path)
    client = _client(settings)

    status = client.get("/api/status", headers=_AUTH)
    profile = client.get("/api/permissions/profile", headers=_AUTH)

    assert status.status_code == 200
    assert status.json()["server_name"] == "obsidian-mcp"
    assert profile.json()["profile"] == "safe_write"


def test_permission_profile_can_be_updated(tmp_path: Path) -> None:
    settings = ObsidianMCPSettings(vault_path=tmp_path)
    client = _client(settings)

    response = client.put("/api/permissions/profile", json={"profile": "read_only"}, headers=_AUTH)

    assert response.status_code == 200
    assert response.json()["profile"] == "read_only"


def test_note_update_denied_in_read_only_profile(tmp_path: Path) -> None:
    settings = ObsidianMCPSettings(
        vault_path=tmp_path,
        permission_profile=PermissionProfile.READ_ONLY,
    )
    client = _client(settings)

    response = client.put("/api/notes/Note.md", json={"content": "Blocked"}, headers=_AUTH)

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "permission_denied"


def test_note_update_allowed_in_safe_write_profile(tmp_path: Path) -> None:
    (tmp_path / "Note.md").write_text("Initial", encoding="utf-8")
    settings = ObsidianMCPSettings(vault_path=tmp_path)
    client = _client(settings)

    response = client.put("/api/notes/Note.md", json={"content": "Updated"}, headers=_AUTH)

    assert response.status_code == 200
    assert response.json()["content"] == "Updated"


def test_notes_search_and_static_index_routes(tmp_path: Path) -> None:
    (tmp_path / "Note.md").write_text("Knowledge graph", encoding="utf-8")
    settings = ObsidianMCPSettings(vault_path=tmp_path)
    client = _client(settings)

    notes = client.get("/api/notes", headers=_AUTH)
    search = client.get("/api/search", params={"q": "knowledge"}, headers=_AUTH)
    index = client.get("/")  # Static assets load without a token so fragment auth works.
    icon_png = client.get("/brand/icon.png")
    favicon = client.get("/favicon.ico")
    tokens_css = client.get("/static/css/tokens.css")
    shell_css = client.get("/static/css/shell.css")
    comp_css = client.get("/static/css/components.css")
    main_js = client.get("/static/js/main.js")
    api_js = client.get("/static/js/api.js")

    assert notes.json() == ["Note.md"]
    assert search.json()[0]["path"] == "Note.md"
    assert index.status_code == 200
    assert "Obsidian MCP" in index.text
    assert "/brand/icon.png" in index.text
    assert icon_png.status_code == 200 and icon_png.headers["content-type"] == "image/png"
    assert favicon.status_code == 200 and "icon" in favicon.headers["content-type"]
    for asset in (tokens_css, shell_css, comp_css, main_js, api_js):
        assert asset.status_code == 200
    assert index.headers["x-content-type-options"] == "nosniff"


def test_auth_required_and_host_origin_checks(tmp_path: Path) -> None:
    settings = ObsidianMCPSettings(vault_path=tmp_path)
    client = _client(settings)

    # Missing or wrong token -> 401
    assert client.get("/api/status").status_code == 401
    assert client.get("/api/status", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/api/status", headers=_AUTH).status_code == 200

    # DNS rebinding: foreign Host header rejected
    bad_host = client.get("/api/status", headers={**_AUTH, "Host": "evil.example"})
    assert bad_host.status_code == 403
    assert bad_host.json()["detail"]["code"] == "invalid_host"

    # Cross-origin state-changing request rejected
    bad_origin = client.put(
        "/api/permissions/profile",
        json={"profile": "admin"},
        headers={**_AUTH, "Origin": "https://evil.example"},
    )
    assert bad_origin.status_code == 403
    assert bad_origin.json()["detail"]["code"] == "invalid_origin"

    # Null origin rejected
    null_origin = client.put(
        "/api/permissions/profile",
        json={"profile": "admin"},
        headers={**_AUTH, "Origin": "null"},
    )
    assert null_origin.status_code == 403

    # Same-host origin accepted
    good_origin = client.put(
        "/api/permissions/profile",
        json={"profile": "safe_write"},
        headers={**_AUTH, "Origin": "http://127.0.0.1:8765"},
    )
    assert good_origin.status_code == 200


def test_adapter_key_masked_and_never_returned(tmp_path: Path) -> None:
    secret_key = "super-secret-obsidian-key-9f8e"
    settings = ObsidianMCPSettings(vault_path=tmp_path, adapter_api_key=secret_key)
    client = _client(settings)

    resp = client.get("/api/settings/adapter", headers=_AUTH)
    assert resp.status_code == 200
    body = resp.json()
    assert body["set"] is True
    assert body["hint"] == "••••9f8e"
    assert secret_key not in resp.text
    assert "key_preview" not in body

    status = client.get("/api/status", headers=_AUTH)
    assert secret_key not in status.text
    assert _TOKEN not in status.text

    assert "secret-1234" not in redact_secrets("boom secret-1234!", ["secret-1234"])


def test_non_loopback_bind_refused_without_token_and_opt_in() -> None:
    # Loopback always allowed when auth enabled (and even without allow_remote)
    validate_bind_host("127.0.0.1", auth_enabled=True, allow_remote=False)
    validate_bind_host("localhost", auth_enabled=True, allow_remote=False)
    validate_bind_host("::1", auth_enabled=True, allow_remote=False)

    with pytest.raises(ConfigurationError):
        validate_bind_host("0.0.0.0", auth_enabled=False, allow_remote=True)
    with pytest.raises(ConfigurationError):
        validate_bind_host("0.0.0.0", auth_enabled=True, allow_remote=False)
    with pytest.raises(ConfigurationError):
        validate_bind_host("192.168.1.50", auth_enabled=True, allow_remote=False)

    # Allowed only when both flags are set
    validate_bind_host("0.0.0.0", auth_enabled=True, allow_remote=True)
