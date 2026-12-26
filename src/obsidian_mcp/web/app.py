"""FastAPI application for the Obsidian MCP local Web UI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from obsidian_mcp.auth import (
    build_allowed_hosts,
    generate_token,
    is_host_allowed,
    is_origin_allowed,
    mask_secret,
    parse_extra_hosts,
    redact_secrets,
    verify_bearer_token,
)
from obsidian_mcp.config import AdapterMode, ObsidianMCPSettings, VaultConfig
from obsidian_mcp.errors import ApplicationError, ConflictError, PermissionDeniedError
from obsidian_mcp.knowledge.service import KnowledgeService
from obsidian_mcp.permissions import PermissionAction, PermissionProfile, PermissionService
from obsidian_mcp.plugins import (
    DataviewService,
    ExcalidrawService,
    OmnisearchService,
    TasksService,
    TemplaterService,
)
from obsidian_mcp.vault.service import VaultService

STATIC_DIR = Path(__file__).parent / "static"
BRAND_DIR = Path(__file__).parent.parent

# ── Request models ────────────────────────────────────────────────────

class ProfileUpdateRequest(BaseModel):
    profile: PermissionProfile

class NoteContentRequest(BaseModel):
    content: str
    expected_version: str | None = None

class MOCRequest(BaseModel):
    topic: str
    output_path: str | None = None
    limit: int = 20

class AtomicNoteRequest(BaseModel):
    path: str
    title: str
    content: str
    tags: list[str] | None = None
    aliases: list[str] | None = None
    source_links: list[str] | None = None

class DashboardRequest(BaseModel):
    path: str
    title: str
    tags: list[str] | None = None
    folders: list[str] | None = None
    include_tasks: bool = True
    include_recent: bool = True
    include_stats: bool = True

class DataviewFieldsRequest(BaseModel):
    path: str
    fields: dict[str, str]

class TaskCreateRequest(BaseModel):
    note_path: str
    text: str
    due: str | None = None
    scheduled: str | None = None
    priority: str | None = None
    recurrence: str | None = None
    section: str | None = None

class TaskNoteRequest(BaseModel):
    path: str
    title: str
    tasks: list[dict[str, Any]]
    tags: list[str] | None = None
    area: str | None = None

class TaskCompleteRequest(BaseModel):
    note_path: str
    task_text_fragment: str

class TemplateCreateRequest(BaseModel):
    name: str
    template_type: str
    custom_fields: list[str] | None = None
    tags: list[str] | None = None

class TemplateApplyRequest(BaseModel):
    template_name: str
    output_path: str
    variables: dict[str, str] | None = None
    title: str | None = None

class ExcalidrawArchitectureRequest(BaseModel):
    path: str
    title: str
    nodes: list[dict[str, Any]]
    edges: list[dict[str, str]]
    layout: str = "layered"

class ExcalidrawConceptMapRequest(BaseModel):
    path: str
    central_concept: str
    branches: list[dict[str, Any]]

class ExcalidrawAnnotateRequest(BaseModel):
    path: str
    text: str
    x: float = 40.0
    y: float = 40.0

class OmnisearchAliasRequest(BaseModel):
    path: str
    aliases: list[str]

class AdapterKeyRequest(BaseModel):
    api_key: str | None = None      # None = keep the stored key; "" = clear it
    host: str = "127.0.0.1"
    port: int = 27123

class ActiveVaultRequest(BaseModel):
    name: str

class VaultCreateRequest(BaseModel):
    name: str
    path: str
    description: str = ""
    adapter_mode: str = "auto"
    adapter_host: str = "127.0.0.1"
    adapter_port: int = Field(default=27123, ge=1, le=65535)
    adapter_api_key: str = ""

class VaultUpdateRequest(BaseModel):
    name: str | None = None
    path: str | None = None
    description: str | None = None
    adapter_mode: str | None = None
    adapter_host: str | None = None
    adapter_port: int | None = Field(default=None, ge=1, le=65535)
    adapter_api_key: str | None = None  # None = keep existing key; "" = clear it

class RulesUpdateRequest(BaseModel):
    rules: str   # raw multiline text — one rule per line


def _probe_vault_connection(cfg: Any) -> dict[str, Any]:
    """Probe filesystem readability and/or Obsidian Local REST API reachability.

    Never returns or logs ``cfg.adapter_api_key``.
    """
    from obsidian_mcp.config import AdapterMode

    mode = cfg.adapter_mode.value if hasattr(cfg.adapter_mode, "value") else str(cfg.adapter_mode)
    if mode == AdapterMode.REST.value or (mode == AdapterMode.AUTO.value and cfg.adapter_api_key):
        if not cfg.adapter_api_key:
            return {
                "ok": False,
                "mode": mode,
                "detail": "REST mode requires an API key.",
            }
        import httpx

        url = f"http://{cfg.adapter_host}:{cfg.adapter_port}/"
        try:
            resp = httpx.get(
                url,
                headers={"Authorization": f"Bearer {cfg.adapter_api_key}"},
                timeout=3.0,
            )
            ok = 200 <= resp.status_code < 400
            return {
                "ok": ok,
                "mode": "rest",
                "status_code": resp.status_code,
                "detail": (
                    f"REST API responded with HTTP {resp.status_code}."
                    if ok
                    else f"REST API returned HTTP {resp.status_code}."
                ),
            }
        except Exception as exc:
            safe_err = redact_secrets(str(exc), [cfg.adapter_api_key])
            return {
                "ok": False,
                "mode": "rest",
                "detail": f"Could not reach {url}: {safe_err}",
            }

    p = Path(cfg.path)
    if not p.exists():
        return {"ok": False, "mode": "filesystem", "detail": f"Folder does not exist: {p}"}
    if not p.is_dir():
        return {"ok": False, "mode": "filesystem", "detail": f"Path is not a directory: {p}"}
    try:
        next(p.iterdir(), None)
    except OSError as exc:
        return {"ok": False, "mode": "filesystem", "detail": f"Folder is not readable: {exc}"}
    return {"ok": True, "mode": "filesystem", "detail": f"Folder readable: {p}"}


# ── Factory ───────────────────────────────────────────────────────────

def create_web_app(
    settings: ObsidianMCPSettings,
    vault_service: VaultService | None = None,
    vault_registry: Any | None = None,
    *,
    auth_token: str | None = None,
) -> FastAPI:
    """Build the web UI.

    With a ``vault_registry`` holding several vaults the UI works on the *active*
    vault (``vault_service`` is then a ``VaultRouter``), offers a vault switcher,
    and keeps one REST API key / host / port **per vault**.
    """
    app = FastAPI(title="Obsidian MCP")
    multi = vault_registry is not None and len(vault_registry) > 1
    effective_token = (
        auth_token.strip()
        if auth_token is not None and auth_token.strip()
        else (settings.auth_token.strip() or generate_token())
    )
    allowed_hosts = build_allowed_hosts(
        settings.web_host,
        parse_extra_hosts(settings.allowed_hosts),
    )

    @app.middleware("http")
    async def _security_middleware(request: Request, call_next: Any) -> Any:
        if not is_host_allowed(request.headers.get("host"), allowed_hosts):
            return JSONResponse(
                status_code=403,
                content={
                    "detail": {
                        "code": "invalid_host",
                        "message": "Forbidden Host header.",
                    }
                },
            )
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if not is_origin_allowed(request.headers.get("origin"), allowed_hosts):
                return JSONResponse(
                    status_code=403,
                    content={
                        "detail": {
                            "code": "invalid_origin",
                            "message": "Cross-origin state-changing request rejected.",
                        }
                    },
                )
        if request.url.path.startswith("/api/"):
            if not verify_bearer_token(request.headers.get("authorization"), effective_token):
                return JSONResponse(
                    status_code=401,
                    headers={"WWW-Authenticate": "Bearer"},
                    content={
                        "detail": {
                            "code": "unauthorized",
                            "message": "Missing or invalid bearer token.",
                        }
                    },
                )
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        return response

    if vault_service is not None:
        vault = vault_service
    else:
        if settings.vault_path is None:
            raise ValueError("OBSIDIAN_MCP_VAULT_PATH must be set.")
        vault = VaultService(settings.vault_path)
    knowledge  = KnowledgeService(vault)
    dataview   = DataviewService(vault)
    tasks      = TasksService(vault)
    templater  = TemplaterService(vault)
    excalidraw = ExcalidrawService(vault)
    omnisearch = OmnisearchService(vault)

    from obsidian_mcp.activity import ActivityLog

    activity_log = ActivityLog(
        settings.activity_db_path or None,
        enabled=settings.activity_enabled,
        retention_days=settings.activity_retention_days,
        max_rows=settings.activity_max_rows,
    )

    # Live state (mutable within process)
    _state: dict[str, Any] = {
        "profile": settings.permission_profile,
        "adapter_key": settings.adapter_api_key,
        "adapter_host": settings.adapter_host,
        "adapter_port": settings.adapter_port,
        "rules": _load_rules(),
    }

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    # ── Helpers ───────────────────────────────────────────────────────

    def _perm() -> PermissionService:
        return PermissionService(_state["profile"])

    def _require(action: PermissionAction) -> None:
        try:
            _perm().require(action)
        except PermissionDeniedError as exc:
            raise HTTPException(status_code=403, detail=exc.to_public_dict()) from exc

    def _call(action: PermissionAction, fn, *args, **kwargs):
        _require(action)
        try:
            return fn(*args, **kwargs)
        except ApplicationError as exc:
            raise HTTPException(status_code=400, detail=exc.to_public_dict()) from exc

    # ── Root & brand assets ───────────────────────────────────────────

    @app.get("/")
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/brand/icon.png")
    def brand_icon():
        icon_path = BRAND_DIR / "icon.png"
        if not icon_path.is_file():
            raise HTTPException(status_code=404, detail="Icon not found.")
        return FileResponse(icon_path, media_type="image/png")

    @app.get("/favicon.ico")
    def favicon():
        ico_path = BRAND_DIR / "icon.ico"
        if not ico_path.is_file():
            ico_path = BRAND_DIR / "icon.png"
        if not ico_path.is_file():
            raise HTTPException(status_code=404, detail="Favicon not found.")
        return FileResponse(ico_path, media_type="image/x-icon")

    # ── Status ────────────────────────────────────────────────────────

    def _vault_cfg(name: str | None):
        """Resolve the vault an adapter-settings request is about (multi-vault only)."""
        assert vault_registry is not None
        try:
            return vault_registry.config(name or vault_registry.active_name)
        except ApplicationError as exc:
            raise HTTPException(status_code=404, detail=exc.to_public_dict()) from exc

    def _adapter_view(name: str | None) -> dict[str, Any]:
        if multi:
            cfg = _vault_cfg(name)
            return {"vault": cfg.name, "key": cfg.adapter_api_key, "host": cfg.adapter_host,
                    "port": cfg.adapter_port, "mode": cfg.adapter_mode.value}
        return {"vault": None, "key": _state["adapter_key"], "host": _state["adapter_host"],
                "port": _state["adapter_port"], "mode": settings.adapter_mode.value}

    def _ensure_registry():
        nonlocal vault_registry
        if vault_registry is None:
            from obsidian_mcp.vault.registry import VaultRegistry

            assert settings.vault_path is not None
            initial = VaultConfig(
                name="default",
                path=settings.vault_path,
                adapter_mode=settings.adapter_mode,
                adapter_api_key=_state["adapter_key"],
                adapter_host=_state["adapter_host"],
                adapter_port=_state["adapter_port"],
            )
            vault_registry = VaultRegistry([initial], default="default")
        return vault_registry

    def _vaults_payload() -> dict[str, Any]:
        if vault_registry is not None and len(vault_registry) > 1:
            return {
                "multi": True,
                "active": vault_registry.active_name,
                "vaults": vault_registry.list(),
            }
        if vault_registry is not None and len(vault_registry) == 1:
            vlist = vault_registry.list()
            return {
                "multi": False,
                "active": vault_registry.active_name,
                "vaults": vlist,
            }
        masked = mask_secret(_state["adapter_key"])
        return {
            "multi": False,
            "active": "default",
            "vaults": [{
                "name": "default",
                "path": str(settings.vault_path),
                "description": "",
                "active": True,
                "started": True,
                "rest_key_set": masked["set"],
                "rest_key_hint": masked["hint"],
                "rest_host": _state["adapter_host"],
                "rest_port": _state["adapter_port"],
                "adapter_mode": settings.adapter_mode.value,
            }],
        }

    def _parse_mode(raw: str) -> AdapterMode:
        try:
            return AdapterMode(raw.strip().lower())
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "invalid_mode",
                    "message": f"Invalid adapter mode {raw!r}; use auto, filesystem, or rest.",
                },
            ) from exc

    # ── Vaults ────────────────────────────────────────────────────────

    @app.get("/api/vaults")
    def list_vaults():
        """Configured vaults, which is active, and each vault's REST status (never the key)."""
        return _vaults_payload()

    @app.put("/api/vaults/active")
    def set_active_vault(req: ActiveVaultRequest):
        """Switch the vault the UI (and every API call below) works on."""
        if vault_registry is None or len(vault_registry) <= 1:
            raise HTTPException(status_code=400, detail={"code": "single_vault",
                                "message": "Only one vault is configured."})
        try:
            vault_registry.set_active(req.name)
        except ApplicationError as exc:
            raise HTTPException(status_code=404, detail=exc.to_public_dict()) from exc
        return _vaults_payload()

    @app.post("/api/vaults", status_code=201)
    def create_vault(req: VaultCreateRequest):
        """Register a new vault and persist the full vault list to .env."""
        nonlocal multi
        _require(PermissionAction.SETTINGS_UPDATE_ADAPTER_KEY)
        mode = _parse_mode(req.adapter_mode)
        if mode is AdapterMode.REST and not req.adapter_api_key.strip():
            raise HTTPException(
                status_code=400,
                detail={"code": "missing_api_key", "message": "REST mode requires an API key."},
            )
        try:
            cfg = VaultConfig(
                name=req.name,
                path=Path(req.path),
                description=req.description.strip(),
                adapter_mode=mode,
                adapter_host=req.adapter_host.strip() or "127.0.0.1",
                adapter_port=req.adapter_port,
                adapter_api_key=req.adapter_api_key.strip(),
            )
            reg = _ensure_registry()
            reg.add(cfg)
            multi = len(reg) > 1
            _persist_vaults_env(reg.configs())
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={"code": "invalid_vault", "message": str(exc)},
            ) from exc
        return _vaults_payload()

    @app.put("/api/vaults/{vault_name}")
    def update_vault(vault_name: str, req: VaultUpdateRequest):
        """Update one vault's name, path, description, mode, or REST credentials."""
        _require(PermissionAction.SETTINGS_UPDATE_ADAPTER_KEY)
        reg = _ensure_registry()
        mode = _parse_mode(req.adapter_mode) if req.adapter_mode is not None else None
        try:
            existing = reg.config(vault_name)
        except ApplicationError as exc:
            raise HTTPException(status_code=404, detail=exc.to_public_dict()) from exc

        effective_mode = mode if mode is not None else existing.adapter_mode
        effective_key = (
            existing.adapter_api_key
            if req.adapter_api_key is None
            else req.adapter_api_key.strip()
        )
        if effective_mode is AdapterMode.REST and not effective_key:
            raise HTTPException(
                status_code=400,
                detail={"code": "missing_api_key", "message": "REST mode requires an API key."},
            )
        try:
            reg.update(
                existing.name,
                new_name=req.name,
                path=Path(req.path) if req.path is not None else None,
                description=req.description.strip() if req.description is not None else None,
                adapter_mode=mode,
                adapter_host=(req.adapter_host.strip() or "127.0.0.1") if req.adapter_host is not None else None,
                adapter_port=req.adapter_port,
                adapter_api_key=None if req.adapter_api_key is None else req.adapter_api_key.strip(),
            )
            _persist_vaults_env(reg.configs())
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={"code": "invalid_vault", "message": str(exc)},
            ) from exc
        return _vaults_payload()

    @app.delete("/api/vaults/{vault_name}")
    def delete_vault(vault_name: str):
        """Unregister a vault from configuration (never deletes files on disk)."""
        nonlocal multi
        _require(PermissionAction.SETTINGS_UPDATE_ADAPTER_KEY)
        if vault_registry is None:
            raise HTTPException(
                status_code=400,
                detail={"code": "last_vault", "message": "Cannot remove the last configured vault."},
            )
        try:
            vault_registry.remove(vault_name)
            multi = len(vault_registry) > 1
            _persist_vaults_env(vault_registry.configs())
        except ApplicationError as exc:
            raise HTTPException(status_code=404, detail=exc.to_public_dict()) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={"code": "last_vault", "message": str(exc)},
            ) from exc
        return _vaults_payload()

    @app.post("/api/vaults/{vault_name}/test")
    def test_vault_connection(vault_name: str):
        """Probe one vault's filesystem readability or Local REST API reachability."""
        if vault_registry is not None:
            try:
                cfg = vault_registry.config(vault_name)
            except ApplicationError as exc:
                raise HTTPException(status_code=404, detail=exc.to_public_dict()) from exc
        else:
            if vault_name.strip().lower() != "default":
                raise HTTPException(
                    status_code=404,
                    detail={"code": "unknown_vault", "message": f"Unknown vault {vault_name!r}."},
                )
            assert settings.vault_path is not None
            cfg = VaultConfig(
                name="default",
                path=settings.vault_path,
                adapter_mode=settings.adapter_mode,
                adapter_api_key=_state["adapter_key"],
                adapter_host=_state["adapter_host"],
                adapter_port=_state["adapter_port"],
            )
        return _probe_vault_connection(cfg)

    # ── Status ────────────────────────────────────────────────────────

    @app.get("/api/status")
    def status():
        adapter_name, vault_error = "unknown", None
        try:
            if hasattr(vault, "_adapter"):
                adapter_name = type(vault._adapter).__name__
        except Exception as exc:          # active vault could not start (e.g. REST-only, Obsidian closed)
            adapter_name = "unavailable"
            vault_error = redact_secrets(str(exc), [_state["adapter_key"], effective_token])
        view = _adapter_view(None)
        out = {
            "server_name": settings.server_name,
            "vault_path": str(vault_registry.config(vault_registry.active_name).path)
            if multi and vault_registry is not None
            else str(settings.vault_path),
            "permission_profile": _state["profile"].value,
            "adapter": adapter_name,
            "adapter_key_set": bool(view["key"]),
            "adapter_host": view["host"],
            "adapter_port": view["port"],
        }
        if multi and vault_registry is not None:
            out.update(vault=vault_registry.active_name, vault_count=len(vault_registry))
        if vault_error:
            out["vault_error"] = vault_error
        return out

    # ── Settings: REST API key (per vault when several are configured) ──

    @app.get("/api/settings/adapter")
    def get_adapter_settings(vault_name: str | None = Query(default=None, alias="vault")):
        """Return a vault's adapter config (key write-only: never revealed or length-leaked)."""
        view = _adapter_view(vault_name)
        masked = mask_secret(view["key"])
        return {
            "vault": view["vault"],
            "set": masked["set"],
            "hint": masked["hint"],
            "host": view["host"],
            "port": view["port"],
            "mode": view["mode"],
        }

    @app.put("/api/settings/adapter")
    def update_adapter_settings(
        req: AdapterKeyRequest,
        vault_name: str | None = Query(default=None, alias="vault"),
    ):
        """Save REST API plugin connection details for one vault."""
        _require(PermissionAction.SETTINGS_UPDATE_ADAPTER_KEY)
        if multi and vault_registry is not None:
            cfg = _vault_cfg(vault_name)
            try:
                updated = vault_registry.update_adapter(
                    cfg.name,
                    api_key=req.api_key,        # None keeps the stored key
                    host=req.host,
                    port=req.port,
                )
            except ValueError as exc:           # e.g. two vaults would share one REST port
                raise HTTPException(status_code=400, detail={
                    "code": "invalid_vault_settings", "message": str(exc)}) from exc
            _persist_vaults_env(vault_registry.configs())
            masked = mask_secret(updated.adapter_api_key)
            return {
                "saved": True,
                "vault": updated.name,
                "set": masked["set"],
                "hint": masked["hint"],
                "host": updated.adapter_host,
                "port": updated.adapter_port,
            }
        new_key = _state["adapter_key"] if req.api_key is None else req.api_key
        _state["adapter_key"]  = new_key
        _state["adapter_host"] = req.host
        _state["adapter_port"] = req.port
        # Persist to .env (best-effort)
        _persist_adapter_env(new_key, req.host, req.port)
        masked = mask_secret(new_key)
        return {
            "saved": True,
            "set": masked["set"],
            "hint": masked["hint"],
            "host": req.host,
            "port": req.port,
        }

    @app.post("/api/settings/adapter/test")
    def test_adapter_connection(vault_name: str | None = Query(default=None, alias="vault")):
        """Probe one vault's configured REST API endpoint."""
        _require(PermissionAction.SETTINGS_UPDATE_ADAPTER_KEY)
        view = _adapter_view(vault_name)
        if not view["key"]:
            return {"vault": view["vault"], "reachable": False, "reason": "No API key configured."}
        try:
            from obsidian_mcp.adapters.rest_api import RestApiAdapter
            probe = RestApiAdapter(view["key"], view["host"], view["port"])
            reachable = probe.health_check()
            probe.close()
            return {"vault": view["vault"], "reachable": reachable,
                    "reason": "OK" if reachable else "Connection refused."}
        except Exception as exc:
            return {
                "vault": view["vault"],
                "reachable": False,
                "reason": redact_secrets(str(exc), [view["key"], effective_token]),
            }

    # ── AI Rules ──────────────────────────────────────────────────────

    @app.get("/api/rules")
    def get_rules():
        """Return current AI rules text."""
        return {"rules": _state["rules"]}

    @app.put("/api/rules")
    def update_rules(req: RulesUpdateRequest):
        """Save AI rules (persisted to .vault-rules file)."""
        _state["rules"] = req.rules
        _persist_rules(req.rules)
        count = len([line for line in req.rules.splitlines() if line.strip()])
        return {"saved": True, "rule_count": count}

    @app.get("/api/rules/system-prompt")
    def rules_system_prompt():
        """Return the full system prompt that gets injected into MCP sessions."""
        return {"system_prompt": _build_system_prompt(_state["rules"])}

    # ── Permissions ───────────────────────────────────────────────────

    @app.get("/api/permissions/profile")
    def get_permission_profile():
        return _perm().summary()

    @app.put("/api/permissions/profile")
    def update_permission_profile(req: ProfileUpdateRequest):
        _state["profile"] = req.profile
        return _perm().summary()

    @app.get("/api/permissions/matrix")
    def get_permissions_matrix():
        """Full tool permission matrix derived from permissions.py and annotations.py."""
        from obsidian_mcp.permissions import READ_ACTIONS
        from obsidian_mcp.tools.annotations import DESTRUCTIVE_TOOLS, TOOL_ACTION_MAP, human_title

        profiles_meta = [
            (
                PermissionProfile.READ_ONLY,
                "Read only",
                "AI clients can browse, search, and read notes, tags, tasks, and graphs without making any edits.",
            ),
            (
                PermissionProfile.SAFE_WRITE,
                "Safe write",
                "AI clients can read, create, and append notes and run plugin helpers. "
                "Delete, rename, move, and destructive overwrites stay blocked.",
            ),
            (
                PermissionProfile.ADMIN,
                "Admin",
                "Full access including deleting, renaming, moving notes, bulk find-and-replace, and tag renames.",
            ),
        ]
        services = {prof: PermissionService(prof) for prof, _, _ in profiles_meta}

        tools: list[dict[str, Any]] = []
        group_counts = {"read": 0, "write": 0, "destructive": 0}
        for tool_name, action in sorted(TOOL_ACTION_MAP.items()):
            if tool_name in DESTRUCTIVE_TOOLS:
                group = "destructive"
            elif action in READ_ACTIONS:
                group = "read"
            else:
                group = "write"
            group_counts[group] += 1
            allowed_map = {
                prof.value: services[prof].is_allowed(action)
                for prof, _, _ in profiles_meta
            }
            tools.append({
                "tool": tool_name,
                "title": human_title(tool_name),
                "action": action.value,
                "group": group,
                "allowed": allowed_map,
            })

        profiles = [
            {
                "id": prof.value,
                "label": label,
                "description": desc,
                "allowed_count": sum(1 for t in tools if t["allowed"][prof.value]),
                "total_count": len(tools),
            }
            for prof, label, desc in profiles_meta
        ]
        return {
            "active_profile": _state["profile"].value,
            "total": len(tools),
            "groups": group_counts,
            "profiles": profiles,
            "tools": tools,
            "per_tool_overrides_supported": False,
        }

    # ── Activity log (U02) ────────────────────────────────────────────

    @app.get("/api/activity")
    def list_activity(
        limit: int = Query(default=50, ge=1, le=200),
        before_id: int | None = Query(default=None),
        since_id: int | None = Query(default=None),
        vault_name: str | None = Query(default=None, alias="vault"),
        outcome: str | None = Query(default=None),
        tool: str | None = Query(default=None),
        q: str | None = Query(default=None),
    ):
        return {
            "enabled": activity_log.enabled,
            "events": activity_log.query(
                limit=limit,
                before_id=before_id,
                since_id=since_id,
                vault=vault_name or None,
                outcome=outcome or None,
                tool=tool or None,
                text=q or None,
            ),
        }

    @app.get("/api/activity/summary")
    def activity_summary(vault_name: str | None = Query(default=None, alias="vault")):
        return activity_log.summary(vault=vault_name or None)

    @app.delete("/api/activity")
    def clear_activity(vault_name: str | None = Query(default=None, alias="vault")):
        _require(PermissionAction.SETTINGS_UPDATE_ADAPTER_KEY)
        deleted = activity_log.clear(vault=vault_name or None)
        return {"cleared": True, "deleted": deleted}

    class RestoreActivityRequest(BaseModel):
        trash_path: str

    @app.post("/api/activity/restore")
    def restore_from_activity(req: RestoreActivityRequest):
        return _call(PermissionAction.RESTORE_NOTE, vault.restore_note, req.trash_path)

    # ── Overview & Review Links (U03) ─────────────────────────────────

    @app.get("/api/overview")
    def get_overview():
        from obsidian_mcp.tools.annotations import TOOL_ACTION_MAP

        perm = _perm()
        total_tools = len(TOOL_ACTION_MAP)
        allowed_tools = sum(1 for act in TOOL_ACTION_MAP.values() if perm.is_allowed(act))

        active_name = vault_registry.active_name if multi and vault_registry is not None else "default"
        adapter_name = "unknown"
        adapter_ok = False
        vault_error: str | None = None
        note_count: int | None = None
        index_info: dict[str, Any] = {"ready": False, "note_count": 0, "unresolved_count": 0, "updated_at": None}
        search_info: dict[str, Any] | None = None
        trash_count: int | None = None

        try:
            adapter = getattr(vault, "_adapter", None)
            if adapter is not None:
                adapter_name = type(adapter).__name__
                adapter_ok = bool(adapter.health_check())
            idx = getattr(vault, "_index", None)
            if idx is not None and hasattr(idx, "stats"):
                index_info = idx.stats()
                if index_info.get("ready"):
                    note_count = int(index_info["note_count"])
            if note_count is None and hasattr(vault, "_file_list_cache"):
                cache = vault._file_list_cache
                if cache is not None:
                    note_count = sum(1 for p in cache[0] if p.lower().endswith(".md"))
            if hasattr(vault, "search_index_status"):
                search_info = vault.search_index_status()
            if hasattr(vault, "_uses_local_filesystem") and vault._uses_local_filesystem():
                trash_dir = getattr(vault, "_vault_path", None)
                if trash_dir is not None:
                    tdir = Path(trash_dir) / ".trash"
                    if tdir.is_dir():
                        trash_count = sum(1 for p in tdir.rglob("*") if p.is_file())
                    else:
                        trash_count = 0
        except Exception as exc:
            adapter_name = "unavailable"
            adapter_ok = False
            vault_error = redact_secrets(str(exc), [_state["adapter_key"], effective_token])

        act_summary = activity_log.summary(vault=active_name if multi else None)

        # Honest health checks based strictly on verifiable signals.
        health: list[dict[str, Any]] = []
        if not adapter_ok:
            health.append({
                "id": "adapter",
                "status": "error",
                "message": "Adapter unreachable",
                "detail": vault_error or f"{adapter_name} health check failed. Check vault path or REST API settings.",
                "action_label": "Open Vaults",
                "action_route": "vaults",
            })
        else:
            health.append({
                "id": "adapter",
                "status": "ok",
                "message": f"{adapter_name} reachable",
                "detail": "Direct health check passed.",
            })

        if index_info.get("ready"):
            unresolved = int(index_info.get("unresolved_count", 0))
            if unresolved > 0:
                health.append({
                    "id": "links",
                    "status": "warn",
                    "message": f"{unresolved} unresolved link(s)",
                    "detail": "Links pointing to notes that do not exist yet.",
                    "action_label": "Review links",
                    "action_route": "review-links",
                })
            else:
                health.append({
                    "id": "links",
                    "status": "ok",
                    "message": "All indexed links resolve",
                    "detail": f"{index_info['note_count']} indexed note(s).",
                })
        else:
            health.append({
                "id": "index",
                "status": "warn",
                "message": "Backlink index not built yet",
                "detail": "Building or awaiting first vault scan (counts appear once ready).",
            })

        if act_summary["today_blocked"] > 0:
            health.append({
                "id": "blocked",
                "status": "warn",
                "message": f"{act_summary['today_blocked']} blocked call(s) today",
                "detail": f"Blocked by the '{_state['profile'].value}' permission profile.",
                "action_label": "View blocked",
                "action_route": "activity?outcome=blocked",
            })

        if trash_count is not None and trash_count > 0:
            health.append({
                "id": "trash",
                "status": "ok",
                "message": f"{trash_count} item(s) in .trash/",
                "detail": "Soft-deleted notes can be restored from Activity.",
            })

        status_label = "Adapter unreachable" if not adapter_ok else f"{adapter_name} ready"
        status_level = (
            "error"
            if not adapter_ok
            else ("warn" if any(h["status"] == "warn" for h in health) else "ok")
        )
        return {
            "vault": active_name,
            "adapter": adapter_name,
            "adapter_ok": adapter_ok,
            "status_label": status_label,
            "status_level": status_level,
            "profile": _state["profile"].value,
            "tools_allowed": allowed_tools,
            "tools_total": total_tools,
            "note_count": note_count,
            "index": index_info,
            "search_index": search_info,
            "activity": act_summary,
            "trash_count": trash_count,
            "health": health,
        }

    @app.get("/api/links/unresolved")
    def get_unresolved_links(limit: int = Query(default=200, ge=1, le=1000)):
        _require(PermissionAction.READ_NOTE)
        idx = getattr(vault, "_index", None)
        if idx is None or not hasattr(idx, "unresolved_links") or not idx.is_ready():
            return {"ready": False, "items": [], "total": 0}
        items, total = idx.unresolved_links(limit=limit)
        return {"ready": True, "items": items, "total": total}

    # ── Notes ─────────────────────────────────────────────────────────

    @app.get("/api/notes")
    def list_notes():
        return _call(PermissionAction.LIST_FILES, vault.list_files)

    @app.get("/api/notes/{path:path}")
    def read_note(path: str):
        return _call(PermissionAction.READ_NOTE, vault.read_note, path)

    @app.put("/api/notes/{path:path}")
    def update_note(path: str, req: NoteContentRequest):
        _require(PermissionAction.UPDATE_NOTE)
        try:
            return vault.update_note(path, req.content, expected_version=req.expected_version)
        except ConflictError as exc:
            raise HTTPException(status_code=409, detail=exc.to_public_dict()) from exc
        except ApplicationError as exc:
            raise HTTPException(status_code=400, detail=exc.to_public_dict()) from exc

    @app.get("/api/search")
    def search(q: str, limit: int = 10):
        return _call(PermissionAction.SEARCH_NOTES, vault.search_notes, q, limit)

    # ── Knowledge ─────────────────────────────────────────────────────

    @app.post("/api/tools/build-moc")
    def build_moc(req: MOCRequest):
        return _call(PermissionAction.BUILD_MOC, knowledge.build_moc, req.topic, req.output_path, req.limit)

    @app.post("/api/tools/create-atomic-note")
    def create_atomic_note(req: AtomicNoteRequest):
        return _call(PermissionAction.CREATE_ATOMIC_NOTE, knowledge.create_atomic_note,
                     req.path, req.title, req.content, req.tags, req.aliases, req.source_links)

    @app.get("/api/tools/relationship-graph")
    def relationship_graph(include_tag_edges: bool = False):
        return _call(
            PermissionAction.BUILD_RELATIONSHIP_GRAPH,
            knowledge.build_relationship_graph,
            include_tag_edges=include_tag_edges,
        )

    # ── Dataview ──────────────────────────────────────────────────────

    @app.get("/api/plugins/dataview/fields/{path:path}")
    def dataview_fields(path: str):
        return _call(PermissionAction.DATAVIEW_EXTRACT_FIELDS, dataview.extract_fields, path)

    @app.post("/api/plugins/dataview/fields")
    def dataview_add_fields(req: DataviewFieldsRequest):
        return _call(PermissionAction.DATAVIEW_ADD_FIELDS, dataview.add_inline_fields, req.path, req.fields)

    @app.post("/api/plugins/dataview/dashboard")
    def dataview_dashboard(req: DashboardRequest):
        return _call(PermissionAction.DATAVIEW_BUILD_DASHBOARD, dataview.build_dashboard,
                     req.path, req.title,
                     folders=req.folders, tags=req.tags,
                     include_tasks=req.include_tasks,
                     include_recent=req.include_recent,
                     include_stats=req.include_stats)

    @app.get("/api/plugins/dataview/query/table")
    def dataview_table_query(fields: str, folder: str = "", where: str = "", sort: str = "", limit: int = 0):
        field_list = [f.strip() for f in fields.split(",") if f.strip()]
        _require(PermissionAction.DATAVIEW_EXTRACT_FIELDS)
        return {"query": dataview.table_query(field_list, from_folder=folder,
                                               where=where or None, sort=sort or None,
                                               limit=limit or None)}

    @app.get("/api/plugins/dataview/query/task")
    def dataview_task_query(folder: str = "", where: str = "!completed", group_by: str = ""):
        _require(PermissionAction.DATAVIEW_EXTRACT_FIELDS)
        return {"query": dataview.task_query(from_folder=folder, where=where, group_by=group_by or None)}

    # ── Tasks ─────────────────────────────────────────────────────────

    @app.get("/api/plugins/tasks/list/{path:path}")
    def tasks_list(path: str, state: str = ""):
        return _call(PermissionAction.TASKS_LIST, tasks.list_tasks, path,
                     **{"state": state} if state else {})

    @app.get("/api/plugins/tasks/aggregate")
    def tasks_aggregate(state: str = "open", folder: str = "", due_before: str = "",
                        priority: str = "", limit: int = 50):
        kwargs: dict[str, Any] = {"state": state or None, "limit": limit}
        if folder:
            kwargs["folder"] = folder
        if due_before:
            kwargs["due_before"] = due_before
        if priority:
            kwargs["priority"] = priority
        return _call(PermissionAction.TASKS_AGGREGATE, tasks.aggregate_tasks, **kwargs)

    @app.post("/api/plugins/tasks/create")
    def tasks_create(req: TaskCreateRequest):
        return _call(PermissionAction.TASKS_CREATE, tasks.create_task,
                     req.note_path, req.text,
                     due=req.due, scheduled=req.scheduled,
                     priority=req.priority, recurrence=req.recurrence,
                     section=req.section)

    @app.post("/api/plugins/tasks/complete")
    def tasks_complete(req: TaskCompleteRequest):
        return _call(PermissionAction.TASKS_COMPLETE, tasks.complete_task,
                     req.note_path, req.task_text_fragment)

    @app.post("/api/plugins/tasks/note")
    def tasks_create_note(req: TaskNoteRequest):
        return _call(PermissionAction.TASKS_CREATE_NOTE, tasks.create_task_note,
                     req.path, req.title, req.tasks, tags=req.tags, area=req.area)

    # ── Templater ─────────────────────────────────────────────────────

    @app.get("/api/plugins/templater/list")
    def templater_list():
        return _call(PermissionAction.TEMPLATER_LIST, templater.list_templates)

    @app.get("/api/plugins/templater/read/{path:path}")
    def templater_read(path: str):
        return _call(PermissionAction.TEMPLATER_RENDER, templater.read_template, path)

    @app.post("/api/plugins/templater/apply")
    def templater_apply(req: TemplateApplyRequest):
        return _call(PermissionAction.TEMPLATER_APPLY, templater.apply_template,
                     req.template_name, req.output_path,
                     variables=req.variables, title=req.title)

    @app.post("/api/plugins/templater/create")
    def templater_create(req: TemplateCreateRequest):
        return _call(PermissionAction.TEMPLATER_CREATE, templater.create_template,
                     req.name, req.template_type,
                     custom_fields=req.custom_fields, tags=req.tags)

    # ── Excalidraw ────────────────────────────────────────────────────

    @app.post("/api/plugins/excalidraw/architecture")
    def excalidraw_architecture(req: ExcalidrawArchitectureRequest):
        return _call(PermissionAction.EXCALIDRAW_GENERATE, excalidraw.generate_architecture,
                     req.path, req.title, req.nodes, req.edges, layout=req.layout)

    @app.post("/api/plugins/excalidraw/concept-map")
    def excalidraw_concept_map(req: ExcalidrawConceptMapRequest):
        return _call(PermissionAction.EXCALIDRAW_CONCEPT_MAP, excalidraw.generate_concept_map,
                     req.path, req.central_concept, req.branches)

    @app.get("/api/plugins/excalidraw/parse/{path:path}")
    def excalidraw_parse(path: str):
        return _call(PermissionAction.EXCALIDRAW_PARSE, excalidraw.parse_elements, path)

    @app.post("/api/plugins/excalidraw/annotate")
    def excalidraw_annotate(req: ExcalidrawAnnotateRequest):
        return _call(PermissionAction.EXCALIDRAW_ANNOTATE, excalidraw.add_text_annotation,
                     req.path, req.text, x=req.x, y=req.y)

    # ── Omnisearch ────────────────────────────────────────────────────

    @app.get("/api/plugins/omnisearch/suggest-aliases/{path:path}")
    def omnisearch_suggest_aliases(path: str, limit: int = 5):
        return _call(PermissionAction.OMNISEARCH_SUGGEST_ALIASES,
                     omnisearch.suggest_aliases, path, limit)

    @app.post("/api/plugins/omnisearch/add-aliases")
    def omnisearch_add_aliases(req: OmnisearchAliasRequest):
        return _call(PermissionAction.OMNISEARCH_ADD_ALIASES,
                     omnisearch.add_aliases, req.path, req.aliases)

    @app.get("/api/plugins/omnisearch/suggest-keywords/{path:path}")
    def omnisearch_suggest_keywords(path: str, limit: int = 8):
        return _call(PermissionAction.OMNISEARCH_SUGGEST_KEYWORDS,
                     omnisearch.suggest_keywords, path, limit)

    @app.get("/api/plugins/omnisearch/poorly-indexed")
    def omnisearch_poorly_indexed(limit: int = 20):
        return _call(PermissionAction.OMNISEARCH_FIND_POORLY_INDEXED,
                     omnisearch.find_poorly_indexed_notes, limit)

    @app.get("/api/plugins/omnisearch/optimise/{path:path}")
    def omnisearch_optimise(path: str):
        return _call(PermissionAction.OMNISEARCH_OPTIMISE, omnisearch.optimise_note, path)

    return app


