"""Comprehensive tests for link-aware rename and move (Prompt 03)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from obsidian_mcp.adapters.base import ObsidianAdapter, RawNote
from obsidian_mcp.errors import NoteAlreadyExistsError, PartialOperationError
from obsidian_mcp.permissions import PermissionAction, PermissionProfile, PermissionService
from obsidian_mcp.vault.links import rewrite_links_in_text
from obsidian_mcp.vault.service import VaultService


def test_rewrite_all_wikilink_forms_and_embeds() -> None:
    content = "\n".join([
        "---",
        'related: "[[Old Note]]"',
        "---",
        "Plain [[Old Note]] and case [[old note]].",
        "Alias [[Old Note|Display]] and table [[Old Note\\|Escaped]].",
        "Heading [[Old Note#Section 1]] and block [[Old Note#^blk-42]].",
        "Both [[Old Note#Section 1|See here]].",
        "Qualified [[Folder/Old Note]] and ext [[Folder/Old Note.md]].",
        "Embed ![[Old Note]] and qualified embed ![[Folder/Old Note#Top|Pic]].",
        "Unrelated [[Other Note]].",
    ])
    res = rewrite_links_in_text(
        content,
        old_path="Folder/Old Note.md",
        new_path="Folder/New Café.md",
        source_path="Index.md",
    )
    assert res.count == 12
    assert res.ambiguous_count == 0
    assert 'related: "[[New Café]]"' in res.content
    assert "Plain [[New Café]] and case [[New Café]]." in res.content
    assert "Alias [[New Café|Display]] and table [[New Café\\|Escaped]]." in res.content
    assert "Heading [[New Café#Section 1]] and block [[New Café#^blk-42]]." in res.content
    assert "Both [[New Café#Section 1|See here]]." in res.content
    assert "Qualified [[Folder/New Café]] and ext [[Folder/New Café.md]]." in res.content
    assert "Embed ![[New Café]] and qualified embed ![[Folder/New Café#Top|Pic]]." in res.content
    assert "Unrelated [[Other Note]]." in res.content


def test_rewrite_markdown_links_and_url_encoding() -> None:
    content = "\n".join([
        "Bare [a](Old%20Note.md)",
        "Qualified [b](Folder/Old%20Note.md#Intro)",
        "Angle [c](<Folder/Old Note.md>)",
        "Relative [d](../Folder/Old%20Note.md)",
        "Embed ![pic](Folder/Old%20Note.md)",
        "External [ext](https://example.com/Folder/Old%20Note.md)",
    ])
    res = rewrite_links_in_text(
        content,
        old_path="Folder/Old Note.md",
        new_path="Archive/New Note.md",
        source_path="Sub/Source.md",
    )
    assert res.count == 5
    assert "[a](New%20Note.md)" in res.content
    assert "[b](Archive/New%20Note.md#Intro)" in res.content
    assert "[c](<Archive/New Note.md>)" in res.content
    assert "[d](../Archive/New%20Note.md)" in res.content
    assert "![pic](Archive/New%20Note.md)" in res.content
    assert "[ext](https://example.com/Folder/Old%20Note.md)" in res.content


def test_rewrite_skips_code_fences_inline_code_and_comments() -> None:
    content = "\n".join([
        "Real [[Old]].",
        "Inline `[[Old]]` and double `` `[[Old]]` ``.",
        "Comment %% [[Old]] and [x](Old.md) %%.",
        "```markdown",
        "[[Old]]",
        "[x](Old.md)",
        "```",
        "~~~",
        "![[Old]]",
        "~~~",
        "After [[Old]].",
    ])
    res = rewrite_links_in_text(content, old_path="Old.md", new_path="New.md")
    assert res.count == 2
    assert res.content.startswith("Real [[New]].\n")
    assert "Inline `[[Old]]` and double `` `[[Old]]` ``." in res.content
    assert "Comment %% [[Old]] and [x](Old.md) %%." in res.content
    assert "```markdown\n[[Old]]\n[x](Old.md)\n```" in res.content
    assert "~~~\n![[Old]]\n~~~" in res.content
    assert res.content.endswith("After [[New]].")


def test_move_same_stem_only_rewrites_path_qualified_links() -> None:
    content = "Stem [[Idea]] and qualified [[Inbox/Idea]] and md [m](Inbox/Idea.md)."
    res = rewrite_links_in_text(content, old_path="Inbox/Idea.md", new_path="Archive/Idea.md")
    assert res.count == 2
    assert res.ambiguous_count == 0
    assert res.content == "Stem [[Idea]] and qualified [[Archive/Idea]] and md [m](Archive/Idea.md)."


def test_ambiguous_stem_skips_stem_only_but_rewrites_qualified() -> None:
    content = "Ambig [[Dup]] and qual [[A/Dup]] and md [m](A/Dup.md)."
    res = rewrite_links_in_text(
        content,
        old_path="A/Dup.md",
        new_path="A/Renamed.md",
        stem_ambiguous=True,
    )
    assert res.count == 2
    assert res.ambiguous_count == 1
    assert res.content == "Ambig [[Dup]] and qual [[A/Renamed]] and md [m](A/Renamed.md)."


def test_service_rename_dry_run_matches_real_run_and_updates_index(tmp_path: Path) -> None:
    svc = VaultService(tmp_path)
    svc.create_note("Docs/Alpha.md", "# Alpha\n")
    svc.create_note("Linker1.md", "See [[Alpha]] and [md](Docs/Alpha.md).\n")
    svc.create_note("Locked.md", "---\nstatus: locked\n---\nKeep [[Alpha]].\n")
    svc.start()
    try:
        rules = [{"type": "frontmatter", "value": "status: locked"}]
        preview = svc.rename_note("Docs/Alpha.md", "Beta", dry_run=True, exception_rules=rules)
        assert (tmp_path / "Docs" / "Alpha.md").exists()
        assert not (tmp_path / "Docs" / "Beta.md").exists()
        assert "[[Alpha]]" in (tmp_path / "Linker1.md").read_text(encoding="utf-8")

        real = svc.rename_note("Docs/Alpha.md", "Beta", dry_run=False, exception_rules=rules)
        assert real == preview
        assert real["from"] == "Docs/Alpha.md"
        assert real["to"] == "Docs/Beta.md"
        assert real["links_updated"] == [{"path": "Linker1.md", "count": 2}]
        assert len(real["skipped"]) == 1 and real["skipped"][0]["path"] == "Locked.md"
        assert real["ambiguous"] == []

        assert (tmp_path / "Linker1.md").read_text(encoding="utf-8") == "See [[Beta]] and [md](Docs/Beta.md).\n"
        assert "[[Alpha]]" in (tmp_path / "Locked.md").read_text(encoding="utf-8")
        assert svc.find_backlinks("Docs/Beta.md") == ["Linker1.md"]
    finally:
        svc.stop()


def test_service_rename_reports_ambiguous_stems(tmp_path: Path) -> None:
    svc = VaultService(tmp_path)
    svc.create_note("A/Note.md", "a")
    svc.create_note("B/Note.md", "b")
    svc.create_note("Ref.md", "[[Note]] and [[A/Note]]")

    res = svc.rename_note("A/Note.md", "Unique")
    assert res["links_updated"] == [{"path": "Ref.md", "count": 1}]
    assert len(res["ambiguous"]) == 1 and res["ambiguous"][0]["path"] == "Ref.md"
    assert (tmp_path / "Ref.md").read_text(encoding="utf-8") == "[[Note]] and [[A/Unique]]"


def test_service_rename_preserves_crlf_and_unicode(tmp_path: Path) -> None:
    svc = VaultService(tmp_path)
    svc.create_note("Café.md", "hello")
    ref = tmp_path / "CRLF Ref.md"
    ref.write_bytes(b"line1\r\nSee [[Caf\xc3\xa9]]!\r\n")

    svc.rename_note("Café.md", "Thé Vert")
    assert ref.read_bytes() == "line1\r\nSee [[Thé Vert]]!\r\n".encode()


def test_service_rename_to_existing_fails_without_touching_links(tmp_path: Path) -> None:
    svc = VaultService(tmp_path)
    svc.create_note("Old.md", "old")
    svc.create_note("Exists.md", "exists")
    svc.create_note("Ref.md", "[[Old]]")

    with pytest.raises(NoteAlreadyExistsError):
        svc.rename_note("Old.md", "Exists")

    assert (tmp_path / "Old.md").exists()
    assert (tmp_path / "Ref.md").read_text(encoding="utf-8") == "[[Old]]"


def test_service_rename_rollback_on_write_failure(tmp_path: Path) -> None:
    svc = VaultService(tmp_path)
    svc.create_note("Target.md", "t")
    svc.create_note("A.md", "[[Target]]")
    svc.create_note("B.md", "[[Target]]")

    real_write = svc._adapter.write_note
    calls = {"n": 0}

    def fail_second(path: str, content: str) -> None:
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError("disk full")
        real_write(path, content)

    svc._adapter.write_note = fail_second  # type: ignore[method-assign]

    with pytest.raises(OSError, match="disk full"):
        svc.rename_note("Target.md", "Moved")

    assert (tmp_path / "Target.md").exists()
    assert not (tmp_path / "Moved.md").exists()
    assert (tmp_path / "A.md").read_text(encoding="utf-8") == "[[Target]]"
    assert (tmp_path / "B.md").read_text(encoding="utf-8") == "[[Target]]"


def test_service_rename_partial_error_when_rollback_fails(tmp_path: Path) -> None:
    svc = VaultService(tmp_path)
    svc.create_note("Target.md", "t")
    svc.create_note("A.md", "[[Target]]")
    svc.create_note("B.md", "[[Target]]")

    real_write = svc._adapter.write_note
    calls = {"n": 0}

    def fail_second_and_rollback(path: str, content: str) -> None:
        calls["n"] += 1
        if calls["n"] >= 2:
            raise OSError("io error")
        real_write(path, content)

    svc._adapter.write_note = fail_second_and_rollback  # type: ignore[method-assign]

    with pytest.raises(PartialOperationError, match="A.md"):
        svc.rename_note("Target.md", "Moved")


def test_service_rename_update_links_false_leaves_links_alone(tmp_path: Path) -> None:
    svc = VaultService(tmp_path)
    svc.create_note("Old.md", "old")
    svc.create_note("Ref.md", "[[Old]]")

    res = svc.rename_note("Old.md", "New", update_links=False)
    assert res["links_updated"] == []
    assert (tmp_path / "Ref.md").read_text(encoding="utf-8") == "[[Old]]"


def test_service_rename_rest_adapter_fallback_scan(tmp_path: Path) -> None:
    store = {
        "Old.md": "# Old",
        "Ref.md": "Link to [[Old]]",
    }
    adapter = MagicMock(spec=ObsidianAdapter)
    adapter.list_files.side_effect = lambda: sorted(store.keys())
    adapter.read_note.side_effect = lambda p: RawNote(path=p, content=store.get(p, ""), exists=p in store)
    adapter.write_note.side_effect = lambda p, c: store.__setitem__(p, c)
    adapter.move_note.side_effect = lambda s, d: store.__setitem__(d, store.pop(s))

    svc = VaultService(tmp_path, adapter=adapter)
    res = svc.rename_note("Old.md", "New")
    assert res["links_updated"] == [{"path": "Ref.md", "count": 1}]
    assert store["Ref.md"] == "Link to [[New]]"
    assert "New.md" in store and "Old.md" not in store


def test_move_and_rename_permissions_remain_admin_only() -> None:
    for profile in (PermissionProfile.READ_ONLY, PermissionProfile.SAFE_WRITE):
        perm = PermissionService(profile)
        assert not perm.is_allowed(PermissionAction.MOVE_NOTE)
        assert not perm.is_allowed(PermissionAction.RENAME_NOTE)
    admin = PermissionService(PermissionProfile.ADMIN)
    assert admin.is_allowed(PermissionAction.MOVE_NOTE)
    assert admin.is_allowed(PermissionAction.RENAME_NOTE)
