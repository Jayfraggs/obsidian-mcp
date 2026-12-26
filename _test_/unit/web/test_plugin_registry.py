"""Contract tests for U07 Plugin Workbench registry against live FastAPI routes."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from obsidian_mcp.config import ObsidianMCPSettings
from obsidian_mcp.permissions import PermissionAction
from obsidian_mcp.web.app import create_web_app

_REGISTRY_JS = (
    Path(__file__).resolve().parents[3]
    / "src"
    / "obsidian_mcp"
    / "web"
    / "static"
    / "js"
    / "views"
    / "plugins"
    / "registry.js"
)


def _load_registry_entries() -> list[dict[str, object]]:
    import shutil

    import pytest

    if shutil.which("node") is None:
        pytest.skip("node not available in PATH")
    out = subprocess.check_output(
        [
            "node",
            "--input-type=module",
            "-e",
            f"import {{ PLUGIN_TOOLS }} from '{_REGISTRY_JS.as_uri()}'; console.log(JSON.stringify(PLUGIN_TOOLS));",
        ],
        text=True,
    )
    return json.loads(out)


def _normalize_route(path: str) -> str:
    # FastAPI represents `{path:path}` whereas registry.js uses `{path}`
    return re.sub(r"\{([^}:]+):path\}", r"{\1}", path)


def test_every_registry_entry_matches_fastapi_route_and_method(tmp_path: Path) -> None:
    entries = _load_registry_entries()
    assert len(entries) >= 25
    ids = [str(e["id"]) for e in entries]
    assert len(ids) == len(set(ids)), "Duplicate tool IDs in registry.js"

    app = create_web_app(
        ObsidianMCPSettings(vault_path=tmp_path, activity_db_path=str(tmp_path / "activity.sqlite3")),
        auth_token="contract-test-token-123456",
    )
    route_methods: dict[str, set[str]] = {}
    for route in app.routes:
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None)
        if not path or not methods:
            continue
        norm = _normalize_route(path)
        route_methods.setdefault(norm, set()).update(m.upper() for m in methods)

    valid_actions = {a.value for a in PermissionAction}
    for entry in entries:
        route = str(entry["route"])
        method = str(entry["method"]).upper()
        action = str(entry["action"])
        assert route in route_methods, f"Registry tool {entry['id']} points to missing route {route}"
        assert method in route_methods[route], (
            f"Registry tool {entry['id']} uses {method} on {route}, allowed: {route_methods[route]}"
        )
        assert action in valid_actions, f"Registry tool {entry['id']} references unknown action {action}"
