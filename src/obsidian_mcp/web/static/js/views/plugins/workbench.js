/* Declarative Plugin Workbench (U07) — one list-and-detail renderer for all plugin/knowledge tools. */

import { GET, POST } from "../../api.js";
import { navigate, onRoute } from "../../router.js";
import { state } from "../../state.js";
import { escapeHtml, icon, openInObsidianUrl, toast } from "../../ui.js";
import { LEGACY_VIEW_TO_PLUGIN_TOOL, PLUGIN_TOOLS } from "./registry.js";

const LAST_TOOL_KEY = "obsidian_mcp_last_plugin_tool";

function getLastToolId() {
  try {
    const id = localStorage.getItem(LAST_TOOL_KEY);
    return PLUGIN_TOOLS.some((t) => t.id === id) ? id : PLUGIN_TOOLS[0].id;
  } catch {
    return PLUGIN_TOOLS[0].id;
  }
}

function setLastToolId(id) {
  try {
    localStorage.setItem(LAST_TOOL_KEY, id);
  } catch { /* ignore */ }
}

function renderField(f) {
  const id = `pw-field-${f.name}`;
  const req = f.required ? "required" : "";
  const ph = escapeHtml(f.placeholder || "");
  if (f.type === "checkbox") {
    return `
      <label class="checkbox-row" style="display:flex;align-items:center;gap:8px;margin-bottom:10px;font-size:13px;color:var(--ink)">
        <input id="${id}" name="${f.name}" type="checkbox" style="width:auto" ${f.default ? "checked" : ""}>
        <span>${escapeHtml(f.label)}</span>
      </label>`;
  }
  if (f.type === "select") {
    const opts = (f.options || [])
      .map((o) => `<option value="${escapeHtml(o)}" ${String(f.default ?? "") === String(o) ? "selected" : ""}>${escapeHtml(o || "(any)")}</option>`)
      .join("");
    return `
      <div class="field">
        <label for="${id}">${escapeHtml(f.label)}${f.required ? " *" : ""}</label>
        <select id="${id}" name="${f.name}" ${req}>${opts}</select>
      </div>`;
  }
  if (f.type === "textarea" || f.type === "json") {
    return `
      <div class="field">
        <label for="${id}">${escapeHtml(f.label)}${f.required ? " *" : ""}</label>
        <textarea id="${id}" name="${f.name}" rows="${f.type === "json" ? 5 : 4}" placeholder="${ph}" ${req}
          style="${f.type === "json" ? "font-family:var(--font-mono);font-size:12px" : ""}">${escapeHtml(f.default || "")}</textarea>
      </div>`;
  }
  const inputType = f.type === "number" ? "number" : "text";
  const extras = [
    f.min !== undefined ? `min="${f.min}"` : "",
    f.max !== undefined ? `max="${f.max}"` : "",
  ].filter(Boolean).join(" ");
  return `
    <div class="field">
      <label for="${id}">${escapeHtml(f.label)}${f.required ? " *" : ""}</label>
      <input id="${id}" name="${f.name}" type="${inputType}" value="${escapeHtml(f.default ?? "")}" placeholder="${ph}" ${req} ${extras}>
    </div>`;
}

function renderResult(tool, data) {
  const kind = tool.result?.kind || "json";
  const notePath = data?.path || data?.output_path || data?.note_path || null;

  if (kind === "created-note" && notePath) {
    const vaultName = state.activeVault || state.status?.vault || "";
    const obsUrl = openInObsidianUrl(vaultName, notePath);
    return `
      <div class="card" style="margin-top:14px;border-color:var(--success-dot)">
        <div class="card-title"><span class="badge ok">Created</span><span class="code-chip">${escapeHtml(notePath)}</span></div>
        <div class="btn-row">
          <a class="btn btn-primary btn-sm" href="${escapeHtml(obsUrl)}">${icon("link")}Open in Obsidian</a>
          <button type="button" class="btn-sm" data-copy-path="${escapeHtml(notePath)}">Copy path</button>
        </div>
        <details style="margin-top:10px">
          <summary class="hint" style="cursor:pointer">Raw JSON response</summary>
          <pre class="code-block" style="margin-top:8px;overflow:auto">${escapeHtml(JSON.stringify(data, null, 2))}</pre>
        </details>
      </div>`;
  }

  if (kind === "markdown" && tool.result?.key && data?.[tool.result.key]) {
    const text = String(data[tool.result.key]);
    return `
      <div class="card" style="margin-top:14px">
        <div class="card-title" style="justify-content:space-between">
          <span>Generated query</span>
          <button type="button" class="btn-sm" data-copy-path="${escapeHtml(text)}">Copy</button>
        </div>
        <pre class="code-block" style="overflow:auto">${escapeHtml(text)}</pre>
      </div>`;
  }

  if (kind === "table") {
    const rows = Array.isArray(data) ? data : data?.tasks || data?.notes || data?.items || data?.results || null;
    if (Array.isArray(rows) && rows.length && typeof rows[0] === "object") {
      const cols = Object.keys(rows[0]).slice(0, 6);
      const thead = cols.map((c) => `<th>${escapeHtml(c)}</th>`).join("");
      const tbody = rows
        .slice(0, 100)
        .map((r) => `<tr>${cols.map((c) => `<td>${escapeHtml(typeof r[c] === "object" ? JSON.stringify(r[c]) : r[c] ?? "")}</td>`).join("")}</tr>`)
        .join("");
      return `
        <div class="card" style="margin-top:14px">
          <div class="card-title">${rows.length} item(s)</div>
          <div style="overflow-x:auto"><table class="data-table"><thead><tr>${thead}</tr></thead><tbody>${tbody}</tbody></table></div>
          <details style="margin-top:10px">
            <summary class="hint" style="cursor:pointer">Raw JSON</summary>
            <pre class="code-block" style="margin-top:8px;overflow:auto">${escapeHtml(JSON.stringify(data, null, 2))}</pre>
          </details>
        </div>`;
    }
  }

  return `
    <div class="card" style="margin-top:14px">
      <details open>
        <summary class="card-title" style="cursor:pointer">Result</summary>
        <pre class="code-block" style="overflow:auto">${escapeHtml(JSON.stringify(data, null, 2))}</pre>
      </details>
    </div>`;
}

