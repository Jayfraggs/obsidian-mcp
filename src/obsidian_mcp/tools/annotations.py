"""Central MCP ``ToolAnnotations`` mapping derived from ``permissions.py``.

Annotations are **hints for MCP clients** (for prompting and UI labelling),
**not enforcement**. ``PermissionService`` / ``OBSIDIAN_MCP_PERMISSION_PROFILE``
remains the enforcement layer.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mcp.types import ToolAnnotations

from obsidian_mcp.permissions import READ_ACTIONS, PermissionAction

# Canonical tool name -> PermissionAction mapping for every registered MCP tool.
# ``readOnlyHint`` is derived strictly from ``action in READ_ACTIONS``.
TOOL_ACTION_MAP: dict[str, PermissionAction] = {
    # ── Core vault (14) ───────────────────────────────────────────────
    "read_note":                        PermissionAction.READ_NOTE,
    "create_note":                      PermissionAction.CREATE_NOTE,
    "update_note":                      PermissionAction.UPDATE_NOTE,
    "append_note":                      PermissionAction.APPEND_NOTE,
    "str_replace_note":                 PermissionAction.UPDATE_NOTE,
    "str_replace_vault":                PermissionAction.UPDATE_NOTE,
    "delete_note":                      PermissionAction.DELETE_NOTE,
    "list_trash":                       PermissionAction.LIST_TRASH,
    "restore_note":                     PermissionAction.RESTORE_NOTE,
    "move_note":                        PermissionAction.MOVE_NOTE,
    "rename_note":                      PermissionAction.RENAME_NOTE,
    "search_notes":                     PermissionAction.SEARCH_NOTES,
    "list_files":                       PermissionAction.LIST_FILES,
    "list_folders":                     PermissionAction.LIST_FOLDERS,
    "get_properties":                   PermissionAction.GET_PROPERTIES,
    "set_properties":                   PermissionAction.SET_PROPERTIES,
    "delete_properties":                PermissionAction.DELETE_PROPERTIES,
    "list_tags":                        PermissionAction.LIST_TAGS,
    "find_notes_by_tag":                PermissionAction.FIND_NOTES_BY_TAG,
    "add_tags":                         PermissionAction.ADD_TAGS,
    "remove_tags":                      PermissionAction.REMOVE_TAGS,
    "rename_tag":                       PermissionAction.RENAME_TAG,
    "daily_note_get":                   PermissionAction.DAILY_NOTE_GET,
    "daily_note_create":                PermissionAction.DAILY_NOTE_CREATE,
    "daily_note_append":                PermissionAction.DAILY_NOTE_APPEND,
    "periodic_note_get":                PermissionAction.DAILY_NOTE_GET,
    "periodic_note_create":             PermissionAction.DAILY_NOTE_CREATE,
    "periodic_note_append":             PermissionAction.DAILY_NOTE_APPEND,
    "list_attachments":                 PermissionAction.LIST_ATTACHMENTS,
    "read_attachment":                  PermissionAction.READ_ATTACHMENT,
    "save_attachment":                  PermissionAction.SAVE_ATTACHMENT,
    "find_orphan_attachments":          PermissionAction.FIND_ORPHAN_ATTACHMENTS,
    "canvas_read":                      PermissionAction.CANVAS_READ,
    "canvas_create":                    PermissionAction.CANVAS_WRITE,
    "canvas_add_node":                  PermissionAction.CANVAS_WRITE,
    "canvas_add_edge":                  PermissionAction.CANVAS_WRITE,
    "canvas_from_notes":                PermissionAction.CANVAS_WRITE,

    # ── Knowledge (10) ────────────────────────────────────────────────
    "build_moc":                        PermissionAction.BUILD_MOC,
    "create_atomic_note":               PermissionAction.CREATE_ATOMIC_NOTE,
    "refactor_large_note":              PermissionAction.REFACTOR_LARGE_NOTE_CREATE,
    "suggest_backlinks":                PermissionAction.SUGGEST_BACKLINKS,
    "auto_tag":                         PermissionAction.AUTO_TAG,
    "semantic_search":                  PermissionAction.SEARCH_NOTES,
    "detect_duplicates":                PermissionAction.DETECT_DUPLICATES,
    "build_relationship_graph":         PermissionAction.BUILD_RELATIONSHIP_GRAPH,
    "suggest_para_location":            PermissionAction.SUGGEST_PARA_LOCATION,
    "suggest_johnny_decimal_location":  PermissionAction.SUGGEST_JOHNNY_DECIMAL_LOCATION,

    # ── Dataview (6) ──────────────────────────────────────────────────
    "dataview_extract_fields":          PermissionAction.DATAVIEW_EXTRACT_FIELDS,
    "dataview_add_inline_fields":       PermissionAction.DATAVIEW_ADD_FIELDS,
    "dataview_build_dashboard":         PermissionAction.DATAVIEW_BUILD_DASHBOARD,
    "create_dataview_dashboard":        PermissionAction.CREATE_DATAVIEW_DASHBOARD,
    "dataview_list_query":              PermissionAction.DATAVIEW_EXTRACT_FIELDS,
    "dataview_table_query":             PermissionAction.DATAVIEW_EXTRACT_FIELDS,
    "dataview_task_query":              PermissionAction.DATAVIEW_EXTRACT_FIELDS,

    # ── Tasks (5) ─────────────────────────────────────────────────────
    "tasks_list":                       PermissionAction.TASKS_LIST,
    "tasks_aggregate":                  PermissionAction.TASKS_AGGREGATE,
    "tasks_create":                     PermissionAction.TASKS_CREATE,
    "tasks_complete":                   PermissionAction.TASKS_COMPLETE,
    "tasks_create_note":                PermissionAction.TASKS_CREATE_NOTE,

    # ── Templater (4) ─────────────────────────────────────────────────
    "templater_list_templates":         PermissionAction.TEMPLATER_LIST,
    "templater_read_template":          PermissionAction.TEMPLATER_RENDER,
    "templater_apply":                  PermissionAction.TEMPLATER_APPLY,
    "templater_create_template":        PermissionAction.TEMPLATER_CREATE,

    # ── Excalidraw (14) ───────────────────────────────────────────────
    "excalidraw_get_schema":            PermissionAction.EXCALIDRAW_PARSE,
    "excalidraw_parse_elements":        PermissionAction.EXCALIDRAW_PARSE,
    "excalidraw_list_bundled_scripts":  PermissionAction.EXCALIDRAW_PARSE,
    "excalidraw_create_diagram":        PermissionAction.EXCALIDRAW_GENERATE,
    "excalidraw_generate_flowchart":    PermissionAction.EXCALIDRAW_GENERATE,
    "excalidraw_generate_architecture": PermissionAction.EXCALIDRAW_GENERATE,
    "generate_excalidraw_architecture": PermissionAction.GENERATE_EXCALIDRAW_ARCHITECTURE,
    "excalidraw_generate_concept_map":  PermissionAction.EXCALIDRAW_CONCEPT_MAP,
    "excalidraw_edit_diagram":          PermissionAction.EXCALIDRAW_ANNOTATE,
    "excalidraw_add_annotation":        PermissionAction.EXCALIDRAW_ANNOTATE,
    "excalidraw_embed_in_note":         PermissionAction.EXCALIDRAW_ANNOTATE,
    "excalidraw_validate":              PermissionAction.EXCALIDRAW_ANNOTATE,  # repair=True writes
    "excalidraw_install_scripts":       PermissionAction.EXCALIDRAW_GENERATE,
    "excalidraw_write_script":          PermissionAction.EXCALIDRAW_GENERATE,

    # ── Kanban (7) ────────────────────────────────────────────────────
    "kanban_read_board":                PermissionAction.READ_NOTE,
    "kanban_lane_summary":              PermissionAction.READ_NOTE,
    "kanban_create_board":              PermissionAction.CREATE_NOTE,
    "kanban_create_simple_board":       PermissionAction.CREATE_NOTE,
    "kanban_add_card":                  PermissionAction.UPDATE_NOTE,
    "kanban_complete_card":             PermissionAction.UPDATE_NOTE,
    "kanban_move_card":                 PermissionAction.UPDATE_NOTE,

    # ── Omnisearch (6) ────────────────────────────────────────────────
    "omnisearch_suggest_aliases":       PermissionAction.OMNISEARCH_SUGGEST_ALIASES,
    "omnisearch_add_aliases":           PermissionAction.OMNISEARCH_ADD_ALIASES,
    "omnisearch_suggest_keywords":      PermissionAction.OMNISEARCH_SUGGEST_KEYWORDS,
    "omnisearch_find_poorly_indexed":   PermissionAction.OMNISEARCH_FIND_POORLY_INDEXED,
    "omnisearch_optimise_note":         PermissionAction.OMNISEARCH_OPTIMISE,
    "omnisearch_bulk_optimise":         PermissionAction.OMNISEARCH_OPTIMISE,

    # ── Graphs (8) ────────────────────────────────────────────────────
    "graph_datachart_block":            PermissionAction.TEMPLATER_RENDER,
    "graph_mathematica_block":          PermissionAction.TEMPLATER_RENDER,
    "graph_datachart_equation":         PermissionAction.UPDATE_NOTE,
    "graph_datachart_manual":           PermissionAction.UPDATE_NOTE,
    "graph_datachart_from_table":       PermissionAction.UPDATE_NOTE,
    "graph_mathematica_2d":             PermissionAction.UPDATE_NOTE,
    "graph_mathematica_3d":             PermissionAction.UPDATE_NOTE,
    "graph_mathematica_custom":         PermissionAction.UPDATE_NOTE,

    # ── Multi-vault (3) ───────────────────────────────────────────────
    "vault_list":                       PermissionAction.LIST_FILES,
    "vault_status":                     PermissionAction.READ_NOTE,
    "vault_switch":                     PermissionAction.UPDATE_NOTE,
}

# Tools that delete, move/rename, or overwrite existing note content.
DESTRUCTIVE_TOOLS: frozenset[str] = frozenset({
    "delete_note",
    "move_note",
    "rename_note",
    "update_note",
    "str_replace_vault",
    "rename_tag",
})

# Non-read tools that are genuinely idempotent when called repeatedly with identical args.
IDEMPOTENT_WRITE_TOOLS: frozenset[str] = frozenset({
    "update_note",
    "vault_switch",
    "daily_note_create",
    "periodic_note_create",
})

_ACRONYMS: dict[str, str] = {
    "moc": "MOC",
    "para": "PARA",
    "2d": "2D",
    "3d": "3D",
}


def human_title(tool_name: str) -> str:
    """Convert a snake_case tool name to a human-readable title."""
    parts = tool_name.split("_")
    return " ".join(_ACRONYMS.get(p, p.capitalize()) for p in parts)


def get_tool_annotations(tool_name: str) -> ToolAnnotations:
    """Return ``ToolAnnotations`` for *tool_name*, derived from ``permissions.py``."""
    action = TOOL_ACTION_MAP[tool_name]
    read_only = action in READ_ACTIONS
    title = human_title(tool_name)
    return ToolAnnotations(
        title=title,
        readOnlyHint=read_only,
        destructiveHint=False if read_only else (tool_name in DESTRUCTIVE_TOOLS),
        idempotentHint=True if read_only else (tool_name in IDEMPOTENT_WRITE_TOOLS),
        openWorldHint=False,
    )


class AnnotatedToolServer:
    """Proxy around a FastMCP server that attaches ``title``, ``annotations``, and activity logging."""

    def __init__(
        self,
        inner: Any,
        *,
        activity_log: Any | None = None,
        vault_name_fn: Callable[[], str] | None = None,
    ) -> None:
        self._inner = inner
        self._activity_log = activity_log
        self._vault_name_fn = vault_name_fn

    def tool(self, name: str, *args: Any, **kwargs: Any) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        if "annotations" not in kwargs:
            kwargs["annotations"] = get_tool_annotations(name)
        if "title" not in kwargs:
            kwargs["title"] = human_title(name)
        register = self._inner.tool(name, *args, **kwargs)
        log = self._activity_log
        if log is None:
            return register

        action_name = TOOL_ACTION_MAP[name].value
        vault_fn = self._vault_name_fn

        def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            import functools
            import time

            from obsidian_mcp.activity import build_summary, extract_targets
            from obsidian_mcp.errors import PermissionDeniedError

            @functools.wraps(fn)
            def wrapped(*f_args: Any, **f_kwargs: Any) -> Any:
                started = time.perf_counter()
                outcome = "ok"
                result: Any = None
                caught: BaseException | None = None
                try:
                    result = fn(*f_args, **f_kwargs)
                    return result
                except PermissionDeniedError as exc:
                    outcome = "blocked"
                    caught = exc
                    raise
                except BaseException as exc:
                    outcome = "error"
                    caught = exc
                    raise
                finally:
                    elapsed_ms = (time.perf_counter() - started) * 1000.0
                    vault_name = "default"
                    if isinstance(result, dict) and isinstance(result.get("vault"), str):
                        vault_name = result["vault"]
                    elif isinstance(f_kwargs.get("vault"), str) and f_kwargs["vault"]:
                        vault_name = f_kwargs["vault"]
                    elif vault_fn is not None:
                        try:
                            vault_name = vault_fn() or "default"
                        except Exception:
                            vault_name = "default"
                    try:
                        log.record(
                            vault=vault_name,
                            tool=name,
                            action=action_name,
                            targets=extract_targets(f_kwargs),
                            outcome=outcome,
                            summary=build_summary(name, outcome, result, caught),
                            duration_ms=elapsed_ms,
                        )
                    except Exception:
                        pass

            register(wrapped)
            return fn

        return decorator

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)
