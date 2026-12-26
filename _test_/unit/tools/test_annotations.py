"""Tests verifying MCP ToolAnnotations across every registered tool (Prompt 05)."""

from __future__ import annotations

from pathlib import Path

import pytest

from obsidian_mcp.config import ObsidianMCPSettings, VaultConfig
from obsidian_mcp.permissions import READ_ACTIONS
from obsidian_mcp.server import create_server
from obsidian_mcp.tools.annotations import (
    DESTRUCTIVE_TOOLS,
    TOOL_ACTION_MAP,
    AnnotatedToolServer,
    get_tool_annotations,
)
from obsidian_mcp.tools.core import register_core_tools
from obsidian_mcp.tools.knowledge import register_knowledge_tools
from obsidian_mcp.tools.plugins import register_plugin_tools
from obsidian_mcp.vault.registry import VaultRegistry


def _build_full_server(tmp_path: Path, *, multi: bool = False):
    settings = ObsidianMCPSettings(vault_path=tmp_path)
    reg = (
        VaultRegistry([VaultConfig(name="v1", path=tmp_path), VaultConfig(name="v2", path=tmp_path)])
        if multi
        else None
    )
    return create_server(
        settings,
        tool_registrars=(register_core_tools, register_knowledge_tools, register_plugin_tools),
        vault_registry=reg,
    )


async def test_all_registered_tools_have_annotations_and_titles(tmp_path: Path) -> None:
    server = _build_full_server(tmp_path, multi=True)
    tools = await server.list_tools()
    assert len(tools) > 0

    registered_names = {t.name for t in tools}
    assert registered_names == set(TOOL_ACTION_MAP.keys()), (
        f"Mismatch between registered tools and TOOL_ACTION_MAP: "
        f"unmapped={registered_names - set(TOOL_ACTION_MAP.keys())}, "
        f"stale={set(TOOL_ACTION_MAP.keys()) - registered_names}"
    )

    for tool in tools:
        assert tool.title, f"Tool {tool.name!r} missing title"
        assert tool.annotations is not None, f"Tool {tool.name!r} missing annotations"
        assert tool.annotations.readOnlyHint is not None
        assert tool.annotations.destructiveHint is not None
        assert tool.annotations.idempotentHint is not None
        assert tool.annotations.openWorldHint is False


async def test_read_only_hint_matches_permissions_read_actions(tmp_path: Path) -> None:
    server = _build_full_server(tmp_path, multi=True)
    tools = await server.list_tools()

    for tool in tools:
        assert tool.annotations is not None
        action = TOOL_ACTION_MAP[tool.name]
        expected_read_only = action in READ_ACTIONS
        assert tool.annotations.readOnlyHint is expected_read_only, (
            f"Tool {tool.name!r}: readOnlyHint={tool.annotations.readOnlyHint} "
            f"does not match action {action.value!r} in READ_ACTIONS ({expected_read_only})"
        )


async def test_destructive_tools_match_expected_set(tmp_path: Path) -> None:
    server = _build_full_server(tmp_path, multi=True)
    tools = await server.list_tools()

    actual_destructive = {
        t.name for t in tools if t.annotations is not None and t.annotations.destructiveHint is True
    }
    assert actual_destructive == DESTRUCTIVE_TOOLS
    assert DESTRUCTIVE_TOOLS == {
        "delete_note",
        "move_note",
        "rename_note",
        "update_note",
        "str_replace_vault",
        "rename_tag",
    }


def test_single_vault_annotations_and_unmapped_tool_rejected(tmp_path: Path) -> None:
    server = _build_full_server(tmp_path, multi=False)
    assert server is not None

    wrapped = AnnotatedToolServer(server)
    with pytest.raises(KeyError):
        wrapped.tool("unregistered_mystery_tool")

    assert get_tool_annotations("create_note").destructiveHint is False
    assert get_tool_annotations("read_note").readOnlyHint is True
    assert get_tool_annotations("update_note").idempotentHint is True
    assert get_tool_annotations("vault_switch").idempotentHint is True
    assert get_tool_annotations("delete_note").destructiveHint is True