# ── Rules persistence helpers ─────────────────────────────────────────

_RULES_FILE = Path(".vault-rules")

_DEFAULT_RULES = """Never delete notes without explicit user confirmation.
Always add frontmatter (title, type, tags, created, status) to new notes.
Do not modify notes inside Archive/ or Templates/ folders unless explicitly asked.
When creating tasks, always include a due date.
Prefer atomic notes — one idea per file.
Always link new notes to at least one existing note or MOC.
Never overwrite existing frontmatter fields without reading them first.
Add at least two tags to every new note.
Use [[wikilinks]] for internal references, not markdown links.
Before bulk operations, confirm scope with the user."""

_PRESET_RULES: dict[str, str] = {
    "homelab": """Store all infrastructure notes under the HomeLab/ folder.
Tag every infrastructure note with #home-lab and a sub-tag like #home-lab/proxmox.
Always include an Architecture section in system notes.
Link new service notes to [[MOC - Home Infrastructure]].
Use the system template for any new service or tool note.""",
    "zettelkasten": """Every note must contain exactly one idea (atomic notes only).
Always assign a unique numeric ID prefix to note filenames.
New notes must link to at least one existing note (no orphans).
Use MOC notes to organise clusters of related ideas.
Tags should be sparse — only add a tag if it describes a meaningful category.""",
    "gtd": """All tasks must have a due date and a priority.
Capture notes go in Inbox/ — do not create notes directly in project folders.
Review notes in Inbox/ and move them during weekly review.
Every project must have a dedicated note with a task list.
Use the project template for all project notes.""",
    "safe": """Never create, update, or delete any file without explicit user instruction.
Do not infer intent — always confirm before writing.
Treat all vault operations as read-only unless the user explicitly says to write.
Never append to existing notes without showing the user what will be added first.""",
}


