"""Tests for daily and periodic notes (Prompt 08)."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import pytest

from obsidian_mcp.errors import ConflictError, NoteNotFoundError, VaultOperationError
from obsidian_mcp.permissions import PermissionAction, PermissionProfile, PermissionService
from obsidian_mcp.tools.annotations import get_tool_annotations
from obsidian_mcp.vault.periodic import (
    append_to_section,
    expand_core_placeholders,
    format_periodic_date,
    load_periodic_config,
    moment_to_strftime,
    parse_iso_date,
)
from obsidian_mcp.vault.service import VaultService


@pytest.mark.parametrize(
    ("fmt", "expected"),
    [
        ("YYYY-MM-DD", "2026-12-26"),
        ("YYYY/MM/YYYY-MM-DD", "2026/12/2026-12-26"),
        ("YY-M-D", "26-12-26"),
        ("YYYY-MM-DD ddd", "2026-12-26 Sat"),
        ("YYYY-MM-DD dddd", "2026-12-26 Saturday"),
        ("GGGG-[W]WW", "2026-W52"),
        ("gggg-[W]ww", "2026-W52"),
        ("YYYY/[Month] MM", "2026/Month 12"),
        ("YYYYMMDD", "20261226"),
        ("MMMM YYYY", "December 2026"),
        ("MMM D", "Dec 26"),
    ],
)
def test_moment_format_conversion_table(fmt: str, expected: str) -> None:
    d = date(2026, 12, 26)
    assert format_periodic_date(d, fmt) == expected


def test_moment_to_strftime_and_unsupported_tokens() -> None:
    assert moment_to_strftime("YYYY-MM-DD [daily]") == "%Y-%m-%d daily"
    assert moment_to_strftime("GGGG-[W]WW [100%]") == "%G-W%V 100%%"

    for bad in ("Q", "Do", "YYYY-QQ", "HH:mm", "YYYY-[unclosed", "YYYY]", ""):
        with pytest.raises(VaultOperationError):
            format_periodic_date(date(2026, 12, 26), bad)

    with pytest.raises(VaultOperationError):
        moment_to_strftime("YYYY-M-D")


def test_parse_iso_date_rejects_natural_language() -> None:
    assert parse_iso_date("2026-05-01") == date(2026, 5, 1)
    for bad in ("today", "yesterday", "2026/05/01", "2026-13-01", "01-05-2026"):
        with pytest.raises(VaultOperationError):
            parse_iso_date(bad)


def test_missing_and_invalid_config_fall_back_to_defaults(tmp_path: Path) -> None:
    cfg = load_periodic_config(tmp_path, "daily")
    assert cfg.source == "default"
    assert cfg.folder == ""
    assert cfg.format == "YYYY-MM-DD"
    assert cfg.template is None

    obs = tmp_path / ".obsidian"
    obs.mkdir()
    (obs / "daily-notes.json").write_text("{not json", encoding="utf-8")
    cfg_invalid = load_periodic_config(tmp_path, "daily")
    assert cfg_invalid.source == "default"

    svc = VaultService(tmp_path)
    with pytest.raises(NoteNotFoundError):
        svc.daily_note_get("2026-12-26")

    created = svc.daily_note_create("2026-12-26")
    assert created["created"] is True
    assert created["path"] == "2026-12-26.md"
    assert created["config_source"] == "default"

    again = svc.daily_note_create("2026-12-26")
    assert again["created"] is False
    assert again["content"] == created["content"]


def test_custom_daily_and_periodic_configs_and_template(tmp_path: Path) -> None:
    obs = tmp_path / ".obsidian"
    obs.mkdir()
    (obs / "daily-notes.json").write_text(
        json.dumps({
            "folder": "Journal/Daily",
            "format": "YYYY/MM/YYYY-MM-DD",
            "template": "Templates/Daily.md",
        }),
        encoding="utf-8",
    )
    pn_dir = obs / "plugins" / "periodic-notes"
    pn_dir.mkdir(parents=True)
    (pn_dir / "data.json").write_text(
        json.dumps({
            "weekly": {"enabled": True, "folder": "Journal/Weekly", "format": "GGGG-[W]WW"},
            "monthly": {"enabled": True, "folder": "Journal/Monthly", "format": "YYYY-MM"},
        }),
        encoding="utf-8",
    )
    tpl_dir = tmp_path / "Templates"
    tpl_dir.mkdir()
    (tpl_dir / "Daily.md").write_text(
        "---\ndate: {{date}}\ntitle: {{title}}\n---\n# {{date:dddd, MMMM DD, YYYY}}\n\n## Log\n",
        encoding="utf-8",
    )

    svc = VaultService(tmp_path)
    daily = svc.daily_note_create("2026-12-26")
    assert daily["path"] == "Journal/Daily/2026/12/2026-12-26.md"
    assert daily["config_source"] == "daily-notes"
    assert "date: 2026-12-26" in daily["content"]
    assert "title: 2026-12-26" in daily["content"]
    assert "# Saturday, December 26, 2026" in daily["content"]

    weekly = svc.periodic_note_create("weekly", "2026-12-26")
    assert weekly["path"] == "Journal/Weekly/2026-W52.md"
    assert weekly["config_source"] == "periodic-notes"

    monthly = svc.periodic_note_create("monthly", "2026-12-26")
    assert monthly["path"] == "Journal/Monthly/2026-12.md"

    # Also verify core {{time}} placeholder directly
    out = expand_core_placeholders(
        "At {{time}} on {{date}} ({{title}})",
        target_date=date(2026, 12, 26),
        title="Note",
        now=datetime(2026, 12, 26, 9, 5),
    )
    assert out == "At 09:05 on 2026-12-26 (Note)"


def test_section_append_existing_missing_code_fence_and_crlf(tmp_path: Path) -> None:
    doc = "# Day\n\n## Notes\nfirst\n```\n## Next\nfake\n```\nsecond\n\n## Next\nend\n"
    updated = append_to_section(doc, "third", section="notes")
    assert updated.index("third") < updated.index("## Next\nend")
    assert updated.index("second") < updated.index("third")

    with_new = append_to_section("# Day\n\nBody\n", "- item", section="Tasks")
    assert "## Tasks\n\n- item\n" in with_new

    # CRLF preservation via VaultService
    svc = VaultService(tmp_path)
    note_path = tmp_path / "2026-12-26.md"
    note_path.write_bytes(b"# 2026-12-26\r\n\r\n## Log\r\n- morning\r\n")

    read_res = svc.daily_note_get("2026-12-26")
    with pytest.raises(ConflictError):
        svc.daily_note_append("- stale", "2026-12-26", section="Log", expected_version="sha256:bad")

    svc.daily_note_append("- afternoon", "2026-12-26", section="Log", expected_version=read_res["version"])
    raw_bytes = note_path.read_bytes()
    assert b"\r\n" in raw_bytes
    assert b"\n" not in raw_bytes.replace(b"\r\n", b"")
    assert b"- afternoon\r\n" in raw_bytes


def test_periodic_notes_templater_delegation_and_permissions(tmp_path: Path) -> None:
    obs = tmp_path / ".obsidian"
    obs.mkdir()
    (obs / "daily-notes.json").write_text(
        json.dumps({"template": "Templates/Tpl.md"}),
        encoding="utf-8",
    )
    tpl_dir = tmp_path / "Templates"
    tpl_dir.mkdir()
    (tpl_dir / "Tpl.md").write_text("# <% tp.file.title %>\n<%* let x = 1; %>\n", encoding="utf-8")

    svc = VaultService(tmp_path)
    res = svc.daily_note_create("2026-12-26")
    assert res["templater_applied"] is True
    assert "# 2026-12-26" in res["content"]
    assert "<%* let x = 1; %>" in res["content"]

    ro = PermissionService(PermissionProfile.READ_ONLY)
    assert ro.is_allowed(PermissionAction.DAILY_NOTE_GET) is True
    assert ro.is_allowed(PermissionAction.DAILY_NOTE_CREATE) is False
    assert ro.is_allowed(PermissionAction.DAILY_NOTE_APPEND) is False

    sw = PermissionService(PermissionProfile.SAFE_WRITE)
    assert sw.is_allowed(PermissionAction.DAILY_NOTE_CREATE) is True
    assert sw.is_allowed(PermissionAction.DAILY_NOTE_APPEND) is True

    assert get_tool_annotations("daily_note_get").readOnlyHint is True
    assert get_tool_annotations("daily_note_create").readOnlyHint is False
    assert get_tool_annotations("daily_note_create").idempotentHint is True
    assert get_tool_annotations("daily_note_append").readOnlyHint is False
    assert get_tool_annotations("daily_note_append").destructiveHint is False
