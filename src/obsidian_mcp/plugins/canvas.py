"""JSON Canvas 1.0 validation, deterministic layouts, and CanvasService.

Spec: https://jsoncanvas.org/spec/1.0/
- Top-level keys: ``nodes`` (ascending z-index) and ``edges``.
- Node types: ``text``, ``file``, ``link``, ``group``.
- Common node fields: ``id``, ``type``, ``x``, ``y``, ``width``, ``height``, optional ``color``.
- Edge fields: ``id``, ``fromNode``, ``toNode``, optional ``fromSide``/``toSide``,
  ``fromEnd``/``toEnd``, ``color``, ``label``.

Project rule (Prompt 09): IDs must be unique 16-char lowercase hex strings,
geometry fields must be integers, ``width``/``height`` must be positive,
colors must be presets ``"1"``–``"6"`` or ``#RRGGBB`` hex, and every edge must
reference existing node IDs.
"""

from __future__ import annotations

import json
import math
import re
import secrets
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from obsidian_mcp.errors import NoteAlreadyExistsError, NoteNotFoundError, VaultOperationError
from obsidian_mcp.vault.service import VaultService

CANVAS_SUFFIX = ".canvas"

GUIDANCE = (
    "Do not hand-write raw .canvas JSON. Use canvas_create, canvas_add_node, "
    "canvas_add_edge, or canvas_from_notes to generate spec-valid JSON Canvas 1.0 files."
)

_HEX_ID_RE = re.compile(r"^[0-9a-f]{16}$")
_COLOR_RE = re.compile(r"^([1-6]|#[0-9a-fA-F]{6})$")

CanvasSide = Literal["top", "right", "bottom", "left"]
CanvasEnd = Literal["none", "arrow"]
BackgroundStyle = Literal["cover", "ratio", "repeat"]
LayoutMode = Literal["grid", "radial"]


def is_canvas_path(path: str) -> bool:
    """Return True if *path* targets an Obsidian ``.canvas`` file."""
    return path.strip().lower().endswith(CANVAS_SUFFIX)


def new_canvas_id() -> str:
    """Generate a random 16-character lowercase hex JSON Canvas ID."""
    return secrets.token_hex(8)


def _check_color(value: str | None) -> str | None:
    if value is None:
        return None
    if not _COLOR_RE.match(value):
        raise ValueError(
            f"Invalid canvas color {value!r}: expected preset '1'..'6' or hex '#RRGGBB'."
        )
    return value


def _check_strict_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Canvas field {field_name!r} must be an integer, got {type(value).__name__}.")
    return value