def _load_rules() -> str:
    """Load rules from .vault-rules file, or return defaults."""
    if _RULES_FILE.exists():
        try:
            return _RULES_FILE.read_text(encoding="utf-8")
        except OSError:
            pass
    return _DEFAULT_RULES


def _persist_rules(rules: str) -> None:
    """Save rules to .vault-rules file."""
    try:
        _RULES_FILE.write_text(rules, encoding="utf-8")
    except OSError:
        pass


_TOOL_GUIDANCE = (
    "EXCALIDRAW: never write drawing JSON or .excalidraw.md content yourself. "
    "Call excalidraw_get_schema once, then excalidraw_create_diagram (any diagram) or "
    "excalidraw_generate_flowchart with nodes and arrows — coordinates are optional. "
    "Change an existing drawing with excalidraw_edit_diagram."
)


def _build_system_prompt(rules: str) -> str:
    """Build the full system prompt injected at the start of each MCP session."""
    active_rules = [r.strip() for r in rules.splitlines() if r.strip() and not r.startswith("#")]
    if not active_rules:
        return (
            "You are an Obsidian vault assistant. No additional rules are configured.\n\n"
            + _TOOL_GUIDANCE
        )
    rules_block = "\n".join(f"  {i+1}. {r}" for i, r in enumerate(active_rules))
    return (
        "You are an Obsidian vault assistant with access to MCP tools that can read "
        "and write notes in the user's vault.\n\n"
        "VAULT RULES — You MUST follow these rules in every action:\n"
        + rules_block
        + "\n\nOnly deviate from these rules if the user explicitly overrides one in their message."
        + "\n\n"
        + _TOOL_GUIDANCE
    )


