"""Tests for atomic writes, line-ending preservation, version tokens, conflicts, and locking."""

from __future__ import annotations

import os
import stat
import threading
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from obsidian_mcp.adapters.filesystem import FilesystemAdapter, _is_excluded
from obsidian_mcp.adapters.rest_api import RestApiAdapter
from obsidian_mcp.errors import ConflictError, PartialOperationError, VaultOperationError
from obsidian_mcp.vault.atomic_io import (
    TEMP_PREFIX,
    TEMP_SUFFIX,
    PathLockRegistry,
    atomic_write_text,
    content_version,
    detect_line_ending,
    is_temp_file,
)
from obsidian_mcp.vault.index import BacklinkIndex, _VaultEventHandler
from obsidian_mcp.vault.service import VaultService


def test_atomic_write_creates_and_replaces_without_leftovers(tmp_path: Path) -> None:
    target = tmp_path / "Folder" / "café note.md"
    written = atomic_write_text(target, "hello\nworld\n")
    assert written == b"hello\nworld\n"
    assert target.read_bytes() == b"hello\nworld\n"
    leftovers = [p for p in target.parent.iterdir() if is_temp_file(p)]
    assert leftovers == []


def test_atomic_write_failure_leaves_original_intact_and_cleans_temp(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "Note.md"
    target.write_bytes(b"original content\n")

    seen_temps: list[Path] = []

    def boom(src: Path, dst: Path) -> None:
        seen_temps.append(Path(src))
        raise OSError("simulated crash before replace")

    monkeypatch.setattr(os, "replace", boom)

    with pytest.raises(OSError, match="simulated crash"):
        atomic_write_text(target, "new content\n")

    assert target.read_bytes() == b"original content\n"
    assert seen_temps, "expected os.replace to be called with a temp file"
    assert seen_temps[0].name.startswith(TEMP_PREFIX)
    assert seen_temps[0].name.endswith(TEMP_SUFFIX)
    assert not seen_temps[0].exists()


def test_atomic_write_preserves_file_mode(tmp_path: Path) -> None:
    target = tmp_path / "Note.md"
    target.write_bytes(b"hello\n")
    os.chmod(target, 0o600)

    atomic_write_text(target, "updated\n")
    if os.name != "nt":
        assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_atomic_write_retries_permission_error_then_succeeds(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "Note.md"
    target.write_bytes(b"old\n")
    real_replace = os.replace
    calls = {"n": 0}

    def flaky_replace(src: Path, dst: Path) -> None:
        calls["n"] += 1
        if calls["n"] < 3:
            raise PermissionError("file busy")
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", flaky_replace)
    atomic_write_text(target, "new\n", max_retries=3, retry_delay=0.001)
    assert calls["n"] == 3
    assert target.read_bytes() == b"new\n"


def test_atomic_write_raises_clear_error_after_permission_retries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "Note.md"
    target.write_bytes(b"old\n")

    def always_locked(src: Path, dst: Path) -> None:
        raise PermissionError("locked by Obsidian")

    monkeypatch.setattr(os, "replace", always_locked)
    with pytest.raises(VaultOperationError, match="locked"):
        atomic_write_text(target, "new\n", max_retries=3, retry_delay=0.001)

    assert target.read_bytes() == b"old\n"
    assert [p for p in tmp_path.iterdir() if is_temp_file(p)] == []


def test_line_ending_preservation_lf_and_crlf(tmp_path: Path) -> None:
    adapter = FilesystemAdapter(tmp_path)
    svc = VaultService(tmp_path, adapter=adapter)

    # New files default to LF
    svc.create_note("LF.md", "a\nb\n")
    assert (tmp_path / "LF.md").read_bytes() == b"a\nb\n"
    assert detect_line_ending(tmp_path / "LF.md") == "\n"

    # Existing CRLF file stays CRLF across update, append, and str_replace
    crlf_path = tmp_path / "CRLF.md"
    crlf_path.write_bytes(b"line1\r\nline2\r\n")
    assert detect_line_ending(crlf_path) == "\r\n"

    read_res = svc.read_note("CRLF.md")
    assert read_res["content"] == "line1\nline2\n"

    upd_res = svc.update_note("CRLF.md", "line1\nline2\nline3\n", expected_version=read_res["version"])
    assert crlf_path.read_bytes() == b"line1\r\nline2\r\nline3\r\n"
    assert upd_res["version"] == svc.read_note("CRLF.md")["version"]

    app_res = svc.append_note("CRLF.md", "line4\n", expected_version=upd_res["version"])
    assert crlf_path.read_bytes() == b"line1\r\nline2\r\nline3\r\nline4\r\n"

    svc.str_replace_note("CRLF.md", "line2", "LINE TWO", expected_version=app_res["version"])
    assert crlf_path.read_bytes() == b"line1\r\nLINE TWO\r\nline3\r\nline4\r\n"


def test_version_conflict_detection_across_mutations(tmp_path: Path) -> None:
    svc = VaultService(tmp_path)
    created = svc.create_note("Note.md", "v1\n")
    v1 = created["version"]
    assert v1.startswith("sha256:")
    assert svc.read_note("Note.md")["version"] == v1

    # Simulate external edit
    (tmp_path / "Note.md").write_bytes(b"external\n")
    v2 = svc.read_note("Note.md")["version"]
    assert v2 != v1

    for fn in [
        lambda: svc.update_note("Note.md", "x\n", expected_version=v1),
        lambda: svc.append_note("Note.md", "x\n", expected_version=v1),
        lambda: svc.str_replace_note("Note.md", "external", "y", expected_version=v1),
        lambda: svc.delete_note("Note.md", expected_version=v1),
        lambda: svc.move_note("Note.md", "Moved.md", expected_version=v1),
        lambda: svc.rename_note("Note.md", "Renamed.md", expected_version=v1),
    ]:
        with pytest.raises(ConflictError, match="Re-read the note and retry"):
            fn()

    # None preserves legacy unchecked behaviour
    svc.update_note("Note.md", "unchecked\n")
    assert (tmp_path / "Note.md").read_bytes() == b"unchecked\n"


def test_rest_adapter_version_and_partial_move_error() -> None:
    adapter = RestApiAdapter(api_key="secret")
    mock_client = MagicMock()
    adapter._client = mock_client

    get_src = MagicMock(status_code=200, is_success=True, text="hello", content=b"hello")
    get_dst = MagicMock(status_code=404, is_success=False, text="", content=b"")
    put_dst = MagicMock(status_code=204, is_success=True, text="", content=b"")
    del_src = MagicMock(status_code=500, is_success=False, text="boom", content=b"boom")

    mock_client.get.side_effect = [get_src, get_dst]
    mock_client.put.return_value = put_dst
    mock_client.delete.return_value = del_src

    assert adapter.read_note("A.md").version == content_version(b"hello")

    mock_client.get.side_effect = [get_src, get_dst]
    with pytest.raises(PartialOperationError) as exc_info:
        adapter.move_note("A.md", "B.md")
    msg = str(exc_info.value)
    assert "A.md" in msg
    assert "B.md" in msg


def test_temp_files_ignored_by_exclude_and_watchdog(tmp_path: Path) -> None:
    tmp_file = tmp_path / f"{TEMP_PREFIX}1234{TEMP_SUFFIX}"
    assert is_temp_file(tmp_file)
    assert _is_excluded(tmp_file, tmp_path)

    idx = MagicMock(spec=BacklinkIndex)
    handler = _VaultEventHandler(idx)

    for meth in ("on_created", "on_deleted", "on_modified"):
        evt = MagicMock(is_directory=False, src_path=str(tmp_file))
        getattr(handler, meth)(evt)

    moved_evt = MagicMock(
        is_directory=False,
        src_path=str(tmp_file),
        dest_path=str(tmp_path / f"{TEMP_PREFIX}5678{TEMP_SUFFIX}"),
    )
    handler.on_moved(moved_evt)

    idx._add_file.assert_not_called()
    idx._remove_file.assert_not_called()
    idx._update_file.assert_not_called()


def test_path_lock_registry_deadlock_free() -> None:
    registry = PathLockRegistry()
    errors: list[Exception] = []

    def worker(a: str, b: str) -> None:
        try:
            for _ in range(50):
                with registry.lock(a, b):
                    pass
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    t1 = threading.Thread(target=worker, args=("A.md", "B.md"))
    t2 = threading.Thread(target=worker, args=("B.md", "A.md"))
    t1.start()
    t2.start()
    t1.join(timeout=5)
    t2.join(timeout=5)
    assert not t1.is_alive() and not t2.is_alive()
    assert errors == []
