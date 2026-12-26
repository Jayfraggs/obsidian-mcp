"""Tests for surgical YAML frontmatter property editing and tag tools (Prompt 07)."""

from __future__ import annotations

from pathlib import Path

import pytest

from obsidian_mcp.errors import ConflictError, VaultOperationError
from obsidian_mcp.permissions import PermissionAction, PermissionProfile, PermissionService
from obsidian_mcp.vault.properties import (
    coerce_tags_list,
    is_valid_tag,
    rename_tag_in_text,
)
from obsidian_mcp.vault.service import VaultService


def test_surgical_set_and_delete_preserves_comments_order_quotes_and_multiline(tmp_path: Path) -> None:
    original = (
        "---\n"
        "# header comment\n"
        'title: "Keep My Quotes"\n'
        "status: draft\n"
        "summary: |\n"
        "  line one\n"
        "  line two\n"
        "---\n"
        "# Body Heading\n"
        "Body text.\n"
    )
    svc = VaultService(tmp_path)
    svc.create_note("Note.md", original)

    res = svc.set_properties("Note.md", {"status": "published", "priority": 2})
    assert res["reformatted"] is False
    updated = (tmp_path / "Note.md").read_text(encoding="utf-8")
    assert "# header comment" in updated
    assert 'title: "Keep My Quotes"' in updated
    assert "summary: |\n  line one\n  line two\n" in updated
    assert "status: published" in updated
    assert "priority: 2" in updated
    assert updated.index('title: "Keep My Quotes"') < updated.index("status: published")

    # Delete preserves comments and unrelated keys
    del_res = svc.delete_properties("Note.md", ["priority"])
    assert del_res["removed"] == ["priority"]
    after_del = (tmp_path / "Note.md").read_text(encoding="utf-8")
    assert "# header comment" in after_del
    assert "priority:" not in after_del
    assert 'title: "Keep My Quotes"' in after_del

    # merge=False replaces frontmatter and flags reformatted when comments existed
    rep = svc.set_properties("Note.md", {"only": "this"}, merge=False)
    assert rep["reformatted"] is True
    assert svc.get_properties("Note.md")["properties"] == {"only": "this"}


def test_invalid_yaml_raises_and_leaves_file_untouched(tmp_path: Path) -> None:
    broken = "---\ntitle: [unclosed\n---\nBody\n"
    svc = VaultService(tmp_path)
    (tmp_path / "Broken.md").write_text(broken, encoding="utf-8")

    with pytest.raises(VaultOperationError, match="invalid YAML"):
        svc.get_properties("Broken.md")
    with pytest.raises(VaultOperationError, match="invalid YAML"):
        svc.set_properties("Broken.md", {"a": 1})
    assert (tmp_path / "Broken.md").read_text(encoding="utf-8") == broken


def test_expected_version_checked_on_property_and_tag_writes(tmp_path: Path) -> None:
    svc = VaultService(tmp_path)
    v1 = svc.create_note("Doc.md", "---\ntags: [one]\n---\nHello\n")["version"]
    (tmp_path / "Doc.md").write_text("---\ntags: [changed]\n---\nHello\n", encoding="utf-8")

    with pytest.raises(ConflictError):
        svc.set_properties("Doc.md", {"a": 1}, expected_version=v1)
    with pytest.raises(ConflictError):
        svc.delete_properties("Doc.md", ["tags"], expected_version=v1)
    with pytest.raises(ConflictError):
        svc.add_tags("Doc.md", ["two"], expected_version=v1)
    with pytest.raises(ConflictError):
        svc.remove_tags("Doc.md", ["changed"], expected_version=v1)