# ── .env persistence helper ───────────────────────────────────────────

def _persist_vaults_env(configs: list[Any]) -> None:
    """Best-effort: write every vault (with its own REST settings) to ``OBSIDIAN_MCP_VAULTS`` in .env.

    Paths are written with forward slashes so the JSON has no backslashes — python-dotenv
    treats ``\\`` inside single-quoted values as an escape, which would corrupt Windows paths.
    """
    env_path = Path(".env")
    payload = [
        {
            "name": c.name, "path": c.path.as_posix(), "description": c.description,
            "adapter_mode": c.adapter_mode.value, "adapter_api_key": c.adapter_api_key,
            "adapter_host": c.adapter_host, "adapter_port": c.adapter_port,
        }
        for c in configs
    ]
    value = json.dumps(payload, separators=(",", ":"), ensure_ascii=True).replace("'", "\\'")
    line = f"OBSIDIAN_MCP_VAULTS='{value}'"
    try:
        lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
        lines = [ln for ln in lines if not ln.startswith("OBSIDIAN_MCP_VAULTS=")]
        lines.append(line)
        env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        pass


def _persist_adapter_env(api_key: str, host: str, port: int) -> None:
    """Best-effort: update OBSIDIAN_MCP_ADAPTER_* lines in .env."""
    env_path = Path(".env")
    updates = {
        "OBSIDIAN_MCP_ADAPTER_API_KEY": api_key,
        "OBSIDIAN_MCP_ADAPTER_HOST": host,
        "OBSIDIAN_MCP_ADAPTER_PORT": str(port),
    }
    try:
        lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
        written: set[str] = set()
        new_lines = []
        for line in lines:
            matched = False
            for key, val in updates.items():
                if line.startswith(f"{key}=") or line.startswith(f"{key} ="):
                    new_lines.append(f"{key}={val}")
                    written.add(key)
                    matched = True
                    break
            if not matched:
                new_lines.append(line)
        for key, val in updates.items():
            if key not in written:
                new_lines.append(f"{key}={val}")
        env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    except OSError:
        pass  # Non-fatal — in-memory state already updated
