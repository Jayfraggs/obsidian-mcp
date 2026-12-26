"""Entry point for the Obsidian MCP server.

Usage:
    python -m obsidian_mcp           → MCP stdio server (for Claude Desktop)
    python -m obsidian_mcp web       → local Web UI
    python -m obsidian_mcp check     → validate config and exit
"""

from __future__ import annotations

import sys
import traceback


def _print_err(msg: str) -> None:
    """Write to stderr — the only channel Claude Desktop reads from the process."""
    print(msg, file=sys.stderr, flush=True)


def _build_vault_service():
    """Load settings, build adapter, return (settings, vault_service)."""
    from obsidian_mcp.adapters import AutoAdapter
    from obsidian_mcp.config import load_settings
    from obsidian_mcp.logging import configure_logging, get_logger
    from obsidian_mcp.vault.service import VaultService

    settings = load_settings()
    configure_logging(settings.log_level)
    logger = get_logger("main")

    logger.info("obsidian-mcp starting | vault=%s", settings.vault_path)

    adapter = AutoAdapter.from_settings(settings)
    logger.info("Adapter: %s", adapter.backend_name)

    vault_service = VaultService(
        settings.vault_path,
        adapter=adapter,
        delete_mode=settings.delete_mode,
        search_backend=settings.search_backend,
        attachment_max_bytes=settings.attachment_max_bytes,
        attachment_allowed_extensions=settings.attachment_allowed_extensions,
    )
    return settings, vault_service, logger


def _load_runtime():
    """Return ``(settings, vault_service, registry, logger)``.

    One configured vault → exactly the legacy path (``registry`` is None).
    Several vaults → a ``VaultRegistry`` plus a ``VaultRouter`` that stands in for
    the vault service; only the default vault is started here, the rest start on
    first use so one offline Obsidian instance cannot block the server.
    """
    from obsidian_mcp.config import load_settings

    settings = load_settings()
    if len(getattr(settings, "vaults", ()) or ()) > 1:
        from obsidian_mcp.logging import configure_logging, get_logger
        from obsidian_mcp.vault.registry import VaultRegistry, VaultRouter, build_vault_service

        configure_logging(settings.log_level)
        logger = get_logger("main")
        registry = VaultRegistry(
            settings.vaults,
            default=settings.default_vault,
            factory=lambda cfg: build_vault_service(
                cfg,
                delete_mode=settings.delete_mode,
                search_backend=settings.search_backend,
                attachment_max_bytes=settings.attachment_max_bytes,
                attachment_allowed_extensions=settings.attachment_allowed_extensions,
            ),
        )
        logger.info(
            "obsidian-mcp starting | %d vaults: %s | default=%s",
            len(registry), ", ".join(registry.names()), registry.default_name,
        )
        registry.start_default()
        return settings, VaultRouter(registry), registry, logger
    settings, vault_service, logger = _build_vault_service()
    return settings, vault_service, None, logger