class _CanvasNodeBase(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    x: int
    y: int
    width: int
    height: int
    color: str | None = None

    @field_validator("id")
    @classmethod
    def _valid_id(cls, v: str) -> str:
        if not _HEX_ID_RE.match(v):
            raise ValueError(f"Invalid node id {v!r}: expected 16 lowercase hex chars.")
        return v

    @field_validator("x", "y", "width", "height", mode="before")
    @classmethod
    def _strict_int(cls, v: Any, info: Any) -> int:
        return _check_strict_int(v, str(info.field_name))

    @field_validator("width", "height")
    @classmethod
    def _positive_size(cls, v: int, info: Any) -> int:
        if v <= 0:
            raise ValueError(f"Canvas field {info.field_name!r} must be positive, got {v}.")
        return v

    @field_validator("color")
    @classmethod
    def _valid_color(cls, v: str | None) -> str | None:
        return _check_color(v)


class TextNode(_CanvasNodeBase):
    type: Literal["text"] = "text"
    text: str


class FileNode(_CanvasNodeBase):
    type: Literal["file"] = "file"
    file: str = Field(min_length=1)
    subpath: str | None = None

    @field_validator("subpath")
    @classmethod
    def _valid_subpath(cls, v: str | None) -> str | None:
        if v is not None and not v.startswith("#"):
            raise ValueError(f"File node subpath {v!r} must start with '#'.")
        return v


class LinkNode(_CanvasNodeBase):
    type: Literal["link"] = "link"
    url: str = Field(min_length=1)


class GroupNode(_CanvasNodeBase):
    type: Literal["group"] = "group"
    label: str | None = None
    background: str | None = None
    backgroundStyle: BackgroundStyle | None = None


CanvasNode = Annotated[TextNode | FileNode | LinkNode | GroupNode, Field(discriminator="type")]


class CanvasEdge(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    fromNode: str
    toNode: str
    fromSide: CanvasSide | None = None
    toSide: CanvasSide | None = None
    fromEnd: CanvasEnd | None = None
    toEnd: CanvasEnd | None = None
    color: str | None = None
    label: str | None = None

    @field_validator("id")
    @classmethod
    def _valid_id(cls, v: str) -> str:
        if not _HEX_ID_RE.match(v):
            raise ValueError(f"Invalid edge id {v!r}: expected 16 lowercase hex chars.")
        return v

    @field_validator("color")
    @classmethod
    def _valid_color(cls, v: str | None) -> str | None:
        return _check_color(v)


class CanvasDocument(BaseModel):
    model_config = ConfigDict(extra="allow")

    nodes: list[CanvasNode] = Field(default_factory=list)
    edges: list[CanvasEdge] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_ids_and_edges(self) -> CanvasDocument:
        node_ids: set[str] = set()
        for node in self.nodes:
            if node.id in node_ids:
                raise ValueError(f"Duplicate node id {node.id!r}.")
            node_ids.add(node.id)
        edge_ids: set[str] = set()
        for edge in self.edges:
            if edge.id in edge_ids:
                raise ValueError(f"Duplicate edge id {edge.id!r}.")
            if edge.id in node_ids:
                raise ValueError(f"Edge id {edge.id!r} collides with an existing node id.")
            edge_ids.add(edge.id)
            if edge.fromNode not in node_ids:
                raise ValueError(
                    f"Edge {edge.id!r} references missing fromNode {edge.fromNode!r}."
                )
            if edge.toNode not in node_ids:
                raise ValueError(
                    f"Edge {edge.id!r} references missing toNode {edge.toNode!r}."
                )
        return self

    def to_json_dict(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)


def _repair_unambiguous(data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Apply only unambiguous repairs: missing top-level arrays, missing IDs, exact float ints."""
    repaired = dict(data)
    repairs: list[str] = []

    if "nodes" not in repaired:
        repaired["nodes"] = []
        repairs.append("Added missing top-level 'nodes' list.")
    if "edges" not in repaired:
        repaired["edges"] = []
        repairs.append("Added missing top-level 'edges' list.")

    used_ids: set[str] = set()
    if isinstance(repaired["nodes"], list):
        new_nodes: list[Any] = []
        for idx, raw_node in enumerate(repaired["nodes"]):
            if not isinstance(raw_node, dict):
                new_nodes.append(raw_node)
                continue
            node = dict(raw_node)
            if "id" not in node or node["id"] is None or node["id"] == "":
                cand = new_canvas_id()
                while cand in used_ids:
                    cand = new_canvas_id()
                node["id"] = cand
                repairs.append(f"Generated missing id for nodes[{idx}].")
            if isinstance(node.get("id"), str):
                used_ids.add(node["id"])
            for coord in ("x", "y", "width", "height"):
                val = node.get(coord)
                if isinstance(val, float) and val.is_integer():
                    node[coord] = int(val)
                    repairs.append(f"Converted nodes[{idx}].{coord} from float {val} to int.")
            new_nodes.append(node)
        repaired["nodes"] = new_nodes

    if isinstance(repaired["edges"], list):
        new_edges: list[Any] = []
        for idx, raw_edge in enumerate(repaired["edges"]):
            if not isinstance(raw_edge, dict):
                new_edges.append(raw_edge)
                continue
            edge = dict(raw_edge)
            if "id" not in edge or edge["id"] is None or edge["id"] == "":
                cand = new_canvas_id()
                while cand in used_ids:
                    cand = new_canvas_id()
                edge["id"] = cand
                repairs.append(f"Generated missing id for edges[{idx}].")
            if isinstance(edge.get("id"), str):
                used_ids.add(edge["id"])
            new_edges.append(edge)
        repaired["edges"] = new_edges

    return repaired, repairs


def validate_canvas(
    raw: str | dict[str, Any],
    *,
    repair: bool = False,
) -> tuple[CanvasDocument, list[str]]:
    """Parse and validate a JSON Canvas 1.0 document, optionally applying unambiguous repairs."""
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise VaultOperationError(
                f"Invalid JSON in .canvas file: {exc}. {GUIDANCE}"
            ) from exc
    else:
        parsed = raw

    if not isinstance(parsed, dict):
        raise VaultOperationError(
            f"Canvas root must be a JSON object with 'nodes' and 'edges'. {GUIDANCE}"
        )

    repairs: list[str] = []
    if repair:
        parsed, repairs = _repair_unambiguous(parsed)

    try:
        doc = CanvasDocument.model_validate(parsed)
    except ValidationError as exc:
        raise VaultOperationError(
            f"Invalid JSON Canvas 1.0 document: {exc}. {GUIDANCE}"
        ) from exc
    return doc, repairs


def layout_grid(
    paths: list[str],
    *,
    node_width: int = 320,
    node_height: int = 180,
    gap_x: int = 60,
    gap_y: int = 60,
    cols: int | None = None,
) -> list[FileNode]:
    """Place *paths* into a deterministic, non-overlapping integer grid."""
    if not paths:
        return []
    n = len(paths)
    num_cols = max(1, cols) if cols is not None else math.ceil(math.sqrt(n))
    nodes: list[FileNode] = []
    for idx, file_path in enumerate(paths):
        row = idx // num_cols
        col = idx % num_cols
        x = col * (node_width + gap_x)
        y = row * (node_height + gap_y)
        nodes.append(
            FileNode(
                id=new_canvas_id(),
                file=file_path,
                x=x,
                y=y,
                width=node_width,
                height=node_height,
            )
        )
    return nodes


def layout_radial(
    paths: list[str],
    *,
    node_width: int = 300,
    node_height: int = 160,
    radius: int | None = None,
) -> list[FileNode]:
    """Place *paths* evenly around a circle using deterministic integer coordinates."""
    if not paths:
        return []
    n = len(paths)
    if n == 1:
        return [
            FileNode(
                id=new_canvas_id(),
                file=paths[0],
                x=0,
                y=0,
                width=node_width,
                height=node_height,
            )
        ]
    if radius is None:
        circumference = n * (max(node_width, node_height) + 60)
        eff_radius = max(250, math.ceil(circumference / (2 * math.pi)))
    else:
        eff_radius = max(100, radius)

    nodes: list[FileNode] = []
    for idx, file_path in enumerate(paths):
        angle = (2 * math.pi * idx) / n - (math.pi / 2)
        x = int(round(eff_radius * math.cos(angle) - node_width / 2))
        y = int(round(eff_radius * math.sin(angle) - node_height / 2))
        nodes.append(
            FileNode(
                id=new_canvas_id(),
                file=file_path,
                x=x,
                y=y,
                width=node_width,
                height=node_height,
            )
        )
    return nodes


class CanvasService:
    """Vault-facing service for reading, creating, editing, and guarding ``.canvas`` files."""

    def __init__(self, vault: VaultService) -> None:
        self._vault = vault

    def _normalize_canvas_path(self, path: str) -> str:
        resolved = self._vault.resolver.resolve_file_path(path)
        rel = self._vault.resolver.to_vault_relative(resolved)
        if not rel.lower().endswith(CANVAS_SUFFIX):
            rel = f"{rel}{CANVAS_SUFFIX}"
            resolved = self._vault.resolver.resolve_file_path(rel)
            rel = self._vault.resolver.to_vault_relative(resolved)
        return rel

    def _dump(self, doc: CanvasDocument) -> str:
        return json.dumps(doc.to_json_dict(), indent=2, ensure_ascii=False) + "\n"

    def read(self, path: str) -> dict[str, Any]:
        rel = self._normalize_canvas_path(path)
        raw = self._vault._adapter.read_note(rel)
        if not raw.exists:
            raise NoteNotFoundError(f"Canvas '{rel}' was not found.")
        doc, _ = validate_canvas(raw.content, repair=False)
        return {
            "path": rel,
            "version": raw.version,
            "canvas": doc.to_json_dict(),
        }

    def create(
        self,
        path: str,
        nodes: list[dict[str, Any]] | None = None,
        edges: list[dict[str, Any]] | None = None,
        *,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        rel = self._normalize_canvas_path(path)
        existing = self._vault._adapter.read_note(rel)
        if existing.exists and not overwrite:
            raise NoteAlreadyExistsError(f"Canvas '{rel}' already exists.")
        doc, repairs = validate_canvas({"nodes": nodes or [], "edges": edges or []}, repair=True)
        text = self._dump(doc)
        self._vault._adapter.write_note(rel, text)
        self._vault._invalidate_file_list()
        note_path = self._vault.resolver.resolve_file_path(rel)
        return {
            "path": rel,
            "version": self._vault._current_version(note_path, text),
            "canvas": doc.to_json_dict(),
            "repairs": repairs,
        }

    def add_node(
        self,
        path: str,
        node: dict[str, Any],
        *,
        expected_version: str | None = None,
    ) -> dict[str, Any]:
        rel = self._normalize_canvas_path(path)
        with self._vault._locks.lock(rel):
            raw = self._vault._adapter.read_note(rel)
            if not raw.exists:
                raise NoteNotFoundError(f"Canvas '{rel}' was not found.")
            self._vault._check_version(rel, raw, expected_version)
            doc, _ = validate_canvas(raw.content, repair=False)
            data = doc.to_json_dict()
            data["nodes"].append(dict(node))
            updated, repairs = validate_canvas(data, repair=True)
            added_node = updated.nodes[-1].model_dump(exclude_none=True)
            text = self._dump(updated)
            self._vault._adapter.write_note(rel, text)
            note_path = self._vault.resolver.resolve_file_path(rel)
            version = self._vault._current_version(note_path, text)
        return {
            "path": rel,
            "version": version,
            "node": added_node,
            "repairs": repairs,
        }

    def add_edge(
        self,
        path: str,
        edge: dict[str, Any],
        *,
        expected_version: str | None = None,
    ) -> dict[str, Any]:
        rel = self._normalize_canvas_path(path)
        with self._vault._locks.lock(rel):
            raw = self._vault._adapter.read_note(rel)
            if not raw.exists:
                raise NoteNotFoundError(f"Canvas '{rel}' was not found.")
            self._vault._check_version(rel, raw, expected_version)
            doc, _ = validate_canvas(raw.content, repair=False)
            data = doc.to_json_dict()
            data["edges"].append(dict(edge))
            updated, repairs = validate_canvas(data, repair=True)
            added_edge = updated.edges[-1].model_dump(exclude_none=True)
            text = self._dump(updated)
            self._vault._adapter.write_note(rel, text)
            note_path = self._vault.resolver.resolve_file_path(rel)
            version = self._vault._current_version(note_path, text)
        return {
            "path": rel,
            "version": version,
            "edge": added_edge,
            "repairs": repairs,
        }

    def from_notes(
        self,
        path: str,
        paths: list[str],
        *,
        layout: LayoutMode = "grid",
        overwrite: bool = False,
    ) -> dict[str, Any]:
        """Generate a validated ``.canvas`` containing file nodes for *paths*."""
        if layout == "grid":
            nodes = layout_grid(paths)
        elif layout == "radial":
            nodes = layout_radial(paths)
        else:
            raise VaultOperationError(
                f"Unsupported canvas layout {layout!r}. Expected 'grid' or 'radial'."
            )
        return self.create(
            path,
            nodes=[n.model_dump(exclude_none=True) for n in nodes],
            edges=[],
            overwrite=overwrite,
        )

    def write_raw(
        self,
        path: str,
        content: str,
        *,
        mode: Literal["create", "update"] = "create",
        expected_version: str | None = None,
    ) -> dict[str, Any]:
        """Validate/repair raw ``.canvas`` writes routed through generic note tools."""
        rel = self._normalize_canvas_path(path)
        doc, repairs = validate_canvas(content, repair=True)
        text = self._dump(doc)
        with self._vault._locks.lock(rel):
            existing = self._vault._adapter.read_note(rel)
            if mode == "create" and existing.exists:
                raise NoteAlreadyExistsError(f"Canvas '{rel}' already exists.")
            if mode == "update":
                if not existing.exists:
                    raise NoteNotFoundError(f"Canvas '{rel}' was not found.")
                self._vault._check_version(rel, existing, expected_version)
            self._vault._adapter.write_note(rel, text)
            note_path = self._vault.resolver.resolve_file_path(rel)
            version = self._vault._current_version(note_path, text)
        if mode == "create":
            self._vault._invalidate_file_list()
        return {
            "path": rel,
            "version": version,
            "canvas": doc.to_json_dict(),
            "repairs": repairs,
        }

    def blocked_edit(self, tool_name: str) -> dict[str, Any]:
        raise VaultOperationError(
            f"{tool_name} cannot edit .canvas files directly. {GUIDANCE}"
        )
