"""Tests for MCP resources, prompts, traversal safety, size caps, and prompt tool anti-drift (Prompt 11)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from obsidian_mcp.config import ObsidianMCPSettings, VaultConfig
from obsidian_mcp.errors import ApplicationError
from obsidian_mcp.permissions import PermissionProfile
from obsidian_mcp.server import create_server
from obsidian_mcp.tools.core import register_core_tools
from obsidian_mcp.tools.knowledge import register_knowledge_tools
from obsidian_mcp.tools.plugins import register_plugin_tools
from obsidian_mcp.tools.resources import MAX_RESOURCE_NOTE_BYTES, MAX_RESOURCE_TAGS
from obsidian_mcp.vault.registry import VaultRegistry

_TOOL_NAME_RE = re.compile(r"`([a-z][a-z0-9]*(?:_[a-z0-9]+)+)`")


def _build(tmp_path: Path, *, profile: PermissionProfile = PermissionProfile.READ_ONLY):
    settings = ObsidianMCPSettings(vault_path=tmp_path, permission_profile=profile)
    return create_server(
        settings,
        tool_registrars=(register_core_tools, register_knowledge_tools, register_plugin_tools),
    )


async def test_resources_list_read_caps_and_read_only_profile(tmp_path: Path) -> None:
    (tmp_path / "Hello.md").write_text("# Hello\nWorld\n", encoding="utf-8")
    (tmp_path / "Sub").mkdir()
    (tmp_path / "Sub" / "Deep.md").write_text("---\ntags: [alpha, beta]\n---\nDeep body\n", encoding="utf-8")
    (tmp_path / "Big.md").write_text("A" * (MAX_RESOURCE_NOTE_BYTES + 5000), encoding="utf-8")

    # Many tags to verify cap
    many = " ".join(f"#tag{i:03d}" for i in range(MAX_RESOURCE_TAGS + 25))
    (tmp_path / "Tags.md").write_text(many + "\n", encoding="utf-8")

    # Forbidden internal files
    (tmp_path / ".obsidian").mkdir()
    (tmp_path / ".obsidian" / "secret.json").write_text('{"k":"v"}', encoding="utf-8")
    (tmp_path / ".trash").mkdir()
    (tmp_path / ".trash" / "old.md").write_text("trashed", encoding="utf-8")

    server = _build(tmp_path, profile=PermissionProfile.READ_ONLY)
    resources = await server.list_resources()
    templates = await server.list_resource_templates()
    assert any(str(r.uri) == "obsidian://vaults" for r in resources)
    tmpl_uris = {t.uriTemplate for t in templates}
    assert "obsidian://{vault}/note/{path}" in tmpl_uris
    assert "obsidian://{vault}/tags" in tmpl_uris

    vaults_res = await server.read_resource("obsidian://vaults")
    vaults_data = json.loads(vaults_res[0].content)
    assert vaults_data["multi"] is False
    assert vaults_data["vaults"][0]["name"] == "default"

    note_res = await server.read_resource("obsidian://default/note/Hello.md")
    assert "# Hello" in note_res[0].content

    # Percent-encoded nested path
    deep_res = await server.read_resource("obsidian://default/note/Sub%2FDeep.md")
    assert "Deep body" in deep_res[0].content

    # Size cap on large note
    big_res = await server.read_resource("obsidian://default/note/Big.md")
    assert "truncated:" in big_res[0].content
    assert len(big_res[0].content) < MAX_RESOURCE_NOTE_BYTES + 500

    # Tag count cap
    tags_res = await server.read_resource("obsidian://default/tags")
    tags_data = json.loads(tags_res[0].content)
    assert len(tags_data["tags"]) == MAX_RESOURCE_TAGS
    assert tags_data["truncated"] is True


async def test_resource_rejects_traversal_and_internal_paths(tmp_path: Path) -> None:
    (tmp_path / ".obsidian").mkdir()
    (tmp_path / ".obsidian" / "app.json").write_text("{}", encoding="utf-8")
    (tmp_path / ".trash").mkdir()
    (tmp_path / ".trash" / "gone.md").write_text("nope", encoding="utf-8")
    server = _build(tmp_path)

    for bad_uri in (
        "obsidian://default/note/..%2Fsecret.md",
        "obsidian://default/note/.obsidian%2Fapp.json",
        "obsidian://default/note/.trash%2Fgone.md",
        "obsidian://default/note/C%3A%2FWindows%2Fwin.ini",
        "obsidian://nonexistent/note/Hello.md",
    ):
        with pytest.raises(
            (ValueError, ApplicationError),
            match=r"(hidden|internal|traversal|relative|outside|Unknown)",
        ):
            await server.read_resource(bad_uri)


async def test_multi_vault_resource_selection(tmp_path: Path) -> None:
    v1, v2 = tmp_path / "v1", tmp_path / "v2"
    v1.mkdir()
    v2.mkdir()
    (v1 / "Info.md").write_text("from v1", encoding="utf-8")
    (v2 / "Info.md").write_text("from v2", encoding="utf-8")

    settings = ObsidianMCPSettings(vaults=f"work={v1};personal={v2}", _env_file=None)
    reg = VaultRegistry([VaultConfig(name="work", path=v1), VaultConfig(name="personal", path=v2)])
    server = create_server(
        settings,
        tool_registrars=(register_core_tools,),
        vault_registry=reg,
    )

    try:
        v_list = json.loads((await server.read_resource("obsidian://vaults"))[0].content)
        assert v_list["multi"] is True
        assert {v["name"] for v in v_list["vaults"]} == {"work", "personal"}

        r1 = await server.read_resource("obsidian://work/note/Info.md")
        r2 = await server.read_resource("obsidian://personal/note/Info.md")
        assert "from v1" in r1[0].content
        assert "from v2" in r2[0].content
    finally:
        reg.stop_all()


async def test_prompts_render_and_anti_drift_tool_names(tmp_path: Path) -> None:
    server = _build(tmp_path)
    registered_tools = {t.name for t in await server.list_tools()}
    prompts = await server.list_prompts()
    prompt_names = {p.name for p in prompts}
    assert prompt_names == {
        "daily_review",
        "weekly_synthesis",
        "inbox_triage",
        "find_orphans",
        "moc_for_topic",
        "vault_health_check",
    }

    sample_args: dict[str, dict[str, str]] = {
        "daily_review": {"date": "2026-12-26"},
        "weekly_synthesis": {"date": "2026-12-26"},
        "inbox_triage": {"folder": "Inbox"},
        "find_orphans": {},
        "moc_for_topic": {"topic": "Python"},
        "vault_health_check": {},
    }

    for name, args in sample_args.items():
        rendered = await server.get_prompt(name, args)
        text = "\n".join(str(m.content.text) for m in rendered.messages)
        assert len(text) > 20
        referenced = set(_TOOL_NAME_RE.findall(text))
        assert referenced, f"Prompt {name!r} should reference at least one tool"
        missing = referenced - registered_tools
        assert not missing, f"Prompt {name!r} references unknown tool(s): {sorted(missing)}"