def _parse_mcp_args(argv: list[str] | None = None):
    import argparse

    parser = argparse.ArgumentParser(
        prog="obsidian-mcp",
        description="Obsidian MCP server (stdio by default; optional authenticated streamable-http).",
    )
    parser.add_argument(
        "--transport",
        choices=("stdio", "streamable-http"),
        default=None,
        help="Transport protocol (default: stdio or OBSIDIAN_MCP_TRANSPORT).",
    )
    parser.add_argument("--host", default=None, help="Bind host for streamable-http (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=None, help="Bind port for streamable-http (default: 8000).")
    parser.add_argument("--path", default=None, help="Endpoint path for streamable-http (default: /mcp).")
    parser.add_argument(
        "--allow-remote",
        action="store_true",
        help="Allow binding streamable-http to a non-loopback host (requires auth token).",
    )
    return parser.parse_args(argv)


def main() -> None:
    """Run the MCP server (stdio by default, or authenticated streamable-http)."""
    try:
        from obsidian_mcp.server import create_server
        from obsidian_mcp.tools.core import register_core_tools
        from obsidian_mcp.tools.knowledge import register_knowledge_tools
        from obsidian_mcp.tools.plugins import register_plugin_tools
        from obsidian_mcp.web.app import _build_system_prompt, _load_rules

        cli_argv = sys.argv[1:]
        if cli_argv and cli_argv[0].lower() == "mcp":
            cli_argv = cli_argv[1:]
        args = _parse_mcp_args(cli_argv)

        settings, vault_service, registry, logger = _load_runtime()
        transport = (args.transport or settings.transport or "stdio").strip().lower()
        if transport not in ("stdio", "streamable-http"):
            raise ValueError(
                f"Unsupported transport {transport!r}. Expected 'stdio' or 'streamable-http'."
            )

        rules = _load_rules()
        rule_count = len(
            [line for line in rules.splitlines() if line.strip() and not line.startswith("#")]
        )
        logger.info("Loaded %d vault rules.", rule_count)
        system_prompt = _build_system_prompt(rules)

        if transport == "streamable-http":
            import uvicorn

            from obsidian_mcp.auth import generate_token, is_loopback_host, validate_bind_host
            from obsidian_mcp.http_transport import build_transport_security, create_http_mcp_app

            http_host = args.host or settings.http_host
            http_port = args.port if args.port is not None else settings.http_port
            http_path = args.path or settings.http_path
            allow_remote = settings.allow_remote or bool(args.allow_remote)
            token = settings.auth_token.strip() or generate_token()

            validate_bind_host(http_host, auth_enabled=bool(token), allow_remote=allow_remote)
            if not is_loopback_host(http_host):
                logger.warning(
                    "Streamable HTTP MCP binding to non-loopback host %s with --allow-remote enabled. "
                    "Terminate TLS at a reverse proxy or tunnel; keep the bearer token private.",
                    http_host,
                )

            transport_sec = build_transport_security(http_host)
            server = create_server(
                settings,
                tool_registrars=(
                    register_core_tools,
                    register_knowledge_tools,
                    register_plugin_tools,
                ),
                vault_service=vault_service,
                system_prompt=system_prompt,
                vault_registry=registry,
                host=http_host,
                port=http_port,
                streamable_http_path=http_path,
                transport_security=transport_sec,
            )
            http_app = create_http_mcp_app(server, settings, auth_token=token, host=http_host)

            logger.info("Building backlink index and starting watcher …")
            vault_service.start()
            display_host = "127.0.0.1" if http_host in ("0.0.0.0", "") else http_host
            logger.info("Streamable HTTP MCP ready at http://%s:%s%s", display_host, http_port, http_path)
            # Print token once directly to stdout — never emit it via logging handlers.
            print(
                f"\nMCP Streamable HTTP: http://{display_host}:{http_port}{http_path}\n"
                f"Authorization: Bearer {token}\n",
                flush=True,
            )
            try:
                uvicorn.run(
                    http_app,
                    host=http_host,
                    port=http_port,
                    log_level=settings.log_level.value.lower(),
                )
            finally:
                vault_service.stop()
            return

        server = create_server(
            settings,
            tool_registrars=(
                register_core_tools,
                register_knowledge_tools,
                register_plugin_tools,
            ),
            vault_service=vault_service,
            system_prompt=system_prompt,
            vault_registry=registry,
        )

        logger.info("Building backlink index and starting watcher …")
        vault_service.start()          # multi-vault: no-op for the already-started default vault

        logger.info("MCP server ready — waiting for client.")
        try:
            server.run()  # blocks on stdio
        finally:
            vault_service.stop()

    except KeyboardInterrupt:
        _print_err("[obsidian-mcp] Stopped.")
        sys.exit(0)

    except Exception as exc:
        # Print a clean error to stderr so Claude Desktop shows it in logs
        _print_err("\n[obsidian-mcp] STARTUP ERROR — server could not start.\n")
        _print_err(f"  {type(exc).__name__}: {exc}\n")

        # Common actionable hints
        msg = str(exc).lower()
        if "vault path" in msg or "does not exist" in msg:
            _print_err(
                "  -> Check OBSIDIAN_MCP_VAULT_PATH in your .env or claude_desktop_config.json"
            )
            _print_err("  -> Path must be absolute and must already exist")
        elif "no such file" in msg or "cannot find" in msg:
            _print_err("  -> A required file or directory was not found")
            _print_err("  -> Run: uv pip install -e . (from the obsidian-mcp project folder)")
        elif "permission" in msg or "access" in msg:
            _print_err("  -> Permission denied - check folder permissions on the vault")
        elif "adapter_api_key" in msg or "api_key" in msg:
            _print_err(
                "  -> REST API key issue - set OBSIDIAN_MCP_ADAPTER_MODE=filesystem to bypass"
            )
        elif "module" in msg or "import" in msg:
            _print_err("  -> Missing dependency - run: uv pip install -e .")

        _print_err("\nFull traceback:")
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)


