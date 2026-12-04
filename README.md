# Obsidian MCP

![Obsidian MCP](assets/obsidian-mcp.jpg)

A production-grade [Model Context Protocol](https://modelcontextprotocol.io) server
that connects Claude Desktop (and any compatible LLM) directly to your Obsidian vault.

Supports **Dataview · Tasks · Templater · Excalidraw · Omnisearch** — generating
plugin-native markdown that Obsidian can read and render without any extra configuration.

> 🎬 **[Watch the overview video](assets/videoplayback.mp4)** — a quick walkthrough of automatic setup, vault search, graph view, plugins, and AI rules.

---

## Table of contents

1. [Requirements](#requirements)
2. [Installation](#installation)
   - [Option A — Setup Wizard (recommended)](#option-a--setup-wizard-recommended)
   - [Option B — uv (manual)](#option-b--uv-manual)
   - [Option C — pip (manual)](#option-c--pip-manual)
3. [Configuration](#configuration)
4. [Running the server](#running-the-server)
   - [Server Launcher (GUI)](#server-launcher-gui)
   - [Command line](#command-line)
5. [Connect to Claude Desktop](#connect-to-claude-desktop)
6. [Connect to other LLMs](#connect-to-other-llms)
7. [Web UI](#web-ui)
8. [Obsidian Local REST API plugin (optional)](#obsidian-local-rest-api-plugin)
   - [Multiple vaults](#multiple-vaults)
9. [AI Rules system](#ai-rules-system)
10. [Plugin reference](#plugin-reference)
11. [Vault adapter modes](#vault-adapter-modes)
12. [Permission profiles](#permission-profiles)
13. [Troubleshooting](#troubleshooting)
14. [Developer docs](#developer-docs)

---

## Requirements

| Tool | Minimum version |
|------|----------------|
| Python | **3.11** |
| uv (recommended) or pip | any recent |
| Obsidian | any version (vault is plain markdown) |

---

## Installation

### Option A — Setup Wizard (recommended)

The setup wizard handles everything automatically — uv installation, `.env`
configuration, Claude Desktop config merging, dependency install, and desktop
shortcut creation. Recommended for all users, especially non-developers.

**1. Clone the repository**

```bash
git clone https://github.com/Jayfraggs/obsidian-mcp.git
cd obsidian-mcp
```

**2. Run the wizard**

The wizard is started with:

```bash
python setup_wizard.py
```
Run from the repo root. That's the only prerequisite — Python 3.11+. Everything else (uv, customtkinter, dependencies) gets handled by the wizard itself.

If the user is on a system where python points to Python 2 (older Linux/Mac setups), they should use:

```bash
python3 setup_wizard.py
```

Python 3.11 is the only prerequisite. The wizard installs everything else.

The wizard will guide you through:

| Step | What happens |
|------|-------------|
| Welcome | Checks Python version and uv |
| Prerequisites | Lists required and suggested Obsidian plugins |
| REST API Setup | Step-by-step guide to configure the Local REST API plugin |
| Configure | Vault path, adapter mode, API key, permission profile, log level, optional web UI |
| Review | Preview of the `.env` that will be written |
| Install | Installs uv (if missing), writes `.env`, merges Claude Desktop config, runs `uv sync`, creates desktop shortcut |
| Done | Copy server command for other MCP clients, or launch the server immediately |

After the wizard completes, use the **desktop shortcut** or `server_launcher.py`
to start the server at any time — no terminal needed.

---

### Option B — uv (manual)

```bash
# 1. Clone the repository
git clone https://github.com/Jayfraggs/obsidian-mcp.git
cd obsidian-mcp

# 2. Install dependencies
uv sync

# 3. Copy and edit the environment file
cp .env.example .env
# Edit .env — set OBSIDIAN_MCP_VAULT_PATH at minimum
```

---

### Option C — pip (manual)

```bash
git clone https://github.com/Jayfraggs/obsidian-mcp.git
cd obsidian-mcp
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
```

---

## Configuration

Edit `.env` in the project root (or use the setup wizard to generate it):

```env
# ── Required ────────────────────────────────────────────────────────
OBSIDIAN_MCP_VAULT_PATH=/absolute/path/to/your/ObsidianVault

# ── Optional: server identity ───────────────────────────────────────
OBSIDIAN_MCP_SERVER_NAME=obsidian-mcp
OBSIDIAN_MCP_LOG_LEVEL=INFO          # DEBUG | INFO | WARNING | ERROR

# ── Optional: permission profile ───────────────────────────────────
# read_only  — no writes at all
# safe_write — create/update/append (default, recommended)
# admin      — includes delete, move, rename
OBSIDIAN_MCP_PERMISSION_PROFILE=safe_write

# ── Optional: vault adapter ─────────────────────────────────────────
# auto       — probe REST API first, fall back to direct file access
# rest       — use REST API only (requires plugin)
# filesystem — direct file access only (default when no API key set)
OBSIDIAN_MCP_ADAPTER_MODE=auto
OBSIDIAN_MCP_ADAPTER_API_KEY=        # paste your REST API key here
OBSIDIAN_MCP_ADAPTER_HOST=127.0.0.1
OBSIDIAN_MCP_ADAPTER_PORT=27123

# ── Optional: Web UI ────────────────────────────────────────────────
OBSIDIAN_MCP_WEB_HOST=127.0.0.1
OBSIDIAN_MCP_WEB_PORT=8765

# ── Optional: Templater ─────────────────────────────────────────────
OBSIDIAN_MCP_TEMPLATES_FOLDER=Templates
```

> **Windows paths** — use forward slashes or escape backslashes:
> `OBSIDIAN_MCP_VAULT_PATH=C:/Users/Alice/Documents/MyVault`

---

## Running the server

### Server Launcher (GUI)

After running the setup wizard, a desktop shortcut is created. Double-click it
to open the **Server Launcher** — a GUI with a system tray icon and status panel.

**Tray icon** (bottom-right on Windows/Linux, menu bar on Mac):
- 🟣 Purple — server running
- ⚫ Grey — server stopped
- 🔴 Red — server error

Right-click the tray icon for: Start / Stop / Restart / Open Status Panel / Quit.

**Status panel** (double-click tray icon to open):
- Live log tail from the server process
- Start / Stop / Restart buttons
- "Run Setup Again" button if you need to reconfigure

You can also launch the server launcher directly:

```bash
python server_launcher.py
```

### Command line

```bash
# uv
uv run obsidian-mcp

# pip / venv
python -m obsidian_mcp
```

---

## Connect to Claude Desktop

Claude Desktop connects over **stdio** (the MCP standard for local servers).

> **Using the setup wizard?** Skip to Step 3 — the wizard writes and merges
> the config file automatically.

### Step 1 — Find the config file

| OS | Location |
|----|----------|
| macOS | `~/Library/Application Support/Claude/claude_desktop_config.json` |
| Windows | `%APPDATA%\Claude\claude_desktop_config.json` |
| Linux | `~/.config/Claude/claude_desktop_config.json` |

### Step 2 — Add the server block

Open the file (create it if it doesn't exist) and add:

```json
{
  "mcpServers": {
    "obsidian": {
      "command": "uv",
      "args": [
        "--directory",
        "/absolute/path/to/obsidian-mcp",
        "run",
        "obsidian-mcp"
      ],
      "env": {
        "OBSIDIAN_MCP_VAULT_PATH": "/absolute/path/to/your/ObsidianVault"
      }
    }
  }
}
```

**Using pip / virtualenv instead of uv:**

```json
{
  "mcpServers": {
    "obsidian": {
      "command": "/absolute/path/to/obsidian-mcp/.venv/bin/python",
      "args": ["-m", "obsidian_mcp"],
      "env": {
        "OBSIDIAN_MCP_VAULT_PATH": "/absolute/path/to/your/ObsidianVault"
      }
    }
  }
}
```

**Windows (uv):**

```json
{
  "mcpServers": {
    "obsidian": {
      "command": "uv",
      "args": [
        "--directory",
        "C:\\Users\\Alice\\obsidian-mcp",
        "run",
        "obsidian-mcp"
      ],
      "env": {
        "OBSIDIAN_MCP_VAULT_PATH": "C:\\Users\\Alice\\Documents\\MyVault"
      }
    }
  }
}
```

### Step 3 — Restart Claude Desktop

Quit and relaunch Claude Desktop. You should see the 🔌 tools icon in the
input bar. Click it to verify the `obsidian` server is listed.

### Step 4 — Test it

Ask Claude:

> "List the notes in my vault" — calls `list_files`
> "Create a concept note about Docker networking" — calls `create_note`
> "Build a Dataview dashboard for my Projects folder" — calls `dataview_build_dashboard`

---

## Connect to other LLMs

### Open WebUI / Ollama

Open WebUI supports MCP servers via its tool-use settings.

1. In Open WebUI → **Admin → Tools → Add Tool**
2. Set **Type** to `MCP`
3. Set **Command** to the same `uv run obsidian-mcp` command above
4. Save and enable for your model

### Continue.dev (VS Code / JetBrains)

Add to `~/.continue/config.json`:

```json
{
  "mcpServers": [
    {
      "name": "obsidian",
      "command": "uv",
      "args": ["--directory", "/path/to/obsidian-mcp", "run", "obsidian-mcp"],
      "env": {
        "OBSIDIAN_MCP_VAULT_PATH": "/path/to/vault"
      }
    }
  ]
}
```

### LM Studio (local models)

LM Studio 0.3.6+ supports MCP. In **Settings → MCP Servers → Add**:

- **Name:** `obsidian`
- **Command:** `uv --directory /path/to/obsidian-mcp run obsidian-mcp`
- **Environment:** `OBSIDIAN_MCP_VAULT_PATH=/path/to/vault`

### Cline / Roo Code (VS Code extension)

In the Cline extension settings → **MCP Servers → Add Server**:

```json
{
  "obsidian": {
    "command": "uv",
    "args": ["--directory", "/path/to/obsidian-mcp", "run", "obsidian-mcp"],
    "env": {
      "OBSIDIAN_MCP_VAULT_PATH": "/path/to/vault"
    }
  }
}
```

### OpenAI-compatible APIs (GPT-4o, etc.)

OpenAI's Responses API supports MCP via HTTP. Run the Web UI server which
exposes all tools as REST endpoints, then point your OpenAI client at it.

```bash
obsidian-mcp-web   # starts at http://127.0.0.1:8765
```

```python
from openai import OpenAI

client = OpenAI()
response = client.responses.create(
    model="gpt-4o",
    tools=[{
        "type": "mcp",
        "server_url": "http://127.0.0.1:8765",
        "server_label": "obsidian",
    }],
    input="List my open tasks",
)
```

---

## Web UI

The Web UI runs on `http://127.0.0.1:8765` and gives you a browser-based
interface for all MCP tools — no Claude Desktop required.

```bash
obsidian-mcp-web
# or:
uv run obsidian-mcp-web
```

Open `http://localhost:8765` in your browser.

### Web UI views

| View | What it does |
|------|-------------|
| **Notes** | Browse, read, and edit vault notes |
| **Search** | Fuzzy full-text search |
| **Knowledge** | Build MOCs, create atomic notes |
| **Graph** | Visualise vault link relationships |
| **Dataview** | Build dashboards, inspect fields, generate queries |
| **Tasks** | Browse, create, complete Tasks-plugin tasks |
| **Templater** | List, preview, apply, and create templates |
| **Excalidraw** | Generate, edit and validate diagrams (flowcharts, architecture, concept maps, free-form); install Script Engine tools |
| **Kanban** | Create and manage Kanban-plugin boards, lanes, and cards |
| **Omnisearch** | Audit and optimise note discoverability |
| **AI Rules** | Set behavioural rules the AI must follow |
| **Docs** | Plugin syntax reference and MCP tool index |
| **Permissions** | View/change permission profile |
| **Settings** | REST API key, server info |

---

## Obsidian Local REST API plugin

By default the MCP server reads and writes `.md` files directly from disk
(no Obsidian instance required). If you want live sync with a running Obsidian
instance, install the **Local REST API** plugin.

> **Using the setup wizard?** The REST API Setup screen walks you through
> this step-by-step with in-wizard guidance.

### Install the plugin

1. In Obsidian → **Settings → Community plugins → Browse**
2. Search for **"Local REST API"**
3. Install and enable it
4. Go to **Settings → Local REST API**
5. Copy the **API Key**

### Configure the MCP server

**Option A — Environment file (.env):**

```env
OBSIDIAN_MCP_ADAPTER_MODE=auto
OBSIDIAN_MCP_ADAPTER_API_KEY=your-key-here
OBSIDIAN_MCP_ADAPTER_HOST=127.0.0.1
OBSIDIAN_MCP_ADAPTER_PORT=27123
```

**Option B — Web UI Settings page:**

1. Open `http://localhost:8765`
2. Click **Settings** in the sidebar
3. Paste your API key under "Obsidian Local REST API"
4. Click **Test connection** to verify
5. Click **Save connection**

The server will probe the REST API at startup. If Obsidian is running and the
key is valid it uses the live API; otherwise it falls back to direct file access.

---

## Multiple vaults

One server can work with several Obsidian vaults. A single vault keeps working
exactly as before — nothing below is needed unless you have more than one.

### Configure

**Shorthand** (direct file access — simplest):

```env
OBSIDIAN_MCP_VAULTS=work=C:/Vaults/Work;personal=C:/Vaults/Personal
OBSIDIAN_MCP_DEFAULT_VAULT=work        # optional; default is the first one
```

**JSON** (per-vault description and REST API settings):

```env
OBSIDIAN_MCP_VAULTS='[{"name":"work","path":"C:/Vaults/Work","description":"Client projects","adapter_api_key":"KEY-FROM-WORK-VAULT","adapter_port":27123},{"name":"personal","path":"C:/Vaults/Personal","adapter_api_key":"KEY-FROM-PERSONAL-VAULT","adapter_port":27125}]'
```

Names are 1–48 letters, digits, `-`, `_` or `.` (no spaces) and are case-insensitive.
The setup wizard and the Web UI write this for you. An existing
`OBSIDIAN_MCP_VAULT_PATH` still works and becomes the vault named `default`.

### One REST API key per vault

**Every Obsidian vault runs its own Local REST API plugin**, so each vault has
its own API key and must listen on its own port (Obsidian → Settings → Local REST
API → port; the plugin defaults to 27123 HTTP / 27124 HTTPS, so use e.g. 27125,
27127 for further vaults). Adapter settings are **never shared or inherited between
vaults** — sharing one key would send reads and writes to the wrong vault. The
server refuses to start if two vaults use the same REST endpoint, and a vault with
no key simply uses direct file access. Only the legacy `OBSIDIAN_MCP_VAULT_PATH`
vault uses the global `OBSIDIAN_MCP_ADAPTER_*` settings.

### How the AI uses them

- Tools act on the **active vault**. Every tool also accepts an optional
  `vault="name"` argument for a one-off call, and every result carries a `vault`
  field showing where it ran.
- `vault_list`, `vault_switch`, `vault_status` list vaults, change the active one
  (for the rest of the session) and check health.
- Only the default vault is opened at startup; the others start on first use, so a
  vault whose Obsidian is closed can't stop the server from launching.
- Notes can't be moved between vaults with `move_note`; read the note, then
  `create_note(vault=...)`.

### Web UI and setup wizard

With several vaults the Web UI shows a **Vault** switcher in the top bar, and
*Settings → Obsidian Local REST API* edits the key, host and port of the vault you
pick in its own dropdown (an overview lists every vault's connection). An empty key
box keeps the stored key; only **Clear key** removes it. The setup wizard has an
**Add another vault** button with a name, folder, API key and port per vault.
`python -m obsidian_mcp check` reports each vault and its adapter separately.

---

## AI Rules system

The AI Rules system lets you define hard behavioural constraints that are
injected as a system prompt into every MCP session. The AI reads these before
any tool call.

### Edit rules in the Web UI

1. Open the Web UI → **AI Rules**
2. Write one rule per line in the text area
3. Use the preset buttons to append common rule sets:
   - 🖥️ **HomeLab vault** — folder conventions, tags, template requirements
   - 🧩 **Zettelkasten** — atomic notes, linking discipline, tag sparsity
   - ✅ **GTD workflow** — inbox capture, task formatting, review cadence
   - 🔒 **Safe mode** — confirm-before-write, read-only by default
4. Click **Save rules**
5. Click **System prompt preview** to see exactly what gets injected

### Edit rules manually

Rules are stored in `.vault-rules` in the project root (plain text, one rule per line):

```
Never delete notes without explicit user confirmation.
Always add frontmatter to new notes.
Do not modify notes inside Archive/ unless asked.
When creating tasks, always include a due date.
Tag all project notes with the project name.
```

Lines starting with `#` are treated as comments and ignored.

### How rules are injected

At startup `__main__.py` reads `.vault-rules` and builds:

```
You are an Obsidian vault assistant with access to MCP tools...

VAULT RULES — You MUST follow these rules in every action:
  1. Never delete notes without explicit user confirmation.
  2. Always add frontmatter to new notes.
  ...

Only deviate from these rules if the user explicitly overrides one.
```

This string is passed as `instructions=` to `FastMCP`, which MCP-compatible
clients surface as the server-level system prompt.

---

## Plugin reference

### Dataview

Dataview turns your notes into a queryable database. The MCP generates
`TABLE`, `TASK`, and `LIST` query blocks, adds `key:: value` inline fields,
and builds full dashboard notes.

**Key concepts:**
- Frontmatter fields and `key:: value` inline fields are queryable
- `FROM "folder"` scopes queries; `FROM #tag` filters by tag
- `WHERE`, `SORT`, `LIMIT`, `GROUP BY` work like SQL
- The MCP generates static blocks; Dataview renders them live in Obsidian

**MCP tools:** `dataview_extract_fields`, `dataview_add_inline_fields`,
`dataview_build_dashboard`, `dataview_table_query`, `dataview_task_query`

### Tasks

The Tasks plugin parses emoji-annotated checkbox lines:

```
- [ ] Review PR 📅 2026-06-20 🔼
- [ ] Daily standup 🔁 every weekday ⏳ 2026-06-14
- [x] Setup vault ✅ 2026-06-10
```

**Emoji reference:**
| Emoji | Meaning |
|-------|---------|
| 📅 | Due date |
| ⏳ | Scheduled date |
| 🛫 | Start date |
| ✅ | Done date |
| 🔁 | Recurrence rule |
| ⏫ 🔼 🔽 ⏬ | Priority (highest → lowest) |

**MCP tools:** `tasks_list`, `tasks_aggregate`, `tasks_create`,
`tasks_complete`, `tasks_create_note`

### Templater

Templater processes `<% %>` expressions when a note is opened in Obsidian.
The MCP resolves static calls at generation time and preserves dynamic blocks.

**Resolved by MCP (at generation time):**
- `tp.date.now()` → today's ISO date
- `tp.date.now("YYYY-MM-DD")` → today's date
- `tp.file.title` → the note's title

**Preserved for Templater (resolved when opened in Obsidian):**
- `<%* js code %>` — any JavaScript block
- `tp.system.prompt()` — user input dialog
- `tp.file.cursor()` — cursor placement

**Template types:** `concept` · `project` · `journal` · `meeting` · `reference` · `system`

**MCP tools:** `templater_list_templates`, `templater_read_template`,
`templater_apply`, `templater_create_template`

### Excalidraw

#### Prerequisites

1. Install the [Excalidraw plugin](https://github.com/zsviczian/obsidian-excalidraw-plugin)
   from Obsidian's Community Plugins browser and enable it.

2. Set the **Script Engine folder** so installed scripts are discovered:
   - Open **Settings → Excalidraw → Script Engine**
   - Set the folder to `Excalidraw/Scripts` (must match the `scripts_folder`
     argument used when calling `excalidraw_install_scripts`; default matches)

3. Ask the AI to install the bundled scripts once:
   > *"Install the Excalidraw scripts into my vault"*

   This calls `excalidraw_install_scripts` and writes 18 Script Engine files
   to `Excalidraw/Scripts/`. They appear immediately in Obsidian's command
   palette as **Excalidraw Script: \<name\>** and can be assigned hotkeys.

#### What the AI does vs. what scripts do

The MCP and the Script Engine serve different roles and are **not** interchangeable:

| Responsibility | How |
|----------------|-----|
| Generate a new diagram from scratch | AI calls `excalidraw_create_diagram` (any diagram), `excalidraw_generate_flowchart`, `excalidraw_generate_architecture` or `excalidraw_generate_concept_map` — produces a valid `.excalidraw.md` with bound labels and arrows |
| Change an existing diagram | AI calls `excalidraw_edit_diagram` (add / remove / relabel / restyle) |
| Embed a diagram inline in a note | AI calls `excalidraw_embed_in_note` — inserts `![[drawing.excalidraw.md]]` into any markdown note |
| Install scripts for the user | AI calls `excalidraw_install_scripts` |
| Run **Auto Layout** on a diagram | User selects elements, runs **Excalidraw Script: Auto Layout** from the command palette |
| Add a process step interactively | User runs **Excalidraw Script: Add Next Step in Process** |
| Write a custom automation | AI calls `excalidraw_write_script` with authored JavaScript |

The AI cannot *execute* scripts — they run inside Obsidian's JavaScript
runtime, which the MCP has no access to. The scripts are a user productivity
layer for interactive editing after the AI generates the initial diagram.

#### Bundled scripts (installed via `excalidraw_install_scripts`)

**Layout & structure**
- **Auto Layout** — ELK-powered automatic layout (layered / radial / tree). Requires internet on first run.
- **Mindmap Builder** — Full interactive mindmap environment with sidepanel UI, keyboard shortcuts, auto-layout, and colour coding.
- **Mindmap format** — Auto-format a left-to-right mindmap; re-spaces nodes and aligns branches.
- **Mindmap connector** — Connect selected nodes with mindmap-style right-angle lines.
- **Elbow connectors** — Convert selected arrows to right-angle elbow connectors.

**Drawing workflow**
- **Connect elements** — Connect two selected objects with a properly bound arrow matching source style.
- **Box Selected Elements** — Wrap the selection in a bounding rectangle (prompts for padding).
- **Box Each Selected Groups** — Add an individual box around each selected group.
- **Add Next Step in Process** — Prompt for a label, create a sticky-note step, auto-connect with an arrow.
- **Set Dimensions** — Set exact x / y / width / height on the largest selected element.
- **Concatenate lines** — Merge two arrows or lines into one.

**Conversion & editing**
- **Convert freedraw to line** — Convert freehand drawings to editable polylines.
- **Convert selected text elements to sticky notes** — Make text elements wrappable.
- **Add Connector Point** — Add a bullet-point circle to each selected text element.
- **Copy Selected Element Styles to Global** — Copy stroke/fill/font to the global toolbar.

**Vault linking**
- **Add Link to Existing File and Open** — Attach a wikilink to a selected element pointing to a vault file.
- **Add Link to New Page and Open** — Create a new note or drawing and attach a link to a selected element.
- **Deconstruct selected elements into new drawing** — Move selected elements to a new file and replace them with an embedded reference.

#### Node types for architecture diagrams

| Type | Shape | Colour |
|------|-------|--------|
| `service` | Rectangle | Blue |
| `database` | Ellipse | Purple |
| `queue` | Rectangle | Yellow |
| `external` | Rectangle | Green |
| `user` | Ellipse | Orange |
| `container` | Rectangle | Grey |

**Layouts:** `layered` (follows the arrows; `TB` or `LR`) · `grid` · `radial`

#### Why the AI never writes diagram JSON

LLMs routinely emit Excalidraw JSON that looks right but is broken: labels put
on rectangles (Excalidraw ignores them — labels must be separate bound text
elements), one-way arrow bindings, missing fields, absolute arrow points.
So the model describes a diagram as a small list of nodes and arrows, and the
server builds the full scene. If a client writes a `.excalidraw.md` through
`create_note` / `update_note` anyway, the content is **validated and repaired**
(or rejected with an explanation); `append_note` / `str_replace_note` refuse
drawings. Existing drawings saved by Obsidian with *compressed JSON* are read
transparently. Edited drawings are written as plain JSON, and Obsidian
re-compresses them on its next save.

#### MCP tools

| Tool | Description |
|------|-------------|
| `excalidraw_get_schema` | The element format, an example and rules — call first |
| `excalidraw_create_diagram` | Any diagram from nodes + arrows; coordinates optional (auto layout) |
| `excalidraw_generate_flowchart` | Flowchart from steps with `next` links (start/decision/process shapes) |
| `excalidraw_generate_architecture` | Typed nodes (service/database/queue/…) + edges |
| `excalidraw_generate_concept_map` | Radial concept map |
| `excalidraw_edit_diagram` | Add / remove / relabel / restyle elements in an existing drawing |
| `excalidraw_validate` | Check a drawing for problems; `repair=true` fixes them in place |
| `excalidraw_parse_elements` | Read an existing drawing (plain or compressed); `compact=true` for a short summary |
| `excalidraw_add_annotation` | Add a floating text element to a drawing |
| `excalidraw_embed_in_note` | Insert `![[drawing]]` transclusion into a markdown note |
| `excalidraw_install_scripts` | Install bundled Script Engine files into the vault |
| `excalidraw_list_bundled_scripts` | List all bundled scripts with descriptions |
| `excalidraw_write_script` | Author and save a custom JavaScript Script Engine file |

### Kanban

#### Prerequisites

Install the [Kanban plugin](https://github.com/mgmeyers/obsidian-kanban)
from Obsidian's Community Plugins browser and enable it. No further
configuration is required — boards work as soon as the file is created.

#### File format

A Kanban board is a single `.md` file with `kanban-plugin: basic` in its
frontmatter. Each `##` heading is a lane (left-to-right column order);
each checkbox line under a lane is a card:

```markdown
---
kanban-plugin: basic
title: Homelab Sprint
---

## Backlog

- [ ] Migrate Plex to new NAS 🔼

## In Progress

- [ ] Set up Proxmox cluster 📅 2026-07-01 ⏫

## Done

**Complete**
- [x] Configure Pi-hole ✅ 2026-06-18
```

Cards use the same emoji syntax as the **Tasks** plugin (📅 due, ⏳
scheduled, 🔼/⏫/🔽/⏬ priority, 🔁 recurrence), so cards created here are
also visible to `tasks_aggregate` and any Dataview `TASK` query — there's
no separate card format to learn. A lane with a `**Complete**` marker
line is treated as the board's done column.

#### MCP tools

| Tool | Description |
|------|-------------|
| `kanban_create_board` | Create a full board with lanes and cards in one call |
| `kanban_create_simple_board` | Scaffold an empty board with just lane headings |
| `kanban_add_card` | Add a card to a lane (creates the lane if missing) |
| `kanban_move_card` | Move a card to a different lane, preserving its dates/priority |
| `kanban_complete_card` | Mark a card's checkbox done in place (does not move lanes) |
| `kanban_read_board` | Parse a board into structured lanes and cards |
| `kanban_lane_summary` | Quick card-count-per-lane summary |

Note: completing a card does not automatically move it to a "Done"
lane — call `kanban_move_card` afterwards if that's the desired result.

### Omnisearch

Omnisearch indexes note filenames, frontmatter, and body content.
The MCP audits discoverability and suggests aliases and keywords.

**What makes a note discoverable:**
- Descriptive filename with spaces
- `title:` in frontmatter (weighted highest)
- `aliases:` list with alternative names
- Hierarchical tags (`#home-lab/networking`)
- Key terms repeated naturally in body

**MCP tools:** `omnisearch_suggest_aliases`, `omnisearch_add_aliases`,
`omnisearch_suggest_keywords`, `omnisearch_find_poorly_indexed`,
`omnisearch_optimise_note`, `omnisearch_bulk_optimise`

---

## Vault adapter modes

| Mode | When to use | Obsidian required? |
|------|-------------|-------------------|
| `auto` | Default — probes REST API, falls back to filesystem | No |
| `rest` | You always want live sync with running Obsidian | Yes |
| `filesystem` | Server-only, no Obsidian instance | No |

Set via `OBSIDIAN_MCP_ADAPTER_MODE` in `.env`.

---

## Permission profiles

| Profile | Allowed operations |
|---------|-------------------|
| `read_only` | Read, search, list, suggest (zero writes) |
| `safe_write` | All reads + create, update, append, all plugin writes **(default)** |
| `admin` | All of above + delete, move, rename |

Change at runtime via the Web UI **Permissions** view or the topbar dropdown.

---

## Troubleshooting

### Setup wizard won't open

Ensure Python 3.11+ is installed and on your PATH:

```bash
python --version
# or
python3 --version
```

If the wizard opens but freezes on install, check your internet connection —
uv and pip both require network access to download packages.

### Claude Desktop shows no tools

1. Check the config file path is correct for your OS
2. Verify the `command` path — run it manually in a terminal:
   ```bash
   uv --directory /path/to/obsidian-mcp run obsidian-mcp
   ```
   It should start without error (no output is correct — it awaits stdio).
3. Check `OBSIDIAN_MCP_VAULT_PATH` points to an existing directory.
4. Restart Claude Desktop fully (Quit, not just close the window).

### "Vault path does not exist"

The path in `OBSIDIAN_MCP_VAULT_PATH` must be an absolute path to an
existing directory. Relative paths are not supported.

### REST API connection fails

1. Confirm Obsidian is running with the Local REST API plugin enabled
2. Check **Settings → Local REST API** in Obsidian for the correct port
3. Click **Test connection** in the Web UI Settings page
4. Ensure no firewall blocks `127.0.0.1:27123`
5. Set `OBSIDIAN_MCP_ADAPTER_MODE=filesystem` to bypass REST entirely

### Permission denied errors

Your current profile doesn't allow the requested action. Change the profile
in the Web UI topbar dropdown or set `OBSIDIAN_MCP_PERMISSION_PROFILE=admin`
in `.env` for full access.

### Dataview queries not rendering

The MCP generates static markdown query blocks. Rendering requires the
Dataview plugin to be installed and enabled in Obsidian. The blocks are
correct markdown even without the plugin — they just display as code fences.

### Tasks not showing priority / due date

Ensure emoji fields come **after** the task description text. The Tasks plugin
parses right-to-left. Example of correct order:

```
- [ ] Task text 🔁 every week ⏳ 2026-06-14 📅 2026-06-20 🔼
```

### Server Launcher tray icon not showing

On Linux you may need `libappindicator` for tray support:

```bash
# Ubuntu / Debian
sudo apt install libappindicator3-1

# Fedora
sudo dnf install libappindicator-gtk3
```

On Windows and Mac the tray icon works out of the box.

---

## Developer docs

Internal technical references are in the [`DOCS/`](DOCS/) folder.

| Doc | What it covers |
|-----|---------------|
| [DOCS/codebase_reference.md](DOCS/codebase_reference.md) | Full function and class registry for every module |
| [DOCS/backlink-index.md](DOCS/backlink-index.md) | `BacklinkIndex` architecture, cold-start persistence, watchdog live updates, thread safety, performance, logging reference |
| [DOCS/setup-wizard.md](DOCS/setup-wizard.md) | Setup wizard and server launcher architecture, module reference, extension guide |
| [DOCS/development.md](DOCS/development.md) | Dev setup, running the tests (`uv run pytest`), dependency policy |

---

## Project structure

```
obsidian-mcp/
├── DOCS/                        ← developer technical references
│   ├── README.md                ← docs index
│   ├── backlink-index.md        ← BacklinkIndex architecture & persistence
│   ├── codebase_reference.md    ← full module and function registry
│   └── setup-wizard.md          ← setup wizard & server launcher dev reference
├── src/obsidian_mcp/
│   ├── __init__.py
│   ├── __main__.py              ← entry points (MCP + Web UI)
│   ├── config.py                ← settings (env vars)
│   ├── server.py                ← FastMCP factory
│   ├── permissions.py           ← permission profiles
│   ├── errors.py                ← typed error classes
│   ├── logging.py               ← structured logging
│   ├── adapters/                ← vault I/O backends
│   │   ├── base.py
│   │   ├── filesystem.py        ← direct .md file access + exclusion helpers
│   │   ├── rest_api.py          ← Obsidian Local REST API
│   │   └── auto.py              ← probes and selects adapter
│   ├── vault/                   ← core vault operations
│   │   ├── service.py           ← VaultService (wires BacklinkIndex)
│   │   ├── index.py             ← BacklinkIndex + watchdog handler
│   │   ├── paths.py
│   │   └── metadata.py
│   ├── knowledge/               ← MOC, graph, PARA, duplicates
│   │   ├── service.py
│   │   └── analysis.py
│   ├── plugins/                 ← plugin-aware services
│   │   ├── dataview.py
│   │   ├── tasks.py
│   │   ├── templater.py
│   │   ├── excalidraw.py
│   │   ├── kanban.py
│   │   └── omnisearch.py
│   ├── tools/                   ← MCP tool registrations
│   │   ├── core.py
│   │   ├── knowledge.py
│   │   └── plugins.py
│   └── web/                     ← local Web UI
│       ├── app.py
│       └── static/
│           ├── index.html
│           ├── styles.css
│           └── app.js
├── setup_wizard.py              ← GUI setup wizard (run once to configure)
├── server_launcher.py           ← tray icon + status panel server launcher
├── _test_/
│   └── unit/
│       ├── vault/
│       │   └── test_str_replace_vault.py
│       └── test_setup_wizard.py
├── .env.example
├── .vault-rules                 ← AI behavioural rules (auto-created)
├── pyproject.toml
└── README.md
```
