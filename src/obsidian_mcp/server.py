"""MCP server factory for the Obsidian MCP server."""

from __future__ import annotations

import base64
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.server import Icon

from obsidian_mcp.config import ObsidianMCPSettings
from obsidian_mcp.logging import get_logger
from obsidian_mcp.vault.registry import VaultRegistry
from obsidian_mcp.vault.service import VaultService


# Load and encode the bundled icon once at import time.
# Stored as a 96×96 PNG alongside this module.
def _load_icon() -> Icon | None:
    icon_path = Path(__file__).parent / "icon.png"
    try:
        data = icon_path.read_bytes()
        b64 = base64.b64encode(data).decode()
        return Icon(
            src=f"data:image/png;base64,{b64}",
            mimeType="image/png",
            sizes=["96x96"],
        )
    except Exception:
        return None

_ICON = _load_icon()

ToolRegistrar = Callable[..., None]
logger = get_logger("server")


def create_server(
    settings: ObsidianMCPSettings,
    tool_registrars: tuple[ToolRegistrar, ...] = (),
    vault_service: VaultService | None = None,
    system_prompt: str | None = None,
    vault_registry: VaultRegistry | None = None,
    *,
    host: str = "127.0.0.1",
    port: int = 8000,
    streamable_http_path: str = "/mcp",
    json_response: bool = False,
    transport_security: Any | None = None,
) -> FastMCP:
    """Create and configure the MCP server instance.

    Parameters
    ----------
    settings:
        Validated application settings.
    tool_registrars:
        Callables that register tool groups on the server.
    vault_service:
        Pre-built VaultService (adapter already wired). When None a
        default filesystem-backed service is created.
    system_prompt:
        Optional instructions injected as the server-level system prompt.
        Used to carry vault rules into every LLM session.
    vault_registry:
        Registry of configured vaults.  When it holds more than one vault the
        server becomes multi-vault: every tool gains an optional ``vault``
        argument, ``vault_list`` / ``vault_switch`` / ``vault_status`` are added,
        and the tool groups are handed a router that targets the active vault.
        With one vault (or None) behaviour is exactly the single-vault one.
    """
    multi = vault_registry is not None and len(vault_registry) > 1
    instructions = system_prompt or _default_instructions()
    if multi and vault_registry is not None:
        instructions = f"{instructions}\n\n{vault_registry.prompt_block()}"
    # FastMCP accepts instructions= as the server-level system prompt
    server = FastMCP(
        settings.server_name,
        instructions=instructions,
        icons=[_ICON] if _ICON is not None else None,
        host=host,
        port=port,
        streamable_http_path=streamable_http_path,
        json_response=json_response,
        transport_security=transport_security,
    )
    from obsidian_mcp.activity import ActivityLog
    from obsidian_mcp.tools.annotations import AnnotatedToolServer

    activity_log = (
        ActivityLog(
            settings.activity_db_path or None,
            enabled=settings.activity_enabled,
            retention_days=settings.activity_retention_days,
            max_rows=settings.activity_max_rows,
        )
        if settings.activity_enabled
        else None
    )
    vault_name_fn = (
        (lambda: vault_registry.current_name())
        if multi and vault_registry is not None
        else (lambda: settings.default_vault or "default")
    )
    annotated_raw = AnnotatedToolServer(
        server,
        activity_log=activity_log,
        vault_name_fn=vault_name_fn,
    )
    registrar_server: Any = annotated_raw
    if multi and vault_registry is not None:
        from obsidian_mcp.tools.multivault import VaultAwareServer, register_vault_tools
        from obsidian_mcp.vault.registry import VaultRouter

        vault_service = VaultRouter(vault_registry)          # type: ignore[assignment]
        registrar_server = VaultAwareServer(annotated_raw, vault_registry)
        register_vault_tools(annotated_raw, vault_registry)
        logger.info("Multi-vault mode: %s", ", ".join(vault_registry.names()))
    for registrar in tool_registrars:
        registrar(registrar_server, settings, vault_service=vault_service)
    from obsidian_mcp.tools.resources import register_resources_and_prompts

    register_resources_and_prompts(
        server,
        settings,
        vault_service=vault_service,
        vault_registry=vault_registry,
    )
    logger.debug("Created MCP server '%s'.", settings.server_name)
    return server




def _default_instructions() -> str:
    return (
        "You are an expert Obsidian knowledge-management assistant. Think in terms "
        "of interconnected notes rather than documents. Before creating a note, "
        "search for existing content to avoid duplicates. Read notes before editing "
        "them. Prefer atomic notes (one idea per file), use [[wikilinks]] for "
        "connections, and add YAML frontmatter (title, tags, aliases, created, "
        "updated) to new permanent notes. Use str_replace_note for precise edits "
        "instead of replacing entire files. Organize information into reusable, "
        "well-linked knowledge rather than conversation-specific text. Use "
        "Dataview-friendly metadata, Tasks syntax for actionable items, Kanban for "
        "project planning, and generate Excalidraw diagrams when explaining systems, "
        "architectures, workflows, or relationships. For Excalidraw never write "
        "drawing JSON or .excalidraw.md files yourself: call excalidraw_get_schema "
        "once, then excalidraw_create_diagram (or excalidraw_generate_flowchart) with "
        "nodes and arrows, and excalidraw_edit_diagram to change one. Preserve the vault's existing "
        "organization and respond with a concise summary of changes after completing "
        "the requested operations. Read-only resources (obsidian://vaults, "
        "obsidian://{vault}/note/{path}, obsidian://{vault}/tags) and workflow prompts "
        "are also available; tools remain primary."
    )