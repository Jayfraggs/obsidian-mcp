"""MCP read-only resources and reusable workflow prompts (Prompt 11).

Resources (all read-only, permission-checked as ``LIST_FILES`` / ``READ_NOTE``):
- ``obsidian://vaults`` — configured vault summary (no secrets/keys, capped)
- ``obsidian://{vault}/note/{path}`` — Markdown note (``text/markdown``, size-capped;
  nested paths must be percent-encoded, e.g. ``Projects%2FPlan.md`` because FastMCP
  URI templates match ``[^/]+`` per segment)
- ``obsidian://{vault}/tags`` — vault tag counts (JSON, capped)

Prompts (parameterised; every referenced tool name is verified by anti-drift test):
- ``daily_review``
- ``weekly_synthesis``
- ``inbox_triage``
- ``find_orphans``
- ``moc_for_topic(topic)``
- ``vault_health_check``
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import unquote

from mcp.server.fastmcp import FastMCP

from obsidian_mcp.config import ObsidianMCPSettings
from obsidian_mcp.errors import ConfigurationError, UnknownVaultError, VaultPathError
from obsidian_mcp.permissions import PermissionAction, PermissionService
from obsidian_mcp.vault.registry import VaultRegistry
from obsidian_mcp.vault.service import VaultService

MAX_RESOURCE_NOTE_BYTES = 200_000
MAX_RESOURCE_TAGS = 200
MAX_RESOURCE_VAULTS = 50

_EXCLUDED_DOT_DIRS = frozenset({".obsidian", ".trash", ".git"})


def _truncate_utf8(text: str, max_bytes: int) -> tuple[str, bool]:
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text, False
    sliced = encoded[:max_bytes].decode("utf-8", errors="ignore")
    footer = (
        f"\n\n<!-- truncated: note exceeds {max_bytes} byte resource cap "
        f"({len(encoded)} bytes total). Use read_note for full access. -->\n"
    )
    return sliced + footer, True


def _reject_internal_path(decoded_path: str) -> None:
    norm = decoded_path.strip().replace("\\", "/")
    parts = [p for p in norm.split("/") if p]
    if any(p in _EXCLUDED_DOT_DIRS or p.startswith(".") for p in parts[:-1]):
        raise VaultPathError("Resources cannot expose files inside hidden or internal directories.")
    if parts and (parts[-1] in _EXCLUDED_DOT_DIRS or parts[-1].startswith(".")):
        raise VaultPathError("Resources cannot expose hidden or internal files.")


def register_resources_and_prompts(
    server: FastMCP,
    settings: ObsidianMCPSettings,
    *,
    vault_service: VaultService | None = None,
    vault_registry: VaultRegistry | None = None,
) -> None:
    """Register read-only Obsidian resources and workflow prompts on *server*."""
    permissions = PermissionService(settings.permission_profile)
    multi = vault_registry is not None and len(vault_registry) > 1
    _lazy_single: list[VaultService] = []

    def _default_single_service() -> VaultService:
        if vault_service is not None:
            return vault_service
        if not _lazy_single:
            if settings.vault_path is None:
                raise ConfigurationError("OBSIDIAN_MCP_VAULT_PATH must be set.")
            _lazy_single.append(
                VaultService(
                    settings.vault_path,
                    delete_mode=settings.delete_mode,
                    search_backend=settings.search_backend,
                    attachment_max_bytes=settings.attachment_max_bytes,
                    attachment_allowed_extensions=settings.attachment_allowed_extensions,
                )
            )
        return _lazy_single[0]

    def _with_vault(vault_name: str, fn: Any) -> Any:
        decoded_vault = unquote(vault_name).strip()
        if multi and vault_registry is not None:
            cfg = vault_registry.config(decoded_vault)
            with vault_registry.use(cfg.name):
                return fn(vault_registry.get(cfg.name), cfg.name)
        allowed_name = settings.default_vault or "default"
        if decoded_vault.lower() not in (allowed_name.lower(), "default"):
            raise UnknownVaultError(decoded_vault, [allowed_name])
        return fn(_default_single_service(), allowed_name)

    # ── Resources ────────────────────────────────────────────────────

    @server.resource(
        "obsidian://vaults",
        name="vaults",
        title="Obsidian Vaults",
        description="List configured Obsidian vaults (no secrets or API keys).",
        mime_type="application/json",
    )
    def vaults_resource() -> str:
        permissions.require(PermissionAction.LIST_FILES)
        entries: list[dict[str, Any]]
        if multi and vault_registry is not None:
            raw_list = vault_registry.list()
            active = vault_registry.active_name
            entries = [
                {
                    "name": item["name"],
                    "description": item.get("description", ""),
                    "active": item["name"] == active,
                    "started": bool(item.get("started", False)),
                }
                for item in raw_list[:MAX_RESOURCE_VAULTS]
            ]
            total = len(raw_list)
        else:
            name = settings.default_vault or "default"
            entries = [{"name": name, "description": "", "active": True, "started": True}]
            total = 1
        return json.dumps(
            {
                "multi": multi,
                "vaults": entries,
                "total": total,
                "truncated": total > MAX_RESOURCE_VAULTS,
            },
            indent=2,
        )

    @server.resource(
        "obsidian://{vault}/note/{path}",
        name="note",
        title="Obsidian Note",
        description=(
            "Read a Markdown note by vault and vault-relative path "
            "(percent-encode slashes in nested paths as %2F)."
        ),
        mime_type="text/markdown",
    )
    def note_resource(vault: str, path: str) -> str:
        permissions.require(PermissionAction.READ_NOTE)
        decoded_path = unquote(path)
        _reject_internal_path(decoded_path)

        def _read(svc: VaultService, _name: str) -> str:
            # Always validate through VaultPathResolver before touching disk/adapter.
            resolved = svc.resolver.resolve_note_path(decoded_path)
            rel = svc.resolver.to_vault_relative(resolved)
            _reject_internal_path(rel)
            note = svc.read_note(rel)
            body, _ = _truncate_utf8(str(note["content"]), MAX_RESOURCE_NOTE_BYTES)
            return body

        return str(_with_vault(vault, _read))

    @server.resource(
        "obsidian://{vault}/tags",
        name="tags",
        title="Obsidian Vault Tags",
        description="List Obsidian tags and note counts in the vault (capped).",
        mime_type="application/json",
    )
    def tags_resource(vault: str) -> str:
        permissions.require(PermissionAction.LIST_FILES)

        def _list_tags(svc: VaultService, vname: str) -> str:
            all_tags = svc.list_tags()
            capped = all_tags[:MAX_RESOURCE_TAGS]
            return json.dumps(
                {
                    "vault": vname,
                    "tags": capped,
                    "total_tags": len(all_tags),
                    "truncated": len(all_tags) > MAX_RESOURCE_TAGS,
                },
                indent=2,
            )

        return str(_with_vault(vault, _list_tags))

    # ── Prompts ──────────────────────────────────────────────────────

    @server.prompt(
        name="daily_review",
        title="Daily Review",
        description="Review today's (or a given ISO date's) daily note and open tasks.",
    )
    def daily_review(date: str = "") -> str:
        target = date.strip() or "today (omit date parameter)"
        return (
            f"Run a focused daily review for {target}:\n"
            "1. Fetch the daily note with `daily_note_get` (or create it via `daily_note_create`).\n"
            "2. Check open and overdue tasks using `tasks_aggregate`.\n"
            "3. Summarize completed work, top priorities, and blockers.\n"
            "4. Propose concise updates and write them under a Review section with `daily_note_append`."
        )

    @server.prompt(
        name="weekly_synthesis",
        title="Weekly Synthesis",
        description="Synthesize notes and tasks into a weekly periodic note.",
    )
    def weekly_synthesis(date: str = "") -> str:
        target = date.strip() or "this week (omit date parameter)"
        return (
            f"Create a weekly synthesis for {target}:\n"
            "1. Open or create the weekly note using `periodic_note_get` / `periodic_note_create`.\n"
            "2. Gather key topics with `search_notes` and open/completed work with `tasks_aggregate`.\n"
            "3. Distill themes, wins, open loops, and next-week focus.\n"
            "4. Save the synthesis into the weekly note using `periodic_note_append`."
        )

    @server.prompt(
        name="inbox_triage",
        title="Inbox Triage",
        description="Review notes in an inbox folder and suggest filing locations and tags.",
    )
    def inbox_triage(folder: str = "Inbox") -> str:
        return (
            f"Triage notes in `{folder}`:\n"
            "1. Discover candidate files with `list_files`.\n"
            "2. Inspect each note using `read_note`.\n"
            "3. Recommend destinations using `suggest_para_location` and tags using `add_tags`.\n"
            "4. After user confirmation, move filed notes with `move_note` (links update automatically)."
        )

    @server.prompt(
        name="find_orphans",
        title="Find Orphans",
        description="Locate disconnected notes and unreferenced attachments.",
    )
    def find_orphans() -> str:
        return (
            "Find orphan notes and attachments in the vault:\n"
            "1. Enumerate files with `list_files` and inspect links via `build_relationship_graph`.\n"
            "2. Find unreferenced binary files using `find_orphan_attachments`.\n"
            "3. For orphan notes, recommend links with `suggest_backlinks`.\n"
            "4. Present a prioritized cleanup checklist without deleting anything automatically."
        )

    @server.prompt(
        name="moc_for_topic",
        title="MOC for Topic",
        description="Build a Map of Content (MOC) note for a given topic.",
    )
    def moc_for_topic(topic: str) -> str:
        return (
            f"Build a Map of Content for topic '{topic}':\n"
            "1. Search matching notes with `search_notes` and tag matches with `find_notes_by_tag`.\n"
            "2. Review key notes with `read_note` if needed.\n"
            "3. Generate the MOC note using `build_moc`.\n"
            "4. Summarize the linked structure and any gaps worth turning into atomic notes."
        )

    @server.prompt(
        name="vault_health_check",
        title="Vault Health Check",
        description="Audit vault hygiene: duplicates, orphan attachments, tags, and searchability.",
    )
    def vault_health_check() -> str:
        return (
            "Perform a read-only vault health check:\n"
            "1. Count files via `list_files` and review tag hygiene via `list_tags`.\n"
            "2. Check near-duplicate notes with `detect_duplicates`.\n"
            "3. Identify unreferenced files with `find_orphan_attachments`.\n"
            "4. Spot poorly indexed notes with `omnisearch_find_poorly_indexed`.\n"
            "5. Report concrete findings and suggested next steps without modifying files."
        )
