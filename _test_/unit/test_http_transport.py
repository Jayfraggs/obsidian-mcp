"""Tests for authenticated Streamable HTTP transport and per-session vault isolation (Prompt 12)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from obsidian_mcp.__main__ import _parse_mcp_args
from obsidian_mcp.auth import validate_bind_host
from obsidian_mcp.config import ObsidianMCPSettings, VaultConfig
from obsidian_mcp.errors import ConfigurationError
from obsidian_mcp.http_transport import build_transport_security, create_http_mcp_app
from obsidian_mcp.server import create_server
from obsidian_mcp.tools.core import register_core_tools
from obsidian_mcp.vault.registry import VaultRegistry

_TOKEN = "http-mcp-secret-token-xyz"
_BASE = "http://127.0.0.1:8000"
_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Authorization": f"Bearer {_TOKEN}",
}


async def _rpc(client: httpx.AsyncClient, payload: dict, *, sid: str | None = None, headers: dict | None = None):
    h = dict(_HEADERS if headers is None else headers)
    if sid:
        h["mcp-session-id"] = sid
    return await client.post("/mcp", headers=h, json=payload)


async def test_streamable_http_init_list_call_auth_and_host_checks(tmp_path: Path) -> None:
    (tmp_path / "Hello.md").write_text("# Hello HTTP\n", encoding="utf-8")
    settings = ObsidianMCPSettings(vault_path=tmp_path)
    sec = build_transport_security("127.0.0.1")
    server = create_server(
        settings,
        tool_registrars=(register_core_tools,),
        json_response=True,
        transport_security=sec,
    )
    app = create_http_mcp_app(server, settings, auth_token=_TOKEN, host="127.0.0.1")

    init_req = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "pytest", "version": "1.0"},
        },
    }

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url=_BASE,
        ) as client:
            # 401 without token or wrong token
            r_no_auth = await _rpc(client, init_req, headers={"Accept": "application/json, text/event-stream"})
            assert r_no_auth.status_code == 401
            r_bad_auth = await _rpc(
                client,
                init_req,
                headers={"Accept": "application/json, text/event-stream", "Authorization": "Bearer wrong"},
            )
            assert r_bad_auth.status_code == 401

            # 403 on bad Host (DNS rebinding)
            r_bad_host = await _rpc(client, init_req, headers={**_HEADERS, "Host": "evil.example"})
            assert r_bad_host.status_code == 403

            # 403 on cross-origin POST
            r_bad_origin = await _rpc(client, init_req, headers={**_HEADERS, "Origin": "https://evil.example"})
            assert r_bad_origin.status_code == 403

            # Valid initialize
            r_init = await _rpc(client, init_req)
            assert r_init.status_code == 200
            sid = r_init.headers.get("mcp-session-id")
            assert sid

            # list_tools
            r_tools = await _rpc(client, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, sid=sid)
            assert r_tools.status_code == 200
            tool_names = {t["name"] for t in r_tools.json()["result"]["tools"]}
            assert "read_note" in tool_names

            # Tool call: read_note
            r_call = await _rpc(
                client,
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "read_note", "arguments": {"path": "Hello.md"}},
                },
                sid=sid,
            )
            assert r_call.status_code == 200
            body_text = json.dumps(r_call.json())
            assert "Hello HTTP" in body_text


async def test_two_http_sessions_have_isolated_active_vaults(tmp_path: Path) -> None:
    v1, v2 = tmp_path / "work", tmp_path / "personal"
    v1.mkdir()
    v2.mkdir()
    (v1 / "Who.md").write_text("WORK-DATA", encoding="utf-8")
    (v2 / "Who.md").write_text("PERSONAL-DATA", encoding="utf-8")

    settings = ObsidianMCPSettings(vaults=f"work={v1};personal={v2}", _env_file=None)
    reg = VaultRegistry([VaultConfig(name="work", path=v1), VaultConfig(name="personal", path=v2)])
    sec = build_transport_security("127.0.0.1")
    server = create_server(
        settings,
        tool_registrars=(register_core_tools,),
        vault_registry=reg,
        json_response=True,
        transport_security=sec,
    )
    app = create_http_mcp_app(server, settings, auth_token=_TOKEN, host="127.0.0.1")

    init_req = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "pytest", "version": "1.0"},
        },
    }

    try:
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url=_BASE,
            ) as client:
                sid_a = (await _rpc(client, init_req)).headers["mcp-session-id"]
                sid_b = (await _rpc(client, init_req)).headers["mcp-session-id"]
                assert sid_a != sid_b

                # Session A stays on/switches to work; Session B switches to personal.
                sw_a = await _rpc(
                    client,
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {"name": "vault_switch", "arguments": {"name": "work"}},
                    },
                    sid=sid_a,
                )
                assert sw_a.status_code == 200
                sw_b = await _rpc(
                    client,
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {"name": "vault_switch", "arguments": {"name": "personal"}},
                    },
                    sid=sid_b,
                )
                assert sw_b.status_code == 200

                # Concurrent/interleaved reads see their own session's vault.
                read_a = await _rpc(
                    client,
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {"name": "read_note", "arguments": {"path": "Who.md"}},
                    },
                    sid=sid_a,
                )
                read_b = await _rpc(
                    client,
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {"name": "read_note", "arguments": {"path": "Who.md"}},
                    },
                    sid=sid_b,
                )
                assert "WORK-DATA" in json.dumps(read_a.json())
                assert "PERSONAL-DATA" in json.dumps(read_b.json())
    finally:
        reg.stop_all()


def test_cli_defaults_to_stdio_and_bind_guard() -> None:
    assert _parse_mcp_args([]).transport is None
    parsed = _parse_mcp_args(["--transport", "streamable-http", "--port", "9001", "--path", "/api/mcp"])
    assert parsed.transport == "streamable-http"
    assert parsed.port == 9001
    assert parsed.path == "/api/mcp"

    with pytest.raises(ConfigurationError):
        validate_bind_host("0.0.0.0", auth_enabled=True, allow_remote=False)
