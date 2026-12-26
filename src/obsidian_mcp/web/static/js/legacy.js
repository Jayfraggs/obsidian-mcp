/* Legacy view handlers (preserved intact for U01; upgraded incrementally in U03-U08). */
import { GET, POST, PUT } from "./api.js";
import { navigate } from "./router.js";
import { state as S, updateState } from "./state.js";
import { confirmDialog, safe, toast } from "./ui.js";

export function initLegacyViews() {
  // ── Permission profile ─────────────────────────────────────────────
  function renderPermissions(summary) {
    S.profile = summary.profile;
    updateState({ profile: summary.profile, blockedActions: summary.blocked_actions || [], allowedActions: summary.allowed_actions || [] });
    const sel = document.getElementById("profile");
    if (sel) sel.value = summary.profile;

    const allowed = summary.allowed_actions || [];
    const blocked = summary.blocked_actions || [];

    const allowedCount = document.getElementById("allowed-count");
    const blockedCount = document.getElementById("blocked-count");
    const allowedList = document.getElementById("allowed-actions");
    const blockedList = document.getElementById("blocked-actions");
    if (allowedCount) allowedCount.textContent = allowed.length;
    if (blockedCount) blockedCount.textContent = blocked.length;
    if (allowedList) allowedList.innerHTML = allowed.map((a) => `<li class="allowed">✓ ${a}</li>`).join("");
    if (blockedList) blockedList.innerHTML = blocked.map((a) => `<li class="blocked">✗ ${a}</li>`).join("");

    const writeBlocked = S.blockedActions.includes("update_note");
    const saveNoteBtn = document.getElementById("save-note");
    if (saveNoteBtn) saveNoteBtn.disabled = writeBlocked;
  }

  document.getElementById("profile")?.addEventListener("change", async (e) => {
    const next = e.target.value;
    const prev = S.profile || "safe_write";
    if (next === "admin" && prev !== "admin") {
      const ok = await confirmDialog({
        title: "Switch to Admin profile?",
        body: "Admin enables destructive actions (delete, rename, move, bulk replace, and tag renames) for all connected AI clients on this machine for this vault.",
        confirmLabel: "Switch to Admin",
        danger: true,
      });
      if (!ok) {
        e.target.value = prev;
        return;
      }
    }
    try {
      const summary = await PUT("/api/permissions/profile", { profile: next });
      renderPermissions(summary);
      toast(`Permission profile set to ${next.replace("_", " ")}.`, "success");
      window.dispatchEvent(new CustomEvent("obsidian:profile-changed", { detail: { profile: summary.profile } }));
    } catch (err) {
      e.target.value = prev;
      toast(err.message, "error");
    }
  });

  // ── Status bar ─────────────────────────────────────────────────────
  async function loadStatus() {
    const s = await GET("/api/status");
    const keyIcon = s.adapter_key_set ? "🔌" : "💾";
    const vaultName = s.vault ? `${s.vault}  ·  ` : "";
    const _ss = document.getElementById("server-status"); if (_ss) _ss.textContent =
      `${s.server_name}  ·  ${vaultName}${s.vault_path}  ·  ${keyIcon} ${s.adapter}`;
    if (s.vault_error) toast(`Vault "${s.vault}" is unavailable: ${s.vault_error}`, "error", 6000);
    updateState({ status: s });
    return s;
  }

  // ── Vaults (multi-vault) ───────────────────────────────────────────
  // adapterVault = vault whose REST settings the Settings view is editing (null = single vault).
  let adapterVault = null;
  let adapterKeySet = false;
  const vaultQS = () => (adapterVault ? `?vault=${encodeURIComponent(adapterVault)}` : "");

  function renderVaultsOverview(data) {
    const box = document.getElementById("vaults-overview");
    const rows = document.getElementById("vaults-overview-rows");
    box.hidden = !data.multi;
    rows.innerHTML = "";
    if (!data.multi) return;
    data.vaults.forEach((v) => {
      const row = document.createElement("div");
      row.className = "vault-row" + (v.active ? " active" : "");
      const rest = v.rest_key_set ? `🔌 ${v.rest_host}:${v.rest_port}` : "💾 direct file access";
      row.innerHTML = `<span class="vname"></span><span class="vpath"></span><span class="vtag"></span>`;
      row.querySelector(".vname").textContent = v.name;
      row.querySelector(".vpath").textContent = v.path;
      row.querySelector(".vtag").textContent = rest;
      const btn = document.createElement("button");
      btn.textContent = "Edit key";
      btn.addEventListener("click", safe(async () => {
        document.getElementById("adapter-vault").value = v.name;
        await selectAdapterVault(v.name);
        document.getElementById("adapter-key").focus();
      }));
      row.appendChild(btn);
      rows.appendChild(row);
    });
  }

  async function loadVaults() {
    const data = await GET("/api/vaults");
    const chip = document.getElementById("vault-chip");
    const sel = document.getElementById("vault-select");
    const adSel = document.getElementById("adapter-vault");
    chip.hidden = !data.multi;
    document.getElementById("adapter-vault-field").hidden = !data.multi;
    [sel, adSel].forEach((el) => { el.innerHTML = ""; });
    if (data.multi) {
      data.vaults.forEach((v) => {
        [sel, adSel].forEach((el) => {
          const o = document.createElement("option");
          o.value = v.name;
          o.textContent = v.name + (v.description ? ` — ${v.description}` : "");
          el.appendChild(o);
        });
      });
      sel.value = data.active;
      adSel.value = adapterVault && data.vaults.some((v) => v.name === adapterVault) ? adapterVault : data.active;
      adapterVault = adSel.value;
    } else {
      adapterVault = null;
    }
    updateState({ multi: !!data.multi, vaults: data.vaults || [], activeVault: data.active || 'default' });
    renderVaultsOverview(data);
    return data;
  }

  async function selectAdapterVault(name) {
    adapterVault = name;
    document.getElementById("adapter-dot").className = "status-dot grey";
    document.getElementById("adapter-status-text").textContent = "Not tested";
    await loadAdapterSettings();
  }

  document.getElementById("vault-select").addEventListener("change", safe(async (e) => {
    await PUT("/api/vaults/active", { name: e.target.value });
    window.location.reload();           // every view is vault-specific; reload for a clean state
  }));

  document.getElementById("adapter-vault").addEventListener("change", safe(async (e) => {
    await selectAdapterVault(e.target.value);
  }));

  // ── Notes view ─────────────────────────────────────────────────────
  async function loadNotes() {
    const notes = await GET("/api/notes");
    document.getElementById("notes-list").innerHTML = notes
      .filter((p) => p.endsWith(".md"))
      .map((p) => `<li><button type="button" data-note="${p}" title="${p}">${p}</button></li>`)
      .join("") || '<li style="padding:12px;color:var(--muted);font-size:12px">No notes found.</li>';
  }

  async function readNote(path) {
    const note = await GET(`/api/notes/${encodeURIComponent(path)}`);
    document.getElementById("note-path").value = note.path;
    document.getElementById("note-content").value = note.content;
  }

  document.getElementById("refresh-notes").addEventListener("click", safe(loadNotes));

  document.getElementById("notes-list").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-note]");
    if (btn) safe(readNote)(btn.dataset.note);
  });

  document.getElementById("save-note").addEventListener("click", safe(async () => {
    const path = document.getElementById("note-path").value.trim();
    const content = document.getElementById("note-content").value;
    if (!path) { toast("Enter a note path.", "error"); return; }
    await PUT(`/api/notes/${encodeURIComponent(path)}`, { content });
    toast("Note saved.", "success");
    await loadNotes();
  }));

  document.getElementById("clear-note").addEventListener("click", () => {
    document.getElementById("note-path").value = "";
    document.getElementById("note-content").value = "";
  });

  // ── Search view ────────────────────────────────────────────────────
  document.getElementById("search-btn").addEventListener("click", safe(async () => {
    const q = document.getElementById("search-query").value.trim();
    if (!q) return;
    const results = await GET(`/api/search?q=${encodeURIComponent(q)}&limit=20`);
    const div = document.getElementById("search-results");
    if (!results.length) { div.innerHTML = '<div class="empty">No results.</div>'; return; }
    div.innerHTML = results.map((r) => `
      <div class="result-item" data-note="${r.path}">
        <span class="result-path">${r.path}</span>
        <span class="result-score">${r.score}%</span>
        <div class="result-preview">${r.preview || ""}</div>
      </div>`).join("");
  }));

  document.getElementById("search-results").addEventListener("click", (e) => {
    const item = e.target.closest("[data-note]");
    if (item) { safe(readNote)(item.dataset.note); navigate("notes"); }
  });

  document.getElementById("search-query").addEventListener("keydown", (e) => {
    if (e.key === "Enter") document.getElementById("search-btn").click();
  });

  // ── Knowledge & Plugin views replaced by U07 Plugin Workbench ─────

  // ── Graph view ─────────────────────────────────────────────────────
  document.getElementById("load-graph").addEventListener("click", safe(async () => {
    const data = await GET("/api/tools/relationship-graph");
    const nodes = data.nodes?.length || 0;
    const edges = data.edges?.length || 0;
    document.getElementById("graph-output").textContent =
      `Nodes: ${nodes}  ·  Edges: ${edges}\n\n` + JSON.stringify(data, null, 2);
  }));

  // ── Permissions view ───────────────────────────────────────────────
  async function loadPermissions() {
    const summary = await GET("/api/permissions/profile");
    renderPermissions(summary);
  }

  // ── Settings view ──────────────────────────────────────────────────
  async function loadAdapterSettings() {
    const s = await GET("/api/settings/adapter" + vaultQS());
    const keyInput = document.getElementById("adapter-key");
    adapterKeySet = !!s.set;
    keyInput.value = "";                         // never carry one vault's typed key over to another
    keyInput.placeholder = s.set
      ? `Key set (${s.hint}) — enter a new key to replace`
      : "Paste your REST API key here…";
    document.getElementById("adapter-host").value = s.host;
    document.getElementById("adapter-port").value = s.port;
  }

  async function loadServerInfo() {
    const s = await GET("/api/status");
    document.getElementById("settings-server-info").textContent = JSON.stringify(s, null, 2);
  }

  // Show/hide key
  document.getElementById("key-toggle").addEventListener("click", () => {
    const inp = document.getElementById("adapter-key");
    const btn = document.getElementById("key-toggle");
    const isHidden = inp.type === "password";
    inp.type = isHidden ? "text" : "password";
    btn.textContent = isHidden ? "Hide" : "Show";
  });

  document.getElementById("adapter-save-btn").addEventListener("click", safe(async () => {
    const api_key = document.getElementById("adapter-key").value.trim();
    const host    = document.getElementById("adapter-host").value.trim() || "127.0.0.1";
    const port    = parseInt(document.getElementById("adapter-port").value) || 27123;
    // Empty box + a stored key = "keep it" (null). Only the Clear button sends "" to remove a key.
    const keyToSend = api_key === "" && adapterKeySet ? null : api_key;
    await PUT("/api/settings/adapter" + vaultQS(), { api_key: keyToSend, host, port });
    toast(adapterVault ? `Saved connection for "${adapterVault}".` : "Connection settings saved.", "success");
    await loadVaults();
    await loadAdapterSettings();
    await loadStatus();
    await loadServerInfo();
  }));

  document.getElementById("adapter-test-btn").addEventListener("click", safe(async () => {
    const dot  = document.getElementById("adapter-dot");
    const text = document.getElementById("adapter-status-text");
    dot.className  = "status-dot grey";
    text.textContent = "Testing…";
    const res = await POST("/api/settings/adapter/test" + vaultQS(), {});
    dot.className  = `status-dot ${res.reachable ? "green" : "red"}`;
    text.textContent = res.reachable ? "Connected ✓" : `Unreachable — ${res.reason}`;
    toast(res.reachable ? "REST API reachable." : res.reason, res.reachable ? "success" : "error");
  }));

  document.getElementById("adapter-clear-btn").addEventListener("click", safe(async () => {
    document.getElementById("adapter-key").value = "";
    await PUT("/api/settings/adapter" + vaultQS(), { api_key: "", host: "127.0.0.1", port: 27123 });
    document.getElementById("adapter-dot").className = "status-dot grey";
    document.getElementById("adapter-status-text").textContent = "Key cleared";
    toast(adapterVault ? `API key cleared for "${adapterVault}".` : "API key cleared.", "success");
    await loadVaults();
    await loadAdapterSettings();
    await loadStatus();
  }));

  // ── AI Rules view ──────────────────────────────────────────────────
  const RULE_PRESETS = {
    homelab: `Store all infrastructure notes under the HomeLab/ folder.
  Tag every infrastructure note with #home-lab and a sub-tag like #home-lab/proxmox.
  Always include an Architecture section in system notes.
  Link new service notes to [[MOC - Home Infrastructure]].
  Use the system template for any new service or tool note.`,
    zettelkasten: `Every note must contain exactly one idea (atomic notes only).
  Always assign a unique numeric ID prefix to note filenames.
  New notes must link to at least one existing note — no orphans.
  Use MOC notes to organise clusters of related ideas.
  Tags should be sparse — only add a tag if it describes a meaningful category.`,
    gtd: `All tasks must have a due date and a priority.
  Capture notes go in Inbox/ — do not create notes directly in project folders.
  Review notes in Inbox/ and move them during weekly review.
  Every project must have a dedicated note with a task list.
  Use the project template for all project notes.`,
    safe: `Never create, update, or delete any file without explicit user instruction.
  Do not infer intent — always confirm before writing.
  Treat all vault operations as read-only unless the user explicitly says to write.
  Never append to existing notes without showing the user what will be added first.`,
  };

  async function loadRules() {
    const res = await GET("/api/rules");
    document.getElementById("rules-textarea").value = res.rules || "";
    updateRulesCount();
    updateRulesPreview(res.rules);
  }

  function updateRulesCount() {
    const lines = document.getElementById("rules-textarea").value
      .split("\n").filter((l) => l.trim() && !l.startsWith("#")).length;
    document.getElementById("rules-count").textContent = lines;
  }

  async function updateRulesPreview(rules) {
    try {
      const res = await GET("/api/rules/system-prompt");
      document.getElementById("rules-preview").textContent = res.system_prompt;
    } catch { /* non-fatal */ }
  }

  document.getElementById("rules-textarea").addEventListener("input", () => {
    updateRulesCount();
  });

  document.getElementById("rules-save-btn").addEventListener("click", safe(async () => {
    const rules = document.getElementById("rules-textarea").value;
    const res = await PUT("/api/rules", { rules });
    document.getElementById("rules-status").textContent =
      `Saved ${res.rule_count} rule${res.rule_count !== 1 ? "s" : ""}.`;
    toast(`${res.rule_count} rules saved.`, "success");
    await updateRulesPreview(rules);
  }));

  document.getElementById("rules-reset-btn").addEventListener("click", safe(async () => {
    await loadRules();
    toast("Rules reloaded from disk.", "info");
  }));

  document.getElementById("rule-presets").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-preset]");
    if (!btn) return;
    const preset = RULE_PRESETS[btn.dataset.preset];
    if (!preset) return;
    const ta = document.getElementById("rules-textarea");
    ta.value = ta.value.trim()
      ? ta.value.trimEnd() + "\n\n# " + btn.dataset.preset + " preset\n" + preset
      : preset;
    updateRulesCount();
    toast(`"${btn.dataset.preset}" rules appended.`, "success");
  });


  // Wire per-section tabs once
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const section = btn.closest("section") || document;
      section.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      section.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`)?.classList.add("active");
    });
  });

  window.__obsidianMcpLegacy = {
    loadVaults,
    loadStatus,
    loadPermissions,
    loadNotes,
    readNote,
    loadAdapterSettings,
    loadServerInfo,
    loadRules,
  };

  (async () => {
    try {
      await loadVaults();
      await Promise.allSettled([
        loadStatus(),
        loadPermissions(),
        loadNotes(),
        loadAdapterSettings(),
        loadServerInfo(),
        loadRules(),
      ]);
    } catch (e) {
      toast(e.message, "error");
    }
  })();
}
