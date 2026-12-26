"""Core MCP tool registration for Obsidian vault operations."""

from typing import Any, Protocol, cast

from mcp.server.fastmcp import Image

from obsidian_mcp.config import ObsidianMCPSettings
from obsidian_mcp.errors import ConfigurationError
from obsidian_mcp.plugins.canvas import CanvasService, is_canvas_path
from obsidian_mcp.plugins.excalidraw import ExcalidrawService, is_drawing_path
from obsidian_mcp.vault.service import ExceptionRule, VaultService

CORE_TOOL_NAMES = (
    "read_note",
    "create_note",
    "update_note",
    "append_note",
    "str_replace_note",
    "str_replace_vault",
    "delete_note",
    "list_trash",
    "restore_note",
    "move_note",
    "rename_note",
    "search_notes",
    "list_files",
    "list_folders",
    "get_properties",
    "set_properties",
    "delete_properties",
    "list_tags",
    "find_notes_by_tag",
    "add_tags",
    "remove_tags",
    "rename_tag",
    "daily_note_get",
    "daily_note_create",
    "daily_note_append",
    "periodic_note_get",
    "periodic_note_create",
    "periodic_note_append",
    "list_attachments",
    "read_attachment",
    "save_attachment",
    "find_orphan_attachments",
    "canvas_read",
    "canvas_create",
    "canvas_add_node",
    "canvas_add_edge",
    "canvas_from_notes",
)


class ToolServer(Protocol):
    """Minimal MCP server protocol needed for tool registration."""

    def tool(self, name: str):  # type: ignore[no-untyped-def]
        """Return a decorator that registers an MCP tool."""


