"""Tests for attachment path safety, binary adapter ops, caps, image return, and orphans (Prompt 09)."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from obsidian_mcp.adapters.rest_api import RestApiAdapter
from obsidian_mcp.config import ObsidianMCPSettings
from obsidian_mcp.errors import NoteAlreadyExistsError, VaultOperationError, VaultPathError
from obsidian_mcp.permissions import PermissionAction, PermissionProfile, PermissionService
from obsidian_mcp.server import create_server
from obsidian_mcp.tools.annotations import get_tool_annotations
from obsidian_mcp.tools.core import register_core_tools
from obsidian_mcp.vault.attachments import extract_embedded_targets, load_attachment_folder
from obsidian_mcp.vault.paths import VaultPathResolver
from obsidian_mcp.vault.service import VaultService

_TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


@pytest.mark.parametrize(
    "bad_path",
    [
        "",
        ".",
        "/",
        "/etc/passwd",
        "//server/share/file.png",
        "C:\\Windows\\System32\\cmd.exe",
        "C:/Windows/System32/cmd.exe",
        "\\\\server\\share\\file.png",
        "../outside.png",
        "sub/../../outside.png",
        "sub\\..\\..\\outside.png",
        "file\x00.png",
    ],
)
def test_resolve_file_path_rejects_traversal_and_absolute(tmp_path: Path, bad_path: str) -> None:
    resolver = VaultPathResolver(tmp_path)
    with pytest.raises(VaultPathError):
        resolver.resolve_file_path(bad_path)


def test_attachment_save_read_caps_allowlist_and_default_folder(tmp_path: Path) -> None:
    obs = tmp_path / ".obsidian"
    obs.mkdir()
    (obs / "app.json").write_text(json.dumps({"attachmentFolderPath": "Assets/Media"}), encoding="utf-8")
    assert load_attachment_folder(tmp_path) == "Assets/Media"

    # Also ignore .obsidian / .trash / temp files in list_attachments
    (tmp_path / ".trash").mkdir()
    (tmp_path / ".trash" / "deleted.png").write_bytes(_TINY_PNG)
    (tmp_path / ".obsidian-mcp-tmp-abc.tmp").write_bytes(b"tmp")
    (tmp_path / "Note.md").write_text("# Note\n", encoding="utf-8")

    svc = VaultService(tmp_path, attachment_max_bytes=512)
    b64 = base64.b64encode(_TINY_PNG).decode()

    saved = svc.save_attachment("pixel.png", b64)
    assert saved["path"] == "Assets/Media/pixel.png"
    assert saved["mime_type"] == "image/png"
    assert saved["overwritten"] is False

    # Refuse overwrite unless explicit
    with pytest.raises(NoteAlreadyExistsError):
        svc.save_attachment("pixel.png", b64)
    over = svc.save_attachment("pixel.png", b64, overwrite=True)
    assert over["overwritten"] is True

    # Reject executable/script extensions
    with pytest.raises(VaultOperationError, match="not allowed"):
        svc.save_attachment("evil.sh", base64.b64encode(b"echo hi").decode())
    with pytest.raises(VaultOperationError, match="not allowed"):
        svc.save_attachment("run.exe", base64.b64encode(b"MZ").decode())

    # Reject oversized payloads
    with pytest.raises(VaultOperationError, match="exceeds maximum"):
        svc.save_attachment("big.png", base64.b64encode(b"x" * 1024).decode())

    # Reject invalid base64
    with pytest.raises(VaultOperationError, match="Invalid base64"):
        svc.save_attachment("bad.png", "not-valid-base64!!!")

    # Read image returns content; non-image returns metadata only
    img_res = svc.read_attachment("Assets/Media/pixel.png")
    assert img_res["is_image"] is True
    assert img_res["content_included"] is True
    assert img_res["data"] == _TINY_PNG

    pdf_bytes = b"%PDF-1.4\n"
    svc.save_attachment("doc.pdf", base64.b64encode(pdf_bytes).decode())
    pdf_res = svc.read_attachment("Assets/Media/doc.pdf")
    assert pdf_res["is_image"] is False
    assert pdf_res["content_included"] is False
    assert "data" not in pdf_res

    # Oversized existing image returns metadata only
    (tmp_path / "Assets" / "Media" / "huge.png").write_bytes(b"\x89PNG" + b"0" * 1000)
    huge_res = svc.read_attachment("Assets/Media/huge.png")
    assert huge_res["is_image"] is True
    assert huge_res["content_included"] is False
    assert "exceeds max limit" in huge_res["reason"]

    # Listings exclude .obsidian, .trash, .md, and temp files
    listed = svc.list_attachments()
    assert listed == [
        "Assets/Media/doc.pdf",
        "Assets/Media/huge.png",
        "Assets/Media/pixel.png",
    ]
    assert svc.list_attachments(ext="pdf") == ["Assets/Media/doc.pdf"]
    assert svc.list_attachments(folder="Assets/Media", ext=".png") == [
        "Assets/Media/huge.png",
        "Assets/Media/pixel.png",
    ]


def test_find_orphan_attachments_ignores_code_and_comments(tmp_path: Path) -> None:
    targets = extract_embedded_targets(
        "![[img1.png|200]] ![alt](sub/img%202.jpg) `![[ignored.png]]`\n"
        "```\n![[fenced.png]]\n```\n%% ![[commented.png]] %%\n"
        "[[board.canvas]] [ext](https://example.com/a.png)\n"
    )
    assert targets == {"img1.png", "sub/img 2.jpg", "board.canvas"}

    svc = VaultService(tmp_path)
    b64 = base64.b64encode(_TINY_PNG).decode()
    svc.save_attachment("used_wiki.png", b64)
    svc.save_attachment("sub/used md.png", b64)
    svc.save_attachment("orphan.png", b64)
    svc.save_attachment("in_code.png", b64)
    svc.create_note(
        "Index.md",
        "![[used_wiki.png]]\n![pic](sub/used%20md.png)\n`![[in_code.png]]`\n",
    )

    assert svc.find_orphan_attachments() == ["in_code.png", "orphan.png"]


async def test_mcp_read_attachment_returns_image_content_and_permissions(tmp_path: Path) -> None:
    (tmp_path / "dot.png").write_bytes(_TINY_PNG)
    (tmp_path / "file.txt").write_text("hello", encoding="utf-8")

    settings = ObsidianMCPSettings(vault_path=tmp_path)
    server = create_server(settings, tool_registrars=(register_core_tools,))
    img_result = await server.call_tool("read_attachment", {"path": "dot.png"})
    contents = img_result[0] if isinstance(img_result, tuple) else img_result
    assert len(contents) == 1
    assert contents[0].type == "image"
    assert contents[0].mimeType == "image/png"

    txt_result = await server.call_tool("read_attachment", {"path": "file.txt"})
    txt_contents = txt_result[0] if isinstance(txt_result, tuple) else txt_result
    assert txt_contents[0].type == "text"
    meta = json.loads(txt_contents[0].text)
    assert meta["content_included"] is False

    ro = PermissionService(PermissionProfile.READ_ONLY)
    assert ro.is_allowed(PermissionAction.LIST_ATTACHMENTS) is True
    assert ro.is_allowed(PermissionAction.READ_ATTACHMENT) is True
    assert ro.is_allowed(PermissionAction.FIND_ORPHAN_ATTACHMENTS) is True
    assert ro.is_allowed(PermissionAction.SAVE_ATTACHMENT) is False
    assert get_tool_annotations("save_attachment").readOnlyHint is False
    assert get_tool_annotations("find_orphan_attachments").readOnlyHint is True

    # REST adapter raises clear unsupported error for list_attachments
    rest = RestApiAdapter(api_key="dummy")
    try:
        with pytest.raises(VaultOperationError, match="not supported"):
            rest.list_attachments()
    finally:
        rest.close()