def web_main() -> None:
    """Run the local Web UI HTTP server."""
    try:
        import webbrowser

        import uvicorn

        from obsidian_mcp.auth import generate_token, is_loopback_host, validate_bind_host
        from obsidian_mcp.web.app import create_web_app

        args = set(sys.argv[2:])
        settings, vault_service, registry, logger = _load_runtime()
        allow_remote = settings.allow_remote or ("--allow-remote" in args)
        open_browser = "--open" in args
        token = settings.auth_token.strip() or generate_token()

        validate_bind_host(
            settings.web_host,
            auth_enabled=bool(token),
            allow_remote=allow_remote,
        )
        if not is_loopback_host(settings.web_host):
            logger.warning(
                "Web UI binding to non-loopback host %s with --allow-remote enabled. "
                "Keep the bearer token private and prefer a TLS reverse proxy.",
                settings.web_host,
            )

        logger.info("Building backlink index and starting watcher …")
        vault_service.start()
        logger.info("Web UI starting at http://%s:%s", settings.web_host, settings.web_port)

        display_host = (
            "127.0.0.1" if settings.web_host in ("0.0.0.0", "") else settings.web_host
        )
        url = f"http://{display_host}:{settings.web_port}/#token={token}"
        # Print once directly to stdout — never emit the token via logging handlers.
        print(f"\nOpen Web UI: {url}\n", flush=True)
        if open_browser:
            webbrowser.open(url)

        try:
            uvicorn.run(
                create_web_app(
                    settings,
                    vault_service=vault_service,
                    vault_registry=registry,
                    auth_token=token,
                ),
                host=settings.web_host,
                port=settings.web_port,
                log_level=settings.log_level.value.lower(),
            )
        finally:
            vault_service.stop()

    except KeyboardInterrupt:
        print("\n[obsidian-mcp-web] Stopped.", flush=True)
        sys.exit(0)

    except Exception as exc:
        _print_err(f"\n[obsidian-mcp-web] ERROR: {type(exc).__name__}: {exc}")
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)


def check_config() -> None:
    """Validate configuration and print a status report. Exits 0 on success."""
    try:
        from obsidian_mcp.config import load_settings
        settings = load_settings()
        print(f"[OK] vault_path:          {settings.vault_path}")
        print(f"[OK] adapter_mode:        {settings.adapter_mode.value}")
        print(f"[OK] permission_profile:  {settings.permission_profile.value}")
        print(f"[OK] templates_folder:    {settings.templates_folder}")
        print(f"[OK] web_port:            {settings.web_port}")
        api_key_status = "set" if settings.adapter_api_key else "not set (filesystem mode)"
        print(f"[OK] adapter_api_key:     {api_key_status}")

        vaults = list(getattr(settings, "vaults", ()) or ())
        if len(vaults) > 1:
            return _check_multi_vault(settings, vaults)

        from obsidian_mcp.adapters import AutoAdapter
        adapter = AutoAdapter.from_settings(settings)
        alive = adapter.health_check()
        adapter_status = "reachable" if alive else "ERROR: unreachable"
        print(f"[OK] adapter backend:     {adapter.backend_name} ({adapter_status})")

        if not alive:
            print("\n[ERROR] Vault is unreachable - check OBSIDIAN_MCP_VAULT_PATH")
            sys.exit(1)

        print("\nAll checks passed. Run with: python -m obsidian_mcp")
        sys.exit(0)

    except Exception as exc:
        print(f"\n[ERROR] Configuration error: {exc}")
        traceback.print_exc()
        sys.exit(1)


def _check_multi_vault(settings, vaults) -> None:
    """Report every configured vault and its own adapter.  Exits 1 if the default vault is unreachable."""
    from obsidian_mcp.adapters import AutoAdapter

    print(f"[OK] vaults configured:   {len(vaults)} (default: {settings.default_vault})")
    default_ok = True
    unreachable: list[str] = []
    for cfg in vaults:
        try:
            adapter = AutoAdapter.from_settings(cfg)
            alive = adapter.health_check()
            status = f"{adapter.backend_name} ({'reachable' if alive else 'ERROR: unreachable'})"
        except Exception as exc:           # a vault in rest-only mode whose Obsidian is closed
            alive, status = False, f"ERROR: {exc}"
        marker = "OK" if alive else "ERROR"
        key = "own REST key" if cfg.adapter_api_key else "no REST key (direct file access)"
        print(f"[{marker}] vault {cfg.name}: {cfg.path}")
        print(f"        adapter: {status}; {key}; mode={cfg.adapter_mode.value}")
        if not alive:
            unreachable.append(cfg.name)
        if cfg.name == settings.default_vault and not alive:
            default_ok = False
    if not default_ok:
        print("\n[ERROR] The default vault is unreachable - check its path / REST settings")
        sys.exit(1)
    if unreachable:
        print(f"\n[WARN] Default vault is fine, but not reachable: {', '.join(unreachable)}. "
              "The server will start; those vaults will report an error when used "
              "(open Obsidian with its Local REST API plugin, or fix the key/port).")
    else:
        print("\nAll checks passed.")
    print("Run with: python -m obsidian_mcp")
    sys.exit(0)


# ── Dispatcher ────────────────────────────────────────────────────────
# Supports both entry-point scripts and `python -m obsidian_mcp [mode]`

if __name__ == "__main__":
    cmd = sys.argv[1].lower() if len(sys.argv) > 1 else "mcp"
    if cmd == "web":
        web_main()
    elif cmd in ("check", "validate", "config"):
        check_config()
    elif cmd == "mcp":
        main()
    else:
        _print_err(f"Unknown command: {cmd}")
        _print_err("Usage: python -m obsidian_mcp [mcp|web|check]")
        sys.exit(1)
