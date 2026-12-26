<div align="center">

![Obsidian MCP Banner](assets/obsidian-mcp.jpg)

# Obsidian MCP

**Connect Claude Desktop, VS Code agents, and any MCP-compatible LLM directly to your Obsidian vault — with a built-in Web Control Room.**

[![CI](https://github.com/Jayfraggs/obsidian-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/Jayfraggs/obsidian-mcp/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![MCP SDK](https://img.shields.io/badge/MCP_SDK-1.22%E2%80%931.x-535CE0)
![Tools](https://img.shields.io/badge/MCP_tools-101-4F56D8)
![Tests](https://img.shields.io/badge/tests-365%2B_passing-14623A)
![License: MIT](https://img.shields.io/badge/license-MIT-blue)

Supports **Dataview · Tasks · Templater · Excalidraw · Kanban · Omnisearch · JSON Canvas 1.0**

[Quick Start](#-quick-start) · [What's New](#-whats-new) · [Web UI](#-web-ui-control-room) · [Connect Clients](#-connect-your-ai-client) · [Plugins](#-plugin-reference) · [Docs](#-developer-docs)

</div>

---

https://github.com/user-attachments/assets/61d7bfbc-26fe-412c-8389-62e2c9785b6d

> [!TIP]
> **New to Obsidian MCP?** Run `python setup_wizard.py` (Python 3.11+ only) to install dependencies, configure one or more vaults, merge Claude Desktop config, and create a desktop launcher automatically.

---

## ✨ What's New

Recent updates add safety, speed, richer vault coverage, MCP resources/prompts, Streamable HTTP, and a completely redesigned local Web UI:

| Category | Highlights |
|---|---|
| **🖥️ Web UI Control Room** | Zero-build ES-module interface with dark/light themes, **Overview** stats & health checks, **Review Links**, **Vault Manager**, server-derived **Permissions Matrix**, live **Activity Log**, **`Ctrl/Cmd+K` Command Palette**, **25-tool Plugin Workbench**, upgraded **Notes** (conflict dialog, preview, `Ctrl+S`), **Search**, and pan/zoom **SVG Graph**. |
| **🛡️ Safety & Concurrency** | Atomic writes (`fsync` + retry replace), `sha256:` optimistic concurrency (`expected_version` / HTTP `409`), **link-aware rename & move** (`update_links=True` by default with `dry_run` + rollback), and **recoverable soft delete** to `.trash/` (`list_trash`, `restore_note`). |
| **⚡ SQLite FTS5 Search** | Persistent WAL-mode FTS5 search index (`OBSIDIAN_MCP_SEARCH_BACKEND=fts`) with `(mtime_ns, size)` incremental sync, BM25 title/heading/tag boosts, and automatic `rapidfuzz` fallback. |
| **🧩 Richer Vault Tools (101)** | Surgical frontmatter **properties & tags** (8 tools), **daily & periodic notes** reading `.obsidian/` settings (6 tools), safe **attachments** (4 tools, 5 MiB cap), and **JSON Canvas 1.0** (5 tools) with strict validation. |
| **📡 MCP Resources, Prompts & HTTP** | Read-only resources (`obsidian://vaults`, `obsidian://{vault}/note/{path}`, `obsidian://{vault}/tags`), **6 workflow prompts**, central **`ToolAnnotations`** hints, and optional authenticated **Streamable HTTP** transport (`--transport streamable-http`) with per-session active-vault isolation. |
| **🔐 Security Hardening** | Bearer-token auth on Web UI `/api/*` and HTTP MCP endpoints, `#token=` fragment bootstrap, `Host` & `Origin` checks, write-only masked REST API keys (`{"set", "hint"}`), and `--allow-remote` guard for non-loopback binds. |

See [CHANGELOG.md](CHANGELOG.md) for full details on default-behaviour changes (`update_links=True`, `delete_mode=trash`, `search_backend=fts`, tokenized Web UI).

---

## 📋 Table of Contents

- [Requirements](#-requirements)
- [Quick Start](#-quick-start)
- [Configuration](#-configuration)
- [Running the Server](#-running-the-server)
- [Connect Your AI Client](#-connect-your-ai-client)
- [Web UI Control Room](#-web-ui-control-room)
- [Multiple Vaults & REST API](#-multiple-vaults--local-rest-api)
- [AI Rules & Permissions](#-ai-rules--permissions)
- [Plugin Reference](#-plugin-reference)
- [Troubleshooting](#-troubleshooting)
- [Developer Docs & Project Structure](#-developer-docs--project-structure)

---

## 🧰 Requirements

| Requirement | Minimum |
|---|---|
| Python | **3.11+** |
| Package manager | `uv` (recommended) or `pip` |
| Obsidian | Any version (plain markdown vault; REST plugin optional) |

---

## 🚀 Quick Start

### Option A — Setup Wizard (recommended)

```bash
git clone https://github.com/Jayfraggs/obsidian-mcp.git
cd obsidian-mcp
python setup_wizard.py   # or python3 setup_wizard.py on systems where python is Python 2
```

The wizard installs `uv` (if missing), walks through Local REST API setup and multi-vault configuration, writes `.env`, merges your Claude Desktop config, runs `uv sync`, and creates a desktop shortcut for the tray launcher.

### Option B — `uv` (manual)

```bash
git clone https://github.com/Jayfraggs/obsidian-mcp.git
cd obsidian-mcp
uv sync
cp .env.example .env
# Edit .env and set OBSIDIAN_MCP_VAULT_PATH
```

### Option C — `pip` (manual)

```bash
git clone https://github.com/Jayfraggs/obsidian-mcp.git
cd obsidian-mcp
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
```

---

## ⚙️ Configuration

All settings use the `OBSIDIAN_MCP_` prefix in `.env` (see [.env.example](.env.example)):

```env
# ── Required ────────────────────────────────────────────────────────
OBSIDIAN_MCP_VAULT_PATH=/absolute/path/to/your/ObsidianVault

# ── Server & safety ─────────────────────────────────────────────────
OBSIDIAN_MCP_SERVER_NAME=obsidian-mcp
OBSIDIAN_MCP_LOG_LEVEL=INFO               # DEBUG | INFO | WARNING | ERROR
OBSIDIAN_MCP_PERMISSION_PROFILE=safe_write # read_only | safe_write | admin
OBSIDIAN_MCP_DELETE_MODE=trash            # trash (recoverable .trash/) | permanent

# ── Search & attachments ────────────────────────────────────────────
OBSIDIAN_MCP_SEARCH_BACKEND=fts           # fts (SQLite FTS5 + fallback) | fuzzy
OBSIDIAN_MCP_ATTACHMENT_MAX_BYTES=5242880 # 5 MiB default
OBSIDIAN_MCP_ATTACHMENT_ALLOWED_EXTENSIONS= # blank = safe built-in defaults

# ── Vault adapter (optional Local REST API) ─────────────────────────
OBSIDIAN_MCP_ADAPTER_MODE=auto            # auto | rest | filesystem
OBSIDIAN_MCP_ADAPTER_API_KEY=
OBSIDIAN_MCP_ADAPTER_HOST=127.0.0.1
OBSIDIAN_MCP_ADAPTER_PORT=27123

# ── Web UI ──────────────────────────────────────────────────────────
OBSIDIAN_MCP_WEB_HOST=127.0.0.1
OBSIDIAN_MCP_WEB_PORT=8765
OBSIDIAN_MCP_AUTH_TOKEN=                  # blank = random token per startup
OBSIDIAN_MCP_ALLOW_REMOTE=false           # required true (or --allow-remote) for non-loopback
OBSIDIAN_MCP_ALLOWED_HOSTS=               # extra Host headers (comma-separated)

# ── Streamable HTTP MCP transport (optional) ────────────────────────
OBSIDIAN_MCP_TRANSPORT=stdio              # stdio | streamable-http
OBSIDIAN_MCP_HTTP_HOST=127.0.0.1
OBSIDIAN_MCP_HTTP_PORT=8000
OBSIDIAN_MCP_HTTP_PATH=/mcp

# ── Templater ───────────────────────────────────────────────────────
OBSIDIAN_MCP_TEMPLATES_FOLDER=Templates
```

> **Windows paths:** Use forward slashes (`C:/Users/Alice/Documents/MyVault`) inside `.env`.

---

## ▶️ Running the Server

| Mode | Command | Notes |
|---|---|---|
| **GUI Tray Launcher** | `python server_launcher.py` | Start / Stop / Restart, live log tail, status tray icon |
| **MCP (`stdio`, default)** | `uv run obsidian-mcp` (or `python -m obsidian_mcp`) | Standard transport for Claude Desktop & IDE clients |
| **MCP (Streamable HTTP)** | `uv run obsidian-mcp --transport streamable-http --port 8000` | Authenticated remote/multi-client endpoint with per-session active vault ([guide](DOCS/features/streamable-http.md)) |
| **Web UI Control Room** | `uv run obsidian-mcp-web` | Local browser UI at `http://127.0.0.1:8765` (open the tokenized URL printed at startup) |
| **Health Check** | `python -m obsidian_mcp check` | Verifies config, vault access, and adapters |

> [!IMPORTANT]
> **Authentication:** Both `obsidian-mcp-web` and `--transport streamable-http` require a bearer token (auto-generated on startup if `OBSIDIAN_MCP_AUTH_TOKEN` is blank). Open the exact `/#token=…` URL printed in the terminal — the browser stores the token in `sessionStorage` and strips it from the address bar.

---

## 🔌 Connect Your AI Client

### Claude Desktop (`stdio`)

> Skip to **Restart Claude Desktop** if you used `setup_wizard.py`.

| OS | Config file path |
|---|---|
| macOS | `~/Library/Application Support/Claude/claude_desktop_config.json` |
| Windows | `%APPDATA%\Claude\claude_desktop_config.json` |
| Linux | `~/.config/Claude/claude_desktop_config.json` |

```json
{
  "mcpServers": {
    "obsidian": {
      "command": "uv",
      "args": ["--directory", "/absolute/path/to/obsidian-mcp", "run", "obsidian-mcp"],
      "env": {
        "OBSIDIAN_MCP_VAULT_PATH": "/absolute/path/to/your/ObsidianVault"
      }
    }
  }
}
```

Restart Claude Desktop, verify the `obsidian` server appears in the tools menu, and try:
> *"List the notes in my vault"* · *"Create today's daily note and add a task"* · *"Build a Dataview dashboard for Projects"*

<details>
<summary><b>Other MCP clients (Open WebUI, Continue.dev, LM Studio, Cline, Streamable HTTP / OpenAI)</b></summary>

- **Open WebUI / Ollama:** Admin → Tools → Add Tool → Type `MCP` → command `uv --directory /path/to/obsidian-mcp run obsidian-mcp`.
- **LM Studio (0.3.6+):** Settings → MCP Servers → Add with the same command and `OBSIDIAN_MCP_VAULT_PATH`.
- **Continue.dev / Cline / Roo Code:** Add the same `mcpServers` block as Claude Desktop.
- **Streamable HTTP (remote / OpenAI Responses API):** Run `obsidian-mcp --transport streamable-http --host 127.0.0.1 --port 8000` (add `--allow-remote` only behind TLS / trusted network), then point your client at `http://<host>:8000/mcp` with `Authorization: Bearer <token>`. See [DOCS/features/streamable-http.md](DOCS/features/streamable-http.md).

</details>

---

## 🖥️ Web UI Control Room

A zero-build, zero-CDN ES-module Web UI (`232.2 KiB` total uncompressed across 24 static files) serving the package icon directly at `/brand/icon.png`.

| Light Mode | Dark Mode |
| :---: | :---: |
| ![Overview Light](DOCS/images/01_overview_light.png) | ![Overview Dark](DOCS/images/02_overview_dark.png) |

| Vault Manager | Permissions Matrix |
| :---: | :---: |
| ![Vault Manager](DOCS/images/06_vaults_light.png) | ![Permissions Matrix](DOCS/images/07_permissions_light.png) |

<details>
<summary><b>More screenshots (Notes, Search, Graph, Plugin Workbench, Activity, Command Palette, Review Links, Mobile)</b></summary>

| Notes (conflict guard & preview) | Search (debounced & highlighted) |
| :---: | :---: |
| ![Notes](DOCS/images/03_notes_light.png) | ![Search](DOCS/images/04_search_light.png) |

| Relationship Graph (SVG pan/zoom) | Plugin Workbench (25 tools) |
| :---: | :---: |
| ![Graph](DOCS/images/05_graph_light.png) | ![Plugin Workbench](DOCS/images/08_plugins_workbench_light.png) |

| Live Activity Log | Command Palette (`Ctrl+K`) |
| :---: | :---: |
| ![Activity](DOCS/images/09_activity_light.png) | ![Command Palette](DOCS/images/10_command_palette_dark.png) |

| Review Links | Mobile (`390×844`) |
| :---: | :---: |
| ![Review Links](DOCS/images/12_review_links_light.png) | <img src="DOCS/images/11_mobile_overview_390.png" width="260" alt="Mobile 390px Overview" /> |

</details>

### Views & Shortcuts

| View | Purpose |
|---|---|
| **Overview** | Note & tool counts, live activity (2/3), verifiable health checks (1/3), quick actions |
| **Notes** | Folder-grouped list, Edit/Preview, `expected_version` `409` conflict prompt, unsaved guard, `Ctrl/Cmd+S`, **Open in Obsidian** |
| **Search** | Debounced search (`AbortController`), highlighted snippets, score badges, arrow-key navigation |
| **Graph** | Lightweight SVG wikilink graph with pan/zoom, filter, `include_tag_edges` toggle, and `150`-node cap guard |
| **Plugins Workbench** | Unified list-and-detail runner for all 25 Knowledge, Dataview, Tasks, Templater, Excalidraw & Omnisearch routes |
| **Vaults** | Add / edit / test / switch / unregister vaults (shared `.env` store; write-only masked REST keys) |
| **Permissions** | Live server-derived matrix from `permissions.py`, Admin confirmation dialog, blocked-calls banner |
| **Activity** | Cross-process SQLite WAL feed of MCP tool calls (`ok`/`blocked`/`error`), filters, pause/resume, soft-delete **Restore** |
| **Review Links** | Read-only table of unresolved wikilinks with one-click **Open note** |
| **AI Rules · Settings · Docs** | Edit `.vault-rules`, inspect server/adapter status, syntax reference |

**Keyboard shortcuts:** `Ctrl/Cmd + K` Command palette · `?` Shortcuts help · `↑ / ↓` Navigate · `Enter` Open · `Esc` Close dialog · `Ctrl/Cmd + S` Save note.

> [!NOTE]
> Switching the active vault in the Web UI updates the **Web UI process only**. Separate stdio MCP processes keep their own active vault until restarted (or addressed per call via `vault="<name>"`). Streamable HTTP sessions track active vault per `mcp-session-id`.

---

## 🗂️ Multiple Vaults & Local REST API

By default Obsidian MCP reads and writes files directly on disk (**no running Obsidian required**). To sync live through the [Local REST API plugin](https://github.com/coddingtonbear/obsidian-local-rest-api), install the plugin, copy each vault's API key, and assign a unique port per vault (`27123`, `27125`, …).

| Mode | Behaviour | Obsidian required? |
|---|---|---|
| `auto` | Probes REST API at startup, falls back to direct filesystem *(default)* | No |
| `rest` | Uses Local REST API exclusively | Yes |
| `filesystem` | Direct file access only | No |

```env
# Shorthand (direct filesystem access)
OBSIDIAN_MCP_VAULTS=work=C:/Vaults/Work;personal=C:/Vaults/Personal
OBSIDIAN_MCP_DEFAULT_VAULT=work

# Full JSON (per-vault description, key, and port — written automatically by the wizard & Web UI)
OBSIDIAN_MCP_VAULTS='[{"name":"work","path":"C:/Vaults/Work","description":"Client work","adapter_api_key":"KEY-A","adapter_port":27123},{"name":"personal","path":"C:/Vaults/Personal","adapter_api_key":"KEY-B","adapter_port":27125}]'
```

- Every vault runs its own REST API key and port — keys are **never shared** between vaults.
- Nested or duplicate vault paths and duplicate REST endpoints are rejected at validation time.
- Every MCP tool accepts an optional `vault="<name>"` override and returns a `vault` field.

---

## 🔒 AI Rules & Permissions

### Permission Profiles

| Profile | Allowed operations |
|---|---|
| `read_only` | Read, search, list, analyze, suggest (zero writes) |
| `safe_write` | All reads + create/update/append notes & plugin writes *(default)* |
| `admin` | Everything above + delete, move, rename, bulk replace, tag rename |

Switching **up** to `admin` in the Web UI always requires explicit confirmation. `ToolAnnotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`) are exposed to MCP clients as hints; `PermissionService` remains the enforcement layer.

### AI Rules (`.vault-rules`)

Add one plain-text rule per line in **Web UI → AI Rules** (with presets for HomeLab, Zettelkasten, GTD, and Safe mode) or edit `.vault-rules` directly. Rules are injected into the MCP server `instructions` at startup.

---

## 🧩 Plugin Reference

| Domain | Highlights & MCP tools |
|---|---|
| **Core Vault & Safety** | `read_note`, `create_note`, `update_note` (with `expected_version`), `append_note`, `str_replace_note`, `str_replace_vault`, `delete_note` (soft-delete default), `list_trash`, `restore_note`, `move_note` / `rename_note` (link-aware default), `search_notes` (FTS5/fuzzy), `list_files`, `list_folders` |
| **Properties & Tags** | `get_properties`, `set_properties`, `delete_properties`, `list_tags`, `find_notes_by_tag`, `add_tags`, `remove_tags`, `rename_tag` |
| **Daily & Periodic Notes** | `daily_note_get/create/append`, `periodic_note_get/create/append` (reads `.obsidian/daily-notes.json` & Periodic Notes config read-only) |
| **Attachments & Canvas** | `list_attachments`, `read_attachment`, `save_attachment`, `find_orphan_attachments`, `canvas_read`, `canvas_create`, `canvas_add_node`, `canvas_add_edge`, `canvas_from_notes` (JSON Canvas 1.0) |
| **Knowledge & Graphs** | `build_moc`, `create_atomic_note`, `refactor_large_note`, `suggest_backlinks`, `auto_tag`, `semantic_search`, `detect_duplicates`, `build_relationship_graph`, `suggest_para_location`, `suggest_johnny_decimal_location`, plus `graph_datachart_*` & `graph_mathematica_*` |
| **Dataview** | `dataview_extract_fields`, `dataview_add_inline_fields`, `dataview_build_dashboard`, `create_dataview_dashboard`, `dataview_list_query`, `dataview_table_query`, `dataview_task_query` |
| **Tasks** | `tasks_list`, `tasks_aggregate`, `tasks_create`, `tasks_complete`, `tasks_create_note` (emoji syntax: 📅 due, ⏳ scheduled, 🛫 start, ✅ done, 🔁 recurrence, ⏫🔼🔽⏬ priority) |
| **Templater** | `templater_list_templates`, `templater_read_template`, `templater_apply`, `templater_create_template` |
| **Excalidraw** | 14 tools (`excalidraw_get_schema`, `excalidraw_create_diagram`, `excalidraw_generate_flowchart/architecture/concept_map`, `excalidraw_edit_diagram`, `excalidraw_validate`, `excalidraw_parse_elements`, `excalidraw_add_annotation`, `excalidraw_embed_in_note`, `excalidraw_install_scripts`, `excalidraw_list_bundled_scripts`, `excalidraw_write_script`) |
| **Kanban** | `kanban_create_board`, `kanban_create_simple_board`, `kanban_add_card`, `kanban_move_card`, `kanban_complete_card`, `kanban_read_board`, `kanban_lane_summary` |
| **Omnisearch** | `omnisearch_suggest_aliases`, `omnisearch_add_aliases`, `omnisearch_suggest_keywords`, `omnisearch_find_poorly_indexed`, `omnisearch_optimise_note`, `omnisearch_bulk_optimise` |
| **MCP Resources & Prompts** | Resources: `obsidian://vaults`, `obsidian://{vault}/note/{path}` (`%2F`-encoded), `obsidian://{vault}/tags` · Prompts: `daily_review`, `weekly_synthesis`, `inbox_triage`, `find_orphans`, `moc_for_topic`, `vault_health_check` |

<details>
<summary><b>Excalidraw Script Engine details & why the AI never writes raw drawing JSON</b></summary>

1. Install the [Excalidraw plugin](https://github.com/zsviczian/obsidian-excalidraw-plugin) and set **Settings → Excalidraw → Script Engine** folder to `Excalidraw/Scripts`.
2. Ask the AI: *"Install the Excalidraw scripts into my vault"* (`excalidraw_install_scripts` writes 18 bundled scripts for layout, mindmaps, connectors, boxes, styles, and vault linking).
3. LLMs often break Excalidraw bindings/labels when emitting raw JSON. This server generates valid scenes from nodes + arrows, reads compressed drawings transparently, validates/repairs `.excalidraw.md` writes, and blocks `append_note`/`str_replace_note` on drawings.

Full guide: [DOCS/features/excalidraw-diagrams.md](DOCS/features/excalidraw-diagrams.md).

</details>

<details>
<summary><b>Kanban board format example</b></summary>

```markdown
---
kanban-plugin: basic
title: Sprint Board
---

## Backlog
- [ ] Draft architecture doc 🔼

## In Progress
- [ ] Ship v0.4.0 📅 2026-12-30 ⏫

## Done
**Complete**
- [x] Add SQLite FTS5 search ✅ 2026-12-26
```

Kanban cards share the exact same emoji syntax as Tasks, so `tasks_aggregate` and Dataview `TASK` queries pick them up automatically.

</details>

See [DOCS/tools-reference.md](DOCS/tools-reference.md) for the complete reference.

---

## 🩺 Troubleshooting

<details>
<summary><b>Web UI returns 401 Unauthorized</b></summary>
Open the tokenized URL printed by <code>obsidian-mcp-web</code> (<code>http://127.0.0.1:8765/#token=…</code>) or pass <code>Authorization: Bearer &lt;token&gt;</code> for API calls.
</details>

<details>
<summary><b>Claude Desktop shows no tools</b></summary>
Verify your OS config path, test <code>uv --directory /path/to/obsidian-mcp run obsidian-mcp</code> in a terminal (silence means it is waiting on stdio), check <code>OBSIDIAN_MCP_VAULT_PATH</code> exists, and fully quit/relaunch Claude Desktop.
</details>

<details>
<summary><b>Local REST API connection fails</b></summary>
Confirm Obsidian is running with Local REST API enabled on the configured port (default <code>27123</code>), click <b>Test</b> in Web UI → <b>Vaults</b>, or switch the vault to <code>filesystem</code> mode.
</details>

<details>
<summary><b>Permission denied errors</b></summary>
Raise the active profile in the top bar (or <b>Permissions</b> view), or set <code>OBSIDIAN_MCP_PERMISSION_PROFILE=admin</code> in <code>.env</code> for delete/move/rename operations.
</details>

<details>
<summary><b>Linux tray icon missing (<code>server_launcher.py</code>)</b></summary>
Install <code>libappindicator3-1</code> (Ubuntu/Debian) or <code>libappindicator-gtk3</code> (Fedora). Windows and macOS work out of the box.
</details>

---

## 📚 Developer Docs & Project Structure

| Document | Covers |
|---|---|
| [CHANGELOG.md](CHANGELOG.md) | All additions, breaking defaults, fixes, and removals |
| [DOCS/features/web-ui.md](DOCS/features/web-ui.md) | Web UI architecture, WCAG contrast tokens, shortcuts, QA & screenshots |
| [DOCS/features/permissions-and-web-ui.md](DOCS/features/permissions-and-web-ui.md) | Auth, Host/Origin checks, key masking, bind guards |
| [DOCS/features/streamable-http.md](DOCS/features/streamable-http.md) | Authenticated HTTP transport & per-session vault isolation |
| [DOCS/features/excalidraw-diagrams.md](DOCS/features/excalidraw-diagrams.md) | Diagram scene engine, validation/repair, compressed JSON |
| [DOCS/tools-reference.md](DOCS/tools-reference.md) | Full tool reference |
| [DOCS/backlink-index.md](DOCS/backlink-index.md) | `BacklinkIndex` persistence, watchdog updates, stats |
| [DOCS/development.md](DOCS/development.md) | Dev setup, `pytest`, `ruff`, `mypy`, dependency policy |

```text
obsidian-mcp/
├── assets/                          ← README banner & demo video
├── DOCS/                            ← Technical docs & Web UI screenshots (DOCS/images/)
├── src/obsidian_mcp/
│   ├── __main__.py                  ← CLI entry points (stdio / streamable-http / check)
│   ├── auth.py                      ← Bearer token, Host/Origin, masking & bind guards
│   ├── activity.py                  ← Cross-process SQLite WAL activity log
│   ├── http_transport.py            ← Authenticated Streamable HTTP server
│   ├── config.py                    ← Pydantic settings & multi-vault validation
│   ├── permissions.py               ← read_only / safe_write / admin enforcement
│   ├── server.py                    ← FastMCP factory + ToolAnnotations + activity wrapper
│   ├── adapters/                    ← filesystem, rest_api, auto adapters
│   ├── vault/                       ← service, index, atomic_io, links, search_index,
│   │                                   properties, periodic, attachments, registry, paths
│   ├── knowledge/                   ← MOC, graph, PARA, Johnny Decimal, duplicates
│   ├── plugins/                     ← dataview, tasks, templater, excalidraw, kanban,
│   │                                   omnisearch, canvas
│   ├── tools/                       ← core, knowledge, plugins, annotations, resources
│   └── web/
│       ├── app.py                   ← FastAPI routes + /brand/icon.png + /favicon.ico
│       └── static/                  ← Zero-build ES modules & split CSS
│           ├── index.html
│           ├── css/                 ← tokens.css, shell.css, components.css
│           └── js/                  ← api, state, ui, router, main, components/, views/
├── setup_wizard.py                  ← GUI setup wizard (multi-vault, .env, Claude Desktop)
├── server_launcher.py               ← System tray launcher & live log panel
├── _test_/                          ← pytest unit/integration tests + Node .mjs UI tests
├── .env.example
├── CHANGELOG.md
└── pyproject.toml
```