export function initPluginWorkbench() {
  const root = document.getElementById("plugins-root");
  if (!root) return;

  let activeToolId = getLastToolId();
  let filterText = "";
  let permissionMap = new Map(); // action -> { allowed: bool, needs: string|null }
  let lastOutputHtml = "";
  let lastError = "";
  let busy = false;

  async function refreshPermissions() {
    try {
      const matrix = await GET("/api/permissions/matrix");
      const active = matrix.active_profile;
      const map = new Map();
      for (const t of matrix.tools || []) {
        const ok = Boolean(t.allowed[active]);
        const needs = ok ? null : t.allowed.safe_write ? "Safe write" : "Admin";
        map.set(t.action, { allowed: ok, needs });
      }
      permissionMap = map;
    } catch {
      /* fail open to backend enforcement */
    }
  }

  function buildRequest(tool, formEl) {
    const fd = new FormData(formEl);
    let route = tool.route;
    const query = new URLSearchParams();
    const body = {};

    for (const f of tool.fields) {
      let val;
      if (f.type === "checkbox") {
        val = Boolean(formEl.querySelector(`[name="${f.name}"]`)?.checked);
      } else {
        const raw = String(fd.get(f.name) ?? "").trim();
        if (!raw) {
          if (f.required) throw new Error(`${f.label} is required.`);
          if (f.type === "json") val = undefined;
          else continue;
        } else if (f.type === "number") {
          val = Number(raw);
        } else if (f.type === "csv") {
          val = raw.split(",").map((s) => s.trim()).filter(Boolean);
        } else if (f.type === "json") {
          try {
            val = JSON.parse(raw);
          } catch (err) {
            throw new Error(`Invalid JSON in ${f.label}: ${err.message}`);
          }
        } else {
          val = raw;
        }
      }

      if (val === undefined) continue;
      if (f.inPath) {
        route = route.replace(`{${f.name}}`, encodeURIComponent(String(val)));
      } else if (tool.method === "GET") {
        query.set(f.name, String(val));
      } else {
        body[f.name] = val;
      }
    }

    const qs = query.toString();
    return { url: qs ? `${route}?${qs}` : route, body };
  }

  function render() {
    const q = filterText.trim().toLowerCase();
    const grouped = new Map();
    for (const t of PLUGIN_TOOLS) {
      if (q && !t.title.toLowerCase().includes(q) && !t.plugin.toLowerCase().includes(q) && !t.description.toLowerCase().includes(q)) {
        continue;
      }
      if (!grouped.has(t.plugin)) grouped.set(t.plugin, []);
      grouped.get(t.plugin).push(t);
    }

    const tool = PLUGIN_TOOLS.find((t) => t.id === activeToolId) || PLUGIN_TOOLS[0];
    const perm = permissionMap.get(tool.action) || { allowed: true, needs: null };

    const listHtml = [...grouped.entries()]
      .map(([plugin, tools]) => {
        const items = tools
          .map((t) => {
            const p = permissionMap.get(t.action);
            const active = t.id === tool.id;
            return `
              <button type="button" class="wb-item ${active ? "active" : ""}" data-tool-id="${escapeHtml(t.id)}"
                style="width:100%;justify-content:space-between;text-align:left;padding:7px 10px;border:none;background:${active ? "var(--accent-soft)" : "transparent"};color:${active ? "var(--accent-ink)" : "var(--ink)"};font-weight:${active ? "600" : "500"}">
                <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${escapeHtml(t.title)}</span>
                ${p && !p.allowed ? `<span class="badge warn" style="font-size:9px;padding:1px 5px">locked</span>` : ""}
              </button>`;
          })
          .join("");
        return `
          <div style="margin-bottom:10px">
            <div class="palette-group-label" style="padding-left:6px">${escapeHtml(plugin)} (${tools.length})</div>
            <div style="display:flex;flex-direction:column;gap:2px">${items}</div>
          </div>`;
      })
      .join("");

    const blockedBanner = !perm.allowed
      ? `<div class="card" style="border-color:var(--warn-dot);padding:10px 14px;margin-bottom:12px">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
            <span class="hint"><strong>Blocked by current profile.</strong> Requires <strong>${escapeHtml(perm.needs || "higher")}</strong> profile to run <span class="code-chip">${escapeHtml(tool.action)}</span>.</span>
            <button type="button" class="btn-sm" id="pw-goto-perms">Open Permissions</button>
          </div>
        </div>`
      : "";

    const errHtml = lastError
      ? `<div class="card" style="margin-top:14px;border-color:var(--danger-dot)"><div class="card-title" style="color:var(--danger-ink)">Error</div><p class="hint">${escapeHtml(lastError)}</p></div>`
      : "";

    root.innerHTML = `
      <div class="workbench">
        <div class="card" style="padding:12px;max-height:74vh;overflow-y:auto">
          <label for="pw-filter" class="sr-only">Filter plugin tools</label>
          <input id="pw-filter" type="search" value="${escapeHtml(filterText)}" placeholder="Filter tools…" style="margin-bottom:10px">
          ${listHtml || `<div class="hint">No matching tools.</div>`}
        </div>
        <div>
          <div class="card">
            <div class="card-title" style="justify-content:space-between;flex-wrap:wrap">
              <span>${escapeHtml(tool.title)}</span>
              <span class="badge neutral">${escapeHtml(tool.plugin)}</span>
            </div>
            <p class="hint" style="margin-bottom:12px">${escapeHtml(tool.description)}</p>
            <div style="margin-bottom:12px;display:flex;gap:8px;flex-wrap:wrap;font-size:11px">
              <span class="code-chip">${escapeHtml(tool.method)} ${escapeHtml(tool.route)}</span>
              <span class="code-chip">${escapeHtml(tool.action)}</span>
            </div>
            ${blockedBanner}
            <form id="pw-form" autocomplete="off">
              ${tool.fields.map(renderField).join("") || `<p class="hint">No parameters required.</p>`}
              <div class="btn-row">
                <button type="submit" class="btn-primary" ${busy || !perm.allowed ? "disabled" : ""}>
                  ${busy ? "Running…" : "Run tool"}
                </button>
              </div>
            </form>
          </div>
          ${errHtml}
          ${lastOutputHtml}
        </div>
      </div>`;

    root.querySelector("#pw-filter")?.addEventListener("input", (e) => {
      filterText = e.target.value;
      const pos = e.target.selectionStart;
      render();
      const restored = root.querySelector("#pw-filter");
      if (restored) {
        restored.focus();
        try { restored.setSelectionRange(pos, pos); } catch { /* ignore */ }
      }
    });

    root.querySelector("#pw-goto-perms")?.addEventListener("click", () => navigate("permissions"));

    root.querySelector("#pw-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      lastError = "";
      lastOutputHtml = "";
      let req;
      try {
        req = buildRequest(tool, e.target);
      } catch (err) {
        lastError = err.message;
        render();
        return;
      }
      busy = true;
      render();
      try {
        const res = tool.method === "GET" ? await GET(req.url) : await POST(req.url, req.body);
        lastOutputHtml = renderResult(tool, res);
        toast(`${tool.title} completed.`, "success", 2000);
      } catch (err) {
        lastError = err.message || "Request failed";
      } finally {
        busy = false;
        render();
      }
    });
  }

  root.addEventListener("click", async (e) => {
    const item = e.target.closest("[data-tool-id]");
    if (item) {
      activeToolId = item.dataset.toolId;
      setLastToolId(activeToolId);
      lastOutputHtml = "";
      lastError = "";
      navigate("plugins", activeToolId);
      return;
    }
    const copyBtn = e.target.closest("[data-copy-path]");
    if (copyBtn) {
      try {
        await navigator.clipboard.writeText(copyBtn.dataset.copyPath);
        toast("Copied to clipboard.", "success", 1600);
      } catch {
        toast("Copy failed — select text manually.", "error");
      }
    }
  });

  onRoute("plugins", async ({ param }) => {
    if (param && PLUGIN_TOOLS.some((t) => t.id === param)) {
      activeToolId = param;
      setLastToolId(param);
    } else if (!activeToolId) {
      activeToolId = getLastToolId();
    }
    await refreshPermissions();
    render();
  });

  // Redirect legacy plugin routes cleanly into #/plugins/<default-tool>
  for (const [legacyView, toolId] of Object.entries(LEGACY_VIEW_TO_PLUGIN_TOOL)) {
    onRoute(legacyView, () => navigate("plugins", toolId));
  }

  window.addEventListener("obsidian:profile-changed", async () => {
    await refreshPermissions();
    if ((window.location.hash || "").startsWith("#/plugins")) render();
  });
}