def register_core_tools(
    server: ToolServer,
    settings: ObsidianMCPSettings,
    vault_service: VaultService | None = None,
) -> None:
    """Register core Obsidian vault tools with an MCP server.

    Parameters
    ----------
    vault_service:
        Pre-built service (with adapter wired).  When *None* a default
        filesystem-backed service is created from ``settings.vault_path``.
    """
    if vault_service is not None:
        service = vault_service
    else:
        if settings.vault_path is None:
            raise ConfigurationError("OBSIDIAN_MCP_VAULT_PATH must be set.")
        service = VaultService(
            settings.vault_path,
            delete_mode=settings.delete_mode,
            search_backend=settings.search_backend,
            attachment_max_bytes=settings.attachment_max_bytes,
            attachment_allowed_extensions=settings.attachment_allowed_extensions,
        )
    # Excalidraw drawings and .canvas files are JSON the LLM routinely gets subtly wrong;
    # route writes to them through validating/repairing paths instead of straight to disk.
    excalidraw = ExcalidrawService(service)
    canvas = CanvasService(service)

    @server.tool("read_note")
    def read_note(path: str, include_backlinks: bool = False):
        """Read a markdown note from the vault. include_backlinks=True adds backlink scan (slow on large vaults)."""
        return service.read_note(path, include_backlinks=include_backlinks)

    @server.tool("create_note")
    def create_note(path: str, content: str):
        """Create a markdown note in the configured Obsidian vault.

        For Excalidraw diagrams (.excalidraw.md) use excalidraw_create_diagram;
        for JSON Canvas (.canvas) use canvas_create. Raw writes are validated
        and repaired, or rejected with an explanation.
        """
        if is_drawing_path(path):
            return excalidraw.write_raw(path, content, mode="create")
        if is_canvas_path(path):
            return canvas.write_raw(path, content, mode="create")
        return service.create_note(path, content)

    @server.tool("update_note")
    def update_note(path: str, content: str, expected_version: str | None = None):
        """Replace the full content of a markdown note.

        Pass ``expected_version`` (from ``read_note()["version"]``) to abort
        with a ``ConflictError`` if the note changed since you read it.

        For Excalidraw diagrams (.excalidraw.md) use excalidraw_edit_diagram;
        for JSON Canvas (.canvas) use canvas_add_node / canvas_add_edge. Raw
        writes are validated and repaired, or rejected.
        """
        if is_drawing_path(path):
            return excalidraw.write_raw(path, content, mode="update", expected_version=expected_version)
        if is_canvas_path(path):
            return canvas.write_raw(path, content, mode="update", expected_version=expected_version)
        return service.update_note(path, content, expected_version=expected_version)

    @server.tool("append_note")
    def append_note(path: str, content: str, expected_version: str | None = None):
        """Append content to a markdown note (not for .excalidraw.md or .canvas files).

        Pass ``expected_version`` (from ``read_note()["version"]``) to guard
        against concurrent edits.
        """
        if is_drawing_path(path):
            return excalidraw.blocked_edit("append_note")
        if is_canvas_path(path):
            return canvas.blocked_edit("append_note")
        return service.append_note(path, content, expected_version=expected_version)

    @server.tool("str_replace_note")
    def str_replace_note(
        path: str,
        old_str: str,
        new_str: str = "",
        expected_version: str | None = None,
    ):
        """Replace one exact occurrence of old_str with new_str in a single note.

        Use this instead of update_note when changing a small part of a
        note — it avoids resending the entire note content and is safer:
        old_str must match the raw note content exactly and occur exactly
        once, or the call fails with an error rather than guessing.

        Pass ``expected_version`` (from ``read_note()["version"]``) to guard
        against concurrent edits.

        If old_str occurs more than once, add more surrounding context
        (e.g. a preceding heading or line) to make it unique before retrying.

        Not for .excalidraw.md drawings or .canvas files.
        """
        if is_drawing_path(path):
            return excalidraw.blocked_edit("str_replace_note")
        if is_canvas_path(path):
            return canvas.blocked_edit("str_replace_note")
        return service.str_replace_note(path, old_str, new_str, expected_version=expected_version)

    @server.tool("str_replace_vault")
    def str_replace_vault(
        old_str: str,
        new_str: str = "",
        require_unique_per_note: bool = True,
        path_glob: str | None = None,
        whole_word: bool = False,
        case_sensitive: bool = True,
        dry_run: bool = True,
        backup: bool = False,
        exception_rules: list[dict[str, Any]] | None = None,
    ):
        """Replace old_str with new_str across every matching note in the vault.

        ALWAYS runs as dry_run=True by default — set dry_run=False only after
        reviewing the preview output. No files are written during a dry run.

        Parameters
        ----------
        old_str:
            The exact string to find and replace.
        new_str:
            The replacement string. Pass "" to delete old_str.
        require_unique_per_note:
            Default True — skip notes where old_str appears more than once,
            reporting them under "ambiguous". Set False to replace ALL
            occurrences in every matched note.
        path_glob:
            Limit scope to notes whose vault-relative path contains this
            substring. E.g. "Projects/" scopes to the Projects folder only.
        whole_word:
            Default False. When True, only match old_str when it is not
            immediately preceded or followed by a letter or digit.
            Correct for hyphenated model names like "DeepSeek-V4-Flash"
            (standard \\b word boundaries break at hyphens and are NOT used).
        case_sensitive:
            Default True. Set False for case-insensitive matching.
        dry_run:
            Default True. When True, returns a full preview of what would
            change without touching any files. Set False to commit changes.
        backup:
            Default False. When True (and dry_run=False), copies each
            affected note to .mcp-backups/<timestamp>/ inside the vault
            before overwriting. Ignored during dry runs.
        exception_rules:
            List of rule dicts. A note matching ANY rule is skipped entirely.
            Each dict must have "type" and "value" keys.

            Rule types:
              "folder"          — skip notes inside this folder name
                                  {"type": "folder", "value": "30-References"}
              "tag"             — skip notes with this Obsidian tag
                                  {"type": "tag", "value": "#archived"}
              "frontmatter"     — skip notes whose YAML frontmatter contains
                                  this key:value substring
                                  {"type": "frontmatter", "value": "status: locked"}
              "path_glob"       — skip notes whose path contains this substring
                                  {"type": "path_glob", "value": "Templates"}
              "contains_string" — skip notes containing this sentinel string
                                  {"type": "contains_string", "value": "DO NOT EDIT"}

        Returns
        -------
        {
          "dry_run": bool,
          "updated": [list of paths changed / would change],
          "skipped": [{"path": ..., "reason": ...}, ...],
          "ambiguous": [list of paths skipped due to multiple occurrences],
          "unchanged_count": int,
          "backup_dir": str or null
        }

        Recommended workflow:
          1. str_replace_vault(old_str=..., new_str=..., dry_run=True)
          2. Review "updated", "skipped", "ambiguous" in the result.
          3. If satisfied: str_replace_vault(..., dry_run=False, backup=True)
        """
        return service.str_replace_vault(
            old_str,
            new_str,
            require_unique_per_note=require_unique_per_note,
            path_glob=path_glob,
            whole_word=whole_word,
            case_sensitive=case_sensitive,
            dry_run=dry_run,
            backup=backup,
            exception_rules=cast(list[ExceptionRule] | None, exception_rules),
        )

    @server.tool("delete_note")
    def delete_note(path: str, expected_version: str | None = None):
        """Delete a markdown note (moves to ``.trash/`` by default for recovery).

        Set ``OBSIDIAN_MCP_DELETE_MODE=permanent`` to permanently unlink notes
        instead. Returns ``orphaned_links_from`` listing notes that linked here.
        """
        return service.delete_note(path, expected_version=expected_version)

    @server.tool("list_trash")
    def list_trash(limit: int = 100):
        """List notes currently in ``<vault>/.trash/`` (filesystem adapter only)."""
        return service.list_trash(limit=limit)

    @server.tool("restore_note")
    def restore_note(trash_path: str, destination: str | None = None):
        """Restore a note from ``.trash/`` without overwriting existing notes."""
        return service.restore_note(trash_path, destination=destination)

    @server.tool("move_note")
    def move_note(
        source: str,
        destination: str,
        expected_version: str | None = None,
        update_links: bool = True,
        dry_run: bool = False,
        exception_rules: list[dict[str, Any]] | None = None,
    ):
        """Move a markdown note to another vault-relative path.

        By default (``update_links=True``) rewrites incoming path-qualified links
        (and stem-only links if the filename changes and is unambiguous). Pass
        ``dry_run=True`` to preview changes without writing or moving files.
        """
        return service.move_note(
            source,
            destination,
            expected_version=expected_version,
            update_links=update_links,
            dry_run=dry_run,
            exception_rules=cast(list[ExceptionRule] | None, exception_rules),
        )

    @server.tool("rename_note")
    def rename_note(
        path: str,
        new_name: str,
        expected_version: str | None = None,
        update_links: bool = True,
        dry_run: bool = False,
        exception_rules: list[dict[str, Any]] | None = None,
    ):
        """Rename a markdown note within its current folder.

        By default (``update_links=True``) rewrites incoming wikilinks, embeds,
        and Markdown links across the vault (skipping notes matching
        ``exception_rules`` and reporting ambiguous stems without rewriting them).
        Pass ``dry_run=True`` to preview changes without writing or renaming.
        """
        return service.rename_note(
            path,
            new_name,
            expected_version=expected_version,
            update_links=update_links,
            dry_run=dry_run,
            exception_rules=cast(list[ExceptionRule] | None, exception_rules),
        )

    @server.tool("search_notes")
    def search_notes(query: str, limit: int = 10):
        """Search markdown notes by text content."""
        return service.search_notes(query, limit)

    @server.tool("list_files")
    def list_files():
        """List files in the configured Obsidian vault."""
        return service.list_files()

    @server.tool("list_folders")
    def list_folders():
        """List folders in the configured Obsidian vault."""
        return service.list_folders()

    @server.tool("get_properties")
    def get_properties(path: str):
        """Return YAML frontmatter properties and version token for a note."""
        return service.get_properties(path)

    @server.tool("set_properties")
    def set_properties(
        path: str,
        properties: dict[str, Any],
        merge: bool = True,
        expected_version: str | None = None,
    ):
        """Set YAML frontmatter properties surgically (preserving comments and key order)."""
        return service.set_properties(
            path,
            properties,
            merge=merge,
            expected_version=expected_version,
        )

    @server.tool("delete_properties")
    def delete_properties(
        path: str,
        keys: list[str],
        expected_version: str | None = None,
    ):
        """Delete top-level YAML frontmatter keys surgically."""
        return service.delete_properties(path, keys, expected_version=expected_version)

    @server.tool("list_tags")
    def list_tags(min_count: int = 1, nested: bool = True):
        """List Obsidian tags across the vault with note counts."""
        return service.list_tags(min_count=min_count, nested=nested)

    @server.tool("find_notes_by_tag")
    def find_notes_by_tag(tag: str, include_nested: bool = True):
        """Find notes containing a tag (frontmatter or inline outside code blocks)."""
        return service.find_notes_by_tag(tag, include_nested=include_nested)

    @server.tool("add_tags")
    def add_tags(
        path: str,
        tags: list[str],
        expected_version: str | None = None,
    ):
        """Add validated tags to a note's frontmatter ``tags`` list."""
        return service.add_tags(path, tags, expected_version=expected_version)

    @server.tool("remove_tags")
    def remove_tags(
        path: str,
        tags: list[str],
        expected_version: str | None = None,
    ):
        """Remove tags from a note's frontmatter ``tags`` list (case-insensitive)."""
        return service.remove_tags(path, tags, expected_version=expected_version)

    @server.tool("rename_tag")
    def rename_tag(
        old: str,
        new: str,
        dry_run: bool = True,
        exception_rules: list[dict[str, Any]] | None = None,
    ):
        """Rename a tag and its nested children across the vault (``dry_run=True`` by default)."""
        return service.rename_tag(
            old,
            new,
            dry_run=dry_run,
            exception_rules=cast(list[ExceptionRule] | None, exception_rules),
        )

    @server.tool("daily_note_get")
    def daily_note_get(date: str | None = None):
        """Read today's daily note (or ISO ``YYYY-MM-DD`` *date*, server-local timezone)."""
        return service.daily_note_get(date=date)

    @server.tool("daily_note_create")
    def daily_note_create(date: str | None = None):
        """Idempotently create a daily note using vault config; returns existing note if present."""
        return service.daily_note_create(date=date)

    @server.tool("daily_note_append")
    def daily_note_append(
        content: str,
        date: str | None = None,
        section: str | None = None,
        expected_version: str | None = None,
    ):
        """Append content to a daily note (creating it if missing) and optional heading *section*."""
        return service.daily_note_append(
            content,
            date=date,
            section=section,
            expected_version=expected_version,
        )

    @server.tool("periodic_note_get")
    def periodic_note_get(period: str, date: str | None = None):
        """Read a ``daily``, ``weekly``, or ``monthly`` note for ISO ``YYYY-MM-DD`` *date*."""
        return service.periodic_note_get(period, date=date)

    @server.tool("periodic_note_create")
    def periodic_note_create(period: str, date: str | None = None):
        """Idempotently create a ``daily``, ``weekly``, or ``monthly`` note using vault config."""
        return service.periodic_note_create(period, date=date)

    @server.tool("periodic_note_append")
    def periodic_note_append(
        period: str,
        content: str,
        date: str | None = None,
        section: str | None = None,
        expected_version: str | None = None,
    ):
        """Append content to a ``daily``, ``weekly``, or ``monthly`` note and optional *section*."""
        return service.periodic_note_append(
            period,
            content,
            date=date,
            section=section,
            expected_version=expected_version,
        )

    @server.tool("list_attachments")
    def list_attachments(folder: str | None = None, ext: str | None = None):
        """List non-``.md`` attachments (excludes ``.obsidian``, ``.trash``, and temp files)."""
        return service.list_attachments(folder=folder, ext=ext)

    @server.tool("read_attachment")
    def read_attachment(path: str):
        """Return image content for common image types up to the byte cap, else metadata only."""
        payload = service.read_attachment(path)
        if payload.get("content_included"):
            return Image(data=payload["data"], format=payload["format"])
        return payload

    @server.tool("save_attachment")
    def save_attachment(path: str, data_base64: str, overwrite: bool = False):
        """Save a base64-encoded attachment (size-capped, allowlisted extensions, no silent overwrite)."""
        return service.save_attachment(path, data_base64, overwrite=overwrite)

    @server.tool("find_orphan_attachments")
    def find_orphan_attachments():
        """List non-``.md`` attachments not embedded or linked in any Markdown note."""
        return service.find_orphan_attachments()

    @server.tool("canvas_read")
    def canvas_read(path: str):
        """Read and validate a JSON Canvas 1.0 ``.canvas`` file."""
        return canvas.read(path)

    @server.tool("canvas_create")
    def canvas_create(
        path: str,
        nodes: list[dict[str, Any]] | None = None,
        edges: list[dict[str, Any]] | None = None,
        overwrite: bool = False,
    ):
        """Create a validated JSON Canvas 1.0 ``.canvas`` file."""
        return canvas.create(path, nodes=nodes, edges=edges, overwrite=overwrite)

    @server.tool("canvas_add_node")
    def canvas_add_node(
        path: str,
        node: dict[str, Any],
        expected_version: str | None = None,
    ):
        """Add a validated node to an existing ``.canvas`` file."""
        return canvas.add_node(path, node, expected_version=expected_version)

    @server.tool("canvas_add_edge")
    def canvas_add_edge(
        path: str,
        edge: dict[str, Any],
        expected_version: str | None = None,
    ):
        """Add a validated edge referencing existing nodes to a ``.canvas`` file."""
        return canvas.add_edge(path, edge, expected_version=expected_version)

    @server.tool("canvas_from_notes")
    def canvas_from_notes(
        path: str,
        paths: list[str],
        layout: str = "grid",
        overwrite: bool = False,
    ):
        """Create a ``.canvas`` file arranging *paths* in a deterministic ``grid`` or ``radial`` layout."""
        return canvas.from_notes(path, paths, layout=cast(Any, layout), overwrite=overwrite)