def test_tag_validation_coercion_nested_and_code_exclusions(tmp_path: Path) -> None:
    assert is_valid_tag("project/alpha") is True
    assert is_valid_tag("#work_2026") is True
    assert is_valid_tag("1234") is False
    assert is_valid_tag("2026/01") is False
    assert coerce_tags_list("alpha, beta gamma") == ["alpha", "beta", "gamma"]
    assert coerce_tags_list(["#one", "two"]) == ["one", "two"]

    svc = VaultService(tmp_path)
    svc.create_note("A.md", "---\ntags: work, work/client\n---\n# Heading\nInline #Alpha/Sub.\n")
    svc.create_note("B.md", "Code `#Alpha` and fence:\n```\n#Alpha\n```\nComment %% #Alpha %%\n")
    svc.create_note("C.md", "Just #beta and #12345 numeric.\n")

    assert svc.find_notes_by_tag("alpha", include_nested=True) == ["A.md"]
    assert svc.find_notes_by_tag("alpha", include_nested=False) == []
    assert svc.find_notes_by_tag("WORK", include_nested=True) == ["A.md"]

    tag_counts = {item["tag"].lower(): item["count"] for item in svc.list_tags(min_count=1, nested=True)}
    assert tag_counts["work"] == 1
    assert tag_counts["work/client"] == 1
    assert tag_counts["alpha"] == 1
    assert tag_counts["alpha/sub"] == 1
    assert "12345" not in tag_counts


def test_add_remove_and_rename_tag_with_dry_run_and_skip_rules(tmp_path: Path) -> None:
    svc = VaultService(tmp_path)
    svc.create_note(
        "A.md",
        "---\n# keep comment\ntags:\n  - old\n  - old/child\n---\nSee #OLD and #Old/Leaf and `#old`.\n",
    )
    svc.create_note("Locked.md", "---\nstatus: locked\ntags: [old]\n---\n#old\n")

    # Add/remove dedupes case-insensitively
    added = svc.add_tags("A.md", ["OLD", "fresh"])
    assert added["added"] == ["fresh"]
    assert "fresh" in added["tags"]
    removed = svc.remove_tags("A.md", ["FRESH"])
    assert removed["removed"] == ["fresh"]
    assert "fresh" not in removed["tags"]

    rules = [{"type": "frontmatter", "value": "status: locked"}]
    # dry_run defaults to True -> no writes
    preview = svc.rename_tag("old", "new", exception_rules=rules)
    assert preview["dry_run"] is True
    assert preview["updated"] == [{"path": "A.md", "frontmatter_count": 2, "inline_count": 2}]
    assert len(preview["skipped"]) == 1 and preview["skipped"][0]["path"] == "Locked.md"
    assert "#OLD" in (tmp_path / "A.md").read_text(encoding="utf-8")

    # Real rename
    real = svc.rename_tag("old", "new", dry_run=False, exception_rules=rules)
    assert real["dry_run"] is False
    a_text = (tmp_path / "A.md").read_text(encoding="utf-8")
    assert "# keep comment" in a_text
    assert "See #new and #new/Leaf and `#old`." in a_text
    assert "#old" in (tmp_path / "Locked.md").read_text(encoding="utf-8")

    # Pure unit check: numeric target rejected
    with pytest.raises(VaultOperationError):
        rename_tag_in_text("#old", "old", "123")


def test_properties_and_tags_permissions() -> None:
    ro = PermissionService(PermissionProfile.READ_ONLY)
    for act in (PermissionAction.GET_PROPERTIES, PermissionAction.LIST_TAGS, PermissionAction.FIND_NOTES_BY_TAG):
        assert ro.is_allowed(act) is True
    for act in (
        PermissionAction.SET_PROPERTIES,
        PermissionAction.DELETE_PROPERTIES,
        PermissionAction.ADD_TAGS,
        PermissionAction.REMOVE_TAGS,
        PermissionAction.RENAME_TAG,
    ):
        assert ro.is_allowed(act) is False

    sw = PermissionService(PermissionProfile.SAFE_WRITE)
    for act in (
        PermissionAction.SET_PROPERTIES,
        PermissionAction.DELETE_PROPERTIES,
        PermissionAction.ADD_TAGS,
        PermissionAction.REMOVE_TAGS,
        PermissionAction.RENAME_TAG,
    ):
        assert sw.is_allowed(act) is True
