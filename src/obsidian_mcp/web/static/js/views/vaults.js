/* Vault manager view (U04) — list, add, edit, test connection, switch, and unregister vaults. */

import { DEL, GET, POST, PUT } from "../api.js";
import { onRoute } from "../router.js";
import { updateState } from "../state.js";
import { confirmDialog, escapeHtml, icon, toast } from "../ui.js";

function adapterChip(mode, keySet) {
  if (mode === "filesystem") return `<span class="badge neutral">Filesystem</span>`;
  if (mode === "rest") return `<span class="badge ${keySet ? "ok" : "warn"}">REST API</span>`;
  return `<span class="badge ${keySet ? "ok" : "neutral"}">Auto (${keySet ? "REST" : "FS"})</span>`;
}

function keyStatus(v) {
  if (v.rest_key_set && v.rest_key_hint) {
    return `<span class="code-chip">${escapeHtml(v.rest_key_hint)}</span>`;
  }
  if (v.rest_key_set) {
    return `<span class="badge ok">Key set</span>`;
  }
  return `<span class="hint">No REST key</span>`;
}

export function initVaultsView() {
  const root = document.getElementById("vaults-root");
  if (!root) return;

  let vaultsData = { multi: false, active: "default", vaults: [] };
  let editingName = null; // null = closed, "__new__" = add form, otherwise vault name
  let testResult = null;

  async function syncSwitcher() {
    updateState({ multi: vaultsData.multi, activeVault: vaultsData.active, vaults: vaultsData.vaults });
    if (window.__obsidianMcpLegacy?.loadVaults) {
      await window.__obsidianMcpLegacy.loadVaults();
    }
    if (window.__obsidianMcpLegacy?.loadStatus) {
      await window.__obsidianMcpLegacy.loadStatus();
    }
  }

  function renderForm() {
    if (editingName === null) return "";
    const isNew = editingName === "__new__";
    const existing = isNew ? null : vaultsData.vaults.find((v) => v.name === editingName);
    const name = existing?.name || "";
    const path = existing?.path || "";
    const description = existing?.description || "";
    const mode = existing?.adapter_mode || "auto";
    const host = existing?.rest_host || "127.0.0.1";
    const port = existing?.rest_port || 27123;
    const keyHint = existing?.rest_key_set ? existing.rest_key_hint || "••••" : "";

    const testBanner = testResult
      ? `<div class="badge ${testResult.ok ? "ok" : "danger"}" style="margin-top:8px;white-space:normal">${escapeHtml(testResult.detail)}</div>`
      : "";

    return `
      <div class="card" id="vault-editor-card">
        <div class="card-title" style="justify-content:space-between">
          <span>${isNew ? "Add vault" : `Edit vault: ${escapeHtml(name)}`}</span>
          <button type="button" class="btn-sm" id="vault-form-cancel">Cancel</button>
        </div>
        <form id="vault-form" autocomplete="off">
          <div class="two-col" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px">
            <div class="field">
              <label for="vf-name">Vault handle</label>
              <input id="vf-name" name="name" value="${escapeHtml(name)}" placeholder="work" required pattern="[A-Za-z0-9][A-Za-z0-9._-]{0,47}">
              <div class="hint">1–48 letters, digits, -, _ or . (no spaces).</div>
            </div>
            <div class="field">
              <label for="vf-mode">Connection mode</label>
              <select id="vf-mode" name="adapter_mode">
                <option value="auto" ${mode === "auto" ? "selected" : ""}>Auto (REST if key set, else Filesystem)</option>
                <option value="filesystem" ${mode === "filesystem" ? "selected" : ""}>Filesystem only</option>
                <option value="rest" ${mode === "rest" ? "selected" : ""}>REST API only</option>
              </select>
            </div>
          </div>
          <div class="field">
            <label for="vf-path">Folder path on server</label>
            <input id="vf-path" name="path" value="${escapeHtml(path)}" placeholder="/path/to/vault or C:\\Vaults\\Work" required style="font-family:var(--font-mono)">
            <div class="hint">Type the full folder path (browsers cannot open server-side folder pickers). Paths are validated before saving.</div>
          </div>
          <div class="field">
            <label for="vf-desc">Description (optional)</label>
            <input id="vf-desc" name="description" value="${escapeHtml(description)}" placeholder="Shown to AI clients to help pick the right vault">
          </div>
          <div class="two-col" style="grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px">
            <div class="field">
              <label for="vf-host">REST host</label>
              <input id="vf-host" name="adapter_host" value="${escapeHtml(host)}" placeholder="127.0.0.1">
            </div>
            <div class="field">
              <label for="vf-port">REST port</label>
              <input id="vf-port" name="adapter_port" type="number" min="1" max="65535" value="${escapeHtml(String(port))}">
            </div>
            <div class="field">
              <label for="vf-key">Local REST API key ${keyHint ? `(stored: ${escapeHtml(keyHint)})` : ""}</label>
              <input id="vf-key" name="adapter_api_key" type="password" placeholder="${keyHint ? "Leave blank to keep existing key" : "Paste vault API key (optional for FS)"}">
              <div class="hint">Write-only. Keys are stored in .env (plaintext on disk, same as setup wizard) and never returned by the API.</div>
            </div>
          </div>
          <div class="btn-row">
            <button type="submit" class="btn-primary">${isNew ? "Add vault" : "Save changes"}</button>
            ${isNew ? "" : `<button type="button" id="vault-test-btn">${icon("refresh")}Test connection</button>`}
          </div>
          ${testBanner}
        </form>
      </div>`;
  }

  function render() {
    const cards = (vaultsData.vaults || [])
      .map((v) => {
        const noteText =
          v.note_count !== undefined && v.note_count !== null
            ? `${v.note_count} notes`
            : v.file_count !== undefined && v.file_count !== null
              ? `${v.file_count} files`
              : "Not started yet";
        const idxText = v.index_ready ? "Index ready" : v.started ? "Index pending" : "Lazy start";
        const isLast = vaultsData.vaults.length <= 1;
        return `
          <div class="card" style="display:flex;flex-direction:column;gap:10px;${v.active ? "border-color:var(--accent)" : ""}">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
              <div style="display:flex;align-items:center;gap:8px;font-weight:700;font-size:15px">
                ${escapeHtml(v.name)}
                ${v.active ? `<span class="badge ok">Active</span>` : ""}
              </div>
              ${adapterChip(v.adapter_mode, v.rest_key_set)}
            </div>
            ${v.description ? `<div class="hint">${escapeHtml(v.description)}</div>` : ""}
            <div class="code-chip" style="word-break:break-all;font-size:11px">${escapeHtml(v.path)}</div>
            <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;font-size:12px;color:var(--muted)">
              <span>${escapeHtml(noteText)}</span>
              <span>·</span>
              <span>${escapeHtml(idxText)}</span>
              <span>·</span>
              <span>${keyStatus(v)}</span>
            </div>
            <div class="btn-row" style="margin-top:auto">
              ${!v.active ? `<button type="button" class="btn-primary btn-sm" data-switch="${escapeHtml(v.name)}">Switch to vault</button>` : ""}
              <button type="button" class="btn-sm" data-edit="${escapeHtml(v.name)}">Edit</button>
              <button type="button" class="btn-sm" data-test="${escapeHtml(v.name)}">Test</button>
              <button type="button" class="btn-danger btn-sm" data-remove="${escapeHtml(v.name)}" ${isLast ? 'disabled title="Cannot remove the last configured vault"' : ""}>Remove</button>
            </div>
          </div>`;
      })
      .join("");

    const addCard = `
      <button type="button" class="card" id="add-vault-card" style="border-style:dashed;border-width:2px;background:transparent;min-height:140px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;color:var(--muted);cursor:pointer">
        ${icon("database")}
        <span style="font-weight:600;color:var(--ink)">Add another vault</span>
        <span class="hint">Register a local folder with its own REST API key and port.</span>
      </button>`;

    root.innerHTML = `
      <div class="card" style="padding:12px 16px;margin-bottom:16px">
        <div class="hint">
          Changes persist to <span class="code-chip">.env</span> (<span class="code-chip">OBSIDIAN_MCP_VAULTS</span>), shared with the setup wizard.
          Switching the active vault here applies to this Web UI process; running stdio MCP clients keep their own active vault until restarted (or addressed via <span class="code-chip">vault="&lt;name&gt;"</span>). Streamable HTTP MCP clients track the active vault per session.
        </div>
      </div>
      ${renderForm()}
      <div class="three-col" style="grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:14px">
        ${cards}
        ${addCard}
      </div>`;

    bindForm();
  }

  function bindForm() {
    root.querySelector("#add-vault-card")?.addEventListener("click", () => {
      editingName = "__new__";
      testResult = null;
      render();
      root.querySelector("#vf-name")?.focus();
    });
    root.querySelector("#vault-form-cancel")?.addEventListener("click", () => {
      editingName = null;
      testResult = null;
      render();
    });
    root.querySelector("#vault-test-btn")?.addEventListener("click", async () => {
      if (!editingName || editingName === "__new__") return;
      try {
        testResult = await POST(`/api/vaults/${encodeURIComponent(editingName)}/test`, {});
        toast(testResult.detail, testResult.ok ? "success" : "error");
        render();
      } catch (err) {
        toast(err.message, "error");
      }
    });
    root.querySelector("#vault-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const form = e.target;
      const fd = new FormData(form);
      const isNew = editingName === "__new__";
      const payload = {
        name: String(fd.get("name") || "").trim(),
        path: String(fd.get("path") || "").trim(),
        description: String(fd.get("description") || "").trim(),
        adapter_mode: String(fd.get("adapter_mode") || "auto"),
        adapter_host: String(fd.get("adapter_host") || "127.0.0.1").trim(),
        adapter_port: Number(fd.get("adapter_port") || 27123),
      };
      const rawKey = String(fd.get("adapter_api_key") || "");
      if (isNew) {
        payload.adapter_api_key = rawKey.trim();
      } else if (rawKey.trim() !== "") {
        payload.adapter_api_key = rawKey.trim();
      }
      try {
        vaultsData = isNew
          ? await POST("/api/vaults", payload)
          : await PUT(`/api/vaults/${encodeURIComponent(editingName)}`, payload);
        editingName = null;
        testResult = null;
        toast(isNew ? `Vault "${payload.name}" added.` : `Vault "${payload.name}" updated.`, "success");
        await syncSwitcher();
        render();
      } catch (err) {
        toast(err.message, "error");
      }
    });
  }

  root.addEventListener("click", async (e) => {
    const sw = e.target.closest("[data-switch]");
    if (sw) {
      try {
        vaultsData = await PUT("/api/vaults/active", { name: sw.dataset.switch });
        toast(`Switched Web UI to "${sw.dataset.switch}".`, "success");
        await syncSwitcher();
        render();
      } catch (err) {
        toast(err.message, "error");
      }
      return;
    }
    const ed = e.target.closest("[data-edit]");
    if (ed) {
      editingName = ed.dataset.edit;
      testResult = null;
      render();
      root.querySelector("#vf-name")?.focus();
      return;
    }
    const tst = e.target.closest("[data-test]");
    if (tst) {
      const name = tst.dataset.test;
      tst.disabled = true;
      try {
        const res = await POST(`/api/vaults/${encodeURIComponent(name)}/test`, {});
        toast(`${name}: ${res.detail}`, res.ok ? "success" : "error");
      } catch (err) {
        toast(err.message, "error");
      } finally {
        tst.disabled = false;
      }
      return;
    }
    const rm = e.target.closest("[data-remove]");
    if (rm) {
      const name = rm.dataset.remove;
      const confirmed = await confirmDialog({
        title: `Remove vault "${name}"?`,
        body: "This only unregisters the vault from Obsidian MCP configuration. Your notes and folder on disk will NOT be deleted.",
        confirmLabel: "Remove vault",
        danger: true,
      });
      if (!confirmed) return;
      try {
        vaultsData = await DEL(`/api/vaults/${encodeURIComponent(name)}`);
        if (editingName === name) editingName = null;
        toast(`Removed "${name}" from configuration.`, "success");
        await syncSwitcher();
        render();
      } catch (err) {
        toast(err.message, "error");
      }
    }
  });

  async function refresh() {
    try {
      vaultsData = await GET("/api/vaults");
      render();
    } catch (err) {
      root.innerHTML = `<div class="card" style="border-color:var(--danger-dot)"><div class="card-title">Failed to load vaults</div><p class="hint">${escapeHtml(err.message)}</p></div>`;
    }
  }

  onRoute("vaults", refresh);
}
