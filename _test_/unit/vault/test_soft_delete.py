"""Tests for soft delete (.trash/), list_trash, restore_note, and orphan reporting (Prompt 04)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from obsidian_mcp.adapters.base import ObsidianAdapter, RawNote
from obsidian_mcp.adapters.rest_api import RestApiAdapter
from obsidian_mcp.errors import (
    NoteAlreadyExistsError,
    PartialOperationError,
    VaultOperationError,
    VaultPathError,
)
from obsidian_mcp.permissions import PermissionAction, PermissionProfile, PermissionService
from obsidian_mcp.vault.service import VaultService


def test_soft_delete_and_restore_round_trip_with_orphans(tmp_path: Path) -> None:
    svc = VaultService(tmp_path)
    svc.create_note("Projects/Target.md", "# Target\nBody\n")
    svc.create_note("Linker.md", "See [[Target]]\n")
    svc.start()
    try:
        deleted = svc.delete_note("Projects/Target.md")
        assert deleted == {
            "path": "Projects/Target.md",
            "deleted": True,
            "trashed_to": ".trash/Projects/Target.md",
            "mode": "trash",
            "orphaned_links_from": ["Linker.md"],
        }
        assert not (tmp_path / "Projects" / "Target.md").exists()
        assert (tmp_path / ".trash" / "Projects" / "Target.md").exists()

        # .trash is invisible to list_files, search_notes, and BacklinkIndex
        assert "Projects/Target.md" not in svc.list_files()
        assert all(".trash" not in f for f in svc.list_files())
        assert svc.search_notes("Target") == [{"path": "Linker.md", "score": 100.0, "preview": "See [[Target]]\n"}]
        assert svc.find_backlinks("Projects/Target.md") == ["Linker.md"]

        # list_trash reports the trashed file
        trash_items = svc.list_trash()
        assert len(trash_items) == 1
        assert trash_items[0]["trash_path"] == ".trash/Projects/Target.md"
        assert trash_items[0]["original_path"] == "Projects/Target.md"

        # Restore round-trip
        restored = svc.restore_note(".trash/Projects/Target.md")
        assert restored == {
            "restored_from": ".trash/Projects/Target.md",
            "path": "Projects/Target.md",
            "restored": True,
        }
        assert (tmp_path / "Projects" / "Target.md").read_text(encoding="utf-8") == "# Target\nBody\n"
        assert svc.list_trash() == []
    finally:
        svc.stop()


def test_soft_delete_collision_appends_utc_timestamp(tmp_path: Path) -> None:
    svc = VaultService(tmp_path)
    svc.create_note("Dup.md", "first")
    first = svc.delete_note("Dup.md")
    assert first["trashed_to"] == ".trash/Dup.md"

    svc.create_note("Dup.md", "second")
    second = svc.delete_note("Dup.md")
    assert second["trashed_to"] != ".trash/Dup.md"
    assert second["trashed_to"].startswith(".trash/Dup-")
    assert second["trashed_to"].endswith(".md")
    assert (tmp_path / first["trashed_to"]).read_text(encoding="utf-8") == "first"
    assert (tmp_path / second["trashed_to"]).read_text(encoding="utf-8") == "second"


def test_permanent_delete_mode_unlinks_and_reports_orphans(tmp_path: Path) -> None:
    svc = VaultService(tmp_path, delete_mode="permanent")
    svc.create_note("Gone.md", "bye")
    svc.create_note("Ref.md", "Links to [[Gone]]")

    res = svc.delete_note("Gone.md")
    assert res == {
        "path": "Gone.md",
        "deleted": True,
        "trashed_to": None,
        "mode": "permanent",
        "orphaned_links_from": ["Ref.md"],
    }
    assert not (tmp_path / "Gone.md").exists()
    assert not (tmp_path / ".trash" / "Gone.md").exists()


def test_restore_refuses_overwrite_and_rejects_bad_paths(tmp_path: Path) -> None:
    svc = VaultService(tmp_path)
    svc.create_note("Note.md", "old")
    trashed = svc.delete_note("Note.md")["trashed_to"]

    svc.create_note("Note.md", "new")
    with pytest.raises(NoteAlreadyExistsError):
        svc.restore_note(trashed)
    assert (tmp_path / "Note.md").read_text(encoding="utf-8") == "new"

    with pytest.raises(VaultPathError):
        svc.restore_note("Note.md")
    with pytest.raises(VaultPathError):
        svc.restore_note("../outside.md")
    with pytest.raises(VaultPathError):
        svc.restore_note(trashed, destination=".trash/Other.md")


def test_rest_adapter_trash_delete_and_list_trash_unsupported(tmp_path: Path) -> None:
    store = {"Doc.md": "# Doc", "Ref.md": "[[Doc]]"}
    adapter = MagicMock(spec=ObsidianAdapter)
    adapter.list_files.side_effect = lambda: sorted(store.keys())
    adapter.read_note.side_effect = lambda p: RawNote(path=p, content=store.get(p, ""), exists=p in store)
    adapter.move_note.side_effect = lambda s, d: store.__setitem__(d, store.pop(s))

    svc = VaultService(tmp_path, adapter=adapter)
    deleted = svc.delete_note("Doc.md")
    assert deleted["trashed_to"] == ".trash/Doc.md"
    assert deleted["orphaned_links_from"] == ["Ref.md"]
    assert ".trash/Doc.md" in store and "Doc.md" not in store

    # list_trash clearly reports unsupported on REST adapter
    with pytest.raises(VaultOperationError, match="REST adapter"):
        svc.list_trash()

    # Partial failure during REST trash move propagates PartialOperationError
    real_rest = RestApiAdapter(api_key="secret")
    mock_client = MagicMock()
    real_rest._client = mock_client
    mock_client.get.side_effect = [
        MagicMock(status_code=200, is_success=True, text="hi", content=b"hi"),
        MagicMock(status_code=404, is_success=False, text="", content=b""),
    ]
    mock_client.put.return_value = MagicMock(status_code=204, is_success=True, text="", content=b"")
    mock_client.delete.return_value = MagicMock(status_code=500, is_success=False, text="err", content=b"err")
    with pytest.raises(PartialOperationError):
        real_rest.move_note("Doc.md", ".trash/Doc.md")


def test_rest_adapter_list_files_excludes_trash() -> None:
    adapter = RestApiAdapter(api_key="secret")
    mock_client = MagicMock()
    adapter._client = mock_client
    mock_client.get.return_value = MagicMock(
        status_code=200,
        json=lambda: {
            "files": ["A.md", ".trash/Deleted.md"],
            "folders": ["Notes", ".trash", ".trash/Sub"],
        },
    )
    assert adapter.list_files() == ["A.md"]
    assert adapter.list_folders() == ["Notes"]


def test_trash_permissions() -> None:
    ro = PermissionService(PermissionProfile.READ_ONLY)
    assert ro.is_allowed(PermissionAction.LIST_TRASH) is True
    assert ro.is_allowed(PermissionAction.RESTORE_NOTE) is False

    sw = PermissionService(PermissionProfile.SAFE_WRITE)
    assert sw.is_allowed(PermissionAction.LIST_TRASH) is True
    assert sw.is_allowed(PermissionAction.RESTORE_NOTE) is True

    admin = PermissionService(PermissionProfile.ADMIN)
    assert admin.is_allowed(PermissionAction.DELETE_NOTE) is True
    assert admin.is_allowed(PermissionAction.LIST_TRASH) is True
    assert admin.is_allowed(PermissionAction.RESTORE_NOTE) is True
