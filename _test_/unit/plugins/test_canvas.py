"""Tests for JSON Canvas 1.0 validation, layouts, CanvasService, and note-tool guard (Prompt 09)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from obsidian_mcp.config import ObsidianMCPSettings
from obsidian_mcp.errors import NoteAlreadyExistsError, VaultOperationError
from obsidian_mcp.permissions import PermissionAction, PermissionProfile, PermissionService
from obsidian_mcp.plugins.canvas import (
    CanvasService,
    is_canvas_path,
    layout_grid,
    layout_radial,
    validate_canvas,
)
from obsidian_mcp.server import create_server
from obsidian_mcp.tools.annotations import get_tool_annotations
from obsidian_mcp.tools.core import register_core_tools
from obsidian_mcp.vault.service import VaultService


def test_validate_canvas_spec_example_and_repairs() -> None:
    spec_doc = {
        "nodes": [
            {
                "id": "0000000000000001",
                "type": "text",
                "text": "Hello",
                "x": 0,
                "y": 0,
                "width": 200,
                "height": 100,
                "color": "1",
            },
            {
                "id": "0000000000000002",
                "type": "file",
                "file": "Note.md",
                "subpath": "#Intro",
                "x": 300,
                "y": 0,
                "width": 250,
                "height": 150,
                "color": "#ff5500",
            },
            {
                "id": "0000000000000003",
                "type": "link",
                "url": "https://jsoncanvas.org",
                "x": 0,
                "y": 200,
                "width": 200,
                "height": 80,
            },
            {
                "id": "0000000000000004",
                "type": "group",
                "label": "Group",
                "backgroundStyle": "cover",
                "x": -20,
                "y": -20,
                "width": 600,
                "height": 340,
            },
        ],
        "edges": [
            {
                "id": "aaaaaaaaaaaaaaaa",
                "fromNode": "0000000000000001",
                "toNode": "0000000000000002",
                "fromSide": "right",
                "toSide": "left",
                "fromEnd": "none",
                "toEnd": "arrow",
                "label": "leads to",
            }
        ],
    }
    doc, repairs = validate_canvas(spec_doc, repair=False)
    assert len(doc.nodes) == 4
    assert len(doc.edges) == 1
    assert repairs == []

    # Unambiguous repair: missing top-level edges, missing id, exact float coords
    repaired_doc, did = validate_canvas(
        {"nodes": [{"type": "text", "text": "Hi", "x": 10.0, "y": 20.0, "width": 100, "height": 50}]},
        repair=True,
    )
    assert len(repaired_doc.nodes) == 1
    assert len(repaired_doc.nodes[0].id) == 16
    assert repaired_doc.nodes[0].x == 10
    assert did


@pytest.mark.parametrize(
    "bad_canvas",
    [
        "not json{",
        "[]",
        {
            "nodes": [{"id": "short", "type": "text", "text": "x", "x": 0, "y": 0, "width": 10, "height": 10}],
            "edges": [],
        },
        {
            "nodes": [
                {"id": "0000000000000001", "type": "text", "text": "x", "x": 1.5, "y": 0, "width": 10, "height": 10}
            ],
            "edges": [],
        },
        {
            "nodes": [
                {"id": "0000000000000001", "type": "text", "text": "x", "x": 0, "y": 0, "width": 0, "height": 10}
            ],
            "edges": [],
        },
        {
            "nodes": [
                {
                    "id": "0000000000000001",
                    "type": "text",
                    "text": "x",
                    "x": 0,
                    "y": 0,
                    "width": 10,
                    "height": 10,
                    "color": "9",
                }
            ],
            "edges": [],
        },
        {
            "nodes": [
                {
                    "id": "0000000000000001",
                    "type": "file",
                    "file": "a.md",
                    "subpath": "NoHash",
                    "x": 0,
                    "y": 0,
                    "width": 10,
                    "height": 10,
                }
            ],
            "edges": [],
        },
        {
            "nodes": [{"id": "0000000000000001", "type": "unknown", "x": 0, "y": 0, "width": 10, "height": 10}],
            "edges": [],
        },
        {
            "nodes": [
                {"id": "0000000000000001", "type": "text", "text": "a", "x": 0, "y": 0, "width": 10, "height": 10},
                {"id": "0000000000000001", "type": "text", "text": "b", "x": 20, "y": 0, "width": 10, "height": 10},
            ],
            "edges": [],
        },
        {
            "nodes": [
                {"id": "0000000000000001", "type": "text", "text": "a", "x": 0, "y": 0, "width": 10, "height": 10}
            ],
            "edges": [{"id": "bbbbbbbbbbbbbbbb", "fromNode": "0000000000000001", "toNode": "0000000000000099"}],
        },
    ],
)
def test_validate_canvas_rejects_malformed(bad_canvas: object) -> None:
    with pytest.raises(VaultOperationError):
        validate_canvas(bad_canvas if isinstance(bad_canvas, (str, dict)) else json.dumps(bad_canvas), repair=True)


def test_grid_layout_has_no_overlap_and_radial_is_valid() -> None:
    paths = [f"Note{i}.md" for i in range(10)]
    grid_nodes = layout_grid(paths)
    assert len(grid_nodes) == 10
    for i, a in enumerate(grid_nodes):
        for b in grid_nodes[i + 1 :]:
            disjoint = (
                a.x + a.width <= b.x
                or b.x + b.width <= a.x
                or a.y + a.height <= b.y
                or b.y + b.height <= a.y
            )
            assert disjoint, f"Grid overlap between {a} and {b}"

    radial_nodes = layout_radial(paths)
    assert len(radial_nodes) == 10
    doc, _ = validate_canvas({"nodes": [n.model_dump(exclude_none=True) for n in radial_nodes], "edges": []})
    assert len(doc.nodes) == 10


def test_canvas_service_crud_and_permissions(tmp_path: Path) -> None:
    assert is_canvas_path("Map.canvas") is True
    assert is_canvas_path("Map.md") is False

    svc = VaultService(tmp_path)
    canvas = CanvasService(svc)

    created = canvas.create(
        "Map.canvas",
        nodes=[{"type": "text", "text": "A", "x": 0, "y": 0, "width": 200, "height": 100}],
    )
    n1 = created["canvas"]["nodes"][0]["id"]

    with pytest.raises(NoteAlreadyExistsError):
        canvas.create("Map.canvas", nodes=[])

    added = canvas.add_node(
        "Map.canvas",
        {"type": "file", "file": "Note.md", "x": 300, "y": 0, "width": 200, "height": 100},
    )
    n2 = added["node"]["id"]

    edge = canvas.add_edge("Map.canvas", {"fromNode": n1, "toNode": n2, "toEnd": "arrow"})
    assert edge["edge"]["fromNode"] == n1

    read = canvas.read("Map.canvas")
    assert len(read["canvas"]["nodes"]) == 2
    assert len(read["canvas"]["edges"]) == 1

    from_notes = canvas.from_notes("Notes.canvas", ["A.md", "B.md", "C.md"], layout="grid")
    assert len(from_notes["canvas"]["nodes"]) == 3

    ro = PermissionService(PermissionProfile.READ_ONLY)
    assert ro.is_allowed(PermissionAction.CANVAS_READ) is True
    assert ro.is_allowed(PermissionAction.CANVAS_WRITE) is False
    assert get_tool_annotations("canvas_read").readOnlyHint is True
    assert get_tool_annotations("canvas_create").readOnlyHint is False


async def test_note_tools_guard_canvas_writes(tmp_path: Path) -> None:
    settings = ObsidianMCPSettings(vault_path=tmp_path)
    server = create_server(settings, tool_registrars=(register_core_tools,))

    with pytest.raises(Exception, match="Invalid"):
        await server.call_tool("create_note", {"path": "Bad.canvas", "content": "{not json"})

    await server.call_tool(
        "create_note",
        {
            "path": "Good.canvas",
            "content": json.dumps(
                {"nodes": [{"type": "text", "text": "ok", "x": 0, "y": 0, "width": 100, "height": 50}]}
            ),
        },
    )
    assert (tmp_path / "Good.canvas").exists()

    with pytest.raises(Exception, match="cannot edit .canvas"):
        await server.call_tool("append_note", {"path": "Good.canvas", "content": "boom"})
    with pytest.raises(Exception, match="cannot edit .canvas"):
        await server.call_tool("str_replace_note", {"path": "Good.canvas", "old_str": "ok", "new_str": "no"})
