/* Permissions screen (U05) — server-derived matrix, profile cards, Admin confirmation, blocked banner. */

import { GET, PUT } from "../api.js";
import { navigate, onRoute } from "../router.js";
import { state, updateState } from "../state.js";
import { confirmDialog, escapeHtml, icon, toast } from "../ui.js";

const GROUP_META = [
  { id: "read", label: "Read", desc: "Inspect notes, tags, tasks, graphs, and metadata without modifying files." },
  { id: "write", label: "Write", desc: "Create notes, append content, manage tasks/templates/diagrams, and update settings." },
  { id: "destructive", label: "Destructive", desc: "Delete, move, rename, overwrite notes, rename tags, or bulk find-and-replace." },
];

function requiredProfileLabel(allowedMap) {
  if (allowedMap.read_only) return null;
  if (allowedMap.safe_write) return "Needs Safe write";
  return "Needs Admin";
}

export function initPermissionsView() {
  const root = document.getElementById("permissions-root");
  if (!root) return;

  let matrix = null;
  let activitySummary = null;
  let filterText = "";

  async function selectProfile(profileId) {
    if (!matrix) return;
    const prev = matrix.active_profile;
    if (profileId === prev) return;

    if (profileId === "admin" && prev !== "admin") {
      const ok = await confirmDialog({
        title: "Switch to Admin profile?",
        body: "Admin enables destructive actions (delete, rename, move, bulk replace, and tag renames). This change applies to all connected AI clients on this machine for this vault.",
        confirmLabel: "Switch to Admin",
        danger: true,
      });
      if (!ok) return;
    }

    try {
      const summary = await PUT("/api/permissions/profile", { profile: profileId });
      matrix.active_profile = summary.profile;
      updateState({
        profile: summary.profile,
        allowedActions: summary.allowed_actions || [],
        blockedActions: summary.blocked_actions || [],
      });
      const sel = document.getElementById("profile");
      if (sel) sel.value = summary.profile;
      const saveBtn = document.getElementById("save-note");
      if (saveBtn) saveBtn.disabled = (summary.blocked_actions || []).includes("update_note");
      toast(`Switched permission profile to ${profileId.replace("_", " ")}.`, "success");
      render();
    } catch (err) {
      toast(err.message, "error");
    }
  }

  function render() {
    if (!matrix) return;
    const active = matrix.active_profile;
    const q = filterText.trim().toLowerCase();

    const blockedBanner =
      activitySummary && activitySummary.today_blocked > 0
        ? `
          <div class="card" style="border-color:var(--warn-dot);display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;padding:12px 16px">
            <div style="display:flex;align-items:center;gap:8px">
              <span class="status-dot amber" aria-hidden="true"></span>
              <span><strong>${escapeHtml(String(activitySummary.today_blocked))}</strong> tool call(s) were blocked today by the active profile.</span>
            </div>
            <button type="button" class="btn-sm" id="perm-view-blocked">${icon("activity")}View blocked calls</button>
          </div>`
        : "";

    const cards = (matrix.profiles || [])
      .map((p) => {
        const isActive = p.id === active;
        return `
          <button type="button" class="card" data-select-profile="${escapeHtml(p.id)}"
            aria-pressed="${String(isActive)}"
            style="text-align:left;display:flex;flex-direction:column;gap:8px;cursor:pointer;${isActive ? "border-color:var(--accent);border-width:2px" : ""}">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;width:100%">
              <span style="font-weight:700;font-size:15px">${escapeHtml(p.label)}</span>
              ${isActive ? `<span class="badge ok">Active</span>` : `<span class="badge neutral">Select</span>`}
            </div>
            <span class="hint" style="line-height:1.45">${escapeHtml(p.description)}</span>
            <span style="font-size:12px;font-weight:600;color:var(--ink);margin-top:auto">
              ${escapeHtml(String(p.allowed_count))} / ${escapeHtml(String(p.total_count))} tools allowed
            </span>
          </button>`;
      })
      .join("");

    const groupsHtml = GROUP_META.map((g) => {
      const items = (matrix.tools || []).filter(
        (t) =>
          t.group === g.id &&
          (!q ||
            t.tool.toLowerCase().includes(q) ||
            t.title.toLowerCase().includes(q) ||
            t.action.toLowerCase().includes(q))
      );
      const totalInGroup = matrix.groups?.[g.id] ?? items.length;
      const allowedInGroup = items.filter((t) => t.allowed[active]).length;

      const chips = items
        .map((t) => {
          const ok = Boolean(t.allowed[active]);
          const reqLabel = !ok ? requiredProfileLabel(t.allowed) : null;
          return `
            <span class="code-chip"
              title="${escapeHtml(t.title)} (${escapeHtml(t.action)})${reqLabel ? ` — ${reqLabel}` : " — Allowed"}"
              style="display:inline-flex;align-items:center;gap:6px;padding:4px 8px;${ok ? "" : "opacity:0.65;border:1px dashed var(--border-strong);background:var(--surface-2)"}">
              <span>${escapeHtml(t.tool)}</span>
              ${reqLabel ? `<span class="badge warn" style="font-size:10px;padding:1px 6px">${escapeHtml(reqLabel)}</span>` : ""}
            </span>`;
        })
        .join("");

      return `
        <div class="card">
          <div class="card-title" style="justify-content:space-between;flex-wrap:wrap">
            <span>${escapeHtml(g.label)} <span class="badge ${g.id === "destructive" ? "danger" : g.id === "write" ? "warn" : "ok"}">${allowedInGroup} / ${items.length} allowed${q ? ` (filtered from ${totalInGroup})` : ""}</span></span>
          </div>
          <p class="hint" style="margin-bottom:10px">${escapeHtml(g.desc)}</p>
          <div style="display:flex;flex-wrap:wrap;gap:6px">${chips || `<span class="hint">No tools match filter.</span>`}</div>
        </div>`;
    }).join("");

    root.innerHTML = `
      ${blockedBanner}
      <div class="three-col" style="margin-bottom:16px;grid-template-columns:repeat(auto-fit,minmax(220px,1fr))">${cards}</div>
      <div class="card" style="padding:12px 16px;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap">
        <div style="flex:1;min-width:220px">
          <label for="perm-filter" class="sr-only">Filter tools</label>
          <input id="perm-filter" type="search" value="${escapeHtml(filterText)}" placeholder="Filter tools by name, title, or action…">
        </div>
        <div class="hint">Derived live from <span class="code-chip">permissions.py</span>. Per-tool overrides are not supported; access is profile-based.</div>
      </div>
      ${groupsHtml}`;

    root.querySelector("#perm-view-blocked")?.addEventListener("click", () => {
      navigate("activity", "", "outcome=blocked");
    });
    const filterInput = root.querySelector("#perm-filter");
    filterInput?.addEventListener("input", (e) => {
      filterText = e.target.value;
      const pos = e.target.selectionStart;
      render();
      const restored = root.querySelector("#perm-filter");
      if (restored) {
        restored.focus();
        try { restored.setSelectionRange(pos, pos); } catch { /* ignore */ }
      }
    });
  }

  root.addEventListener("click", (e) => {
    const card = e.target.closest("[data-select-profile]");
    if (card) selectProfile(card.dataset.selectProfile);
  });

  window.addEventListener("obsidian:profile-changed", (e) => {
    if (matrix && e.detail?.profile) {
      matrix.active_profile = e.detail.profile;
      render();
    }
  });

  async function refresh() {
    try {
      const [m, act] = await Promise.all([
        GET("/api/permissions/matrix"),
        GET(`/api/activity/summary${state.multi && state.activeVault ? `?vault=${encodeURIComponent(state.activeVault)}` : ""}`).catch(() => null),
      ]);
      matrix = m;
      activitySummary = act;
      render();
    } catch (err) {
      root.innerHTML = `<div class="card" style="border-color:var(--danger-dot)"><div class="card-title">Failed to load permissions</div><p class="hint">${escapeHtml(err.message)}</p></div>`;
    }
  }

  onRoute("permissions", refresh);
}
