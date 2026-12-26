/* Full Activity page (#/activity) with filters, pagination, pause/resume, and clear-log confirmation (U02). */

import { DEL } from "../api.js";
import { createActivityFeed } from "../components/activity-feed.js";
import { onRoute } from "../router.js";
import { state } from "../state.js";
import { confirmDialog, icon, safe, toast } from "../ui.js";

let _feed = null;

export function initActivityView() {
  const root = document.getElementById("activity-root");
  if (!root) return;

  root.innerHTML = `
    <div class="card">
      <div class="input-row" style="flex-wrap:wrap;margin-bottom:12px">
        <label for="act-outcome" class="hint" style="margin:0;align-self:center">Outcome</label>
        <select id="act-outcome" style="width:auto;min-width:120px">
          <option value="">All outcomes</option>
          <option value="ok">ok</option>
          <option value="blocked">blocked</option>
          <option value="error">error</option>
        </select>
        <input id="act-tool" type="text" placeholder="Filter by tool name…" aria-label="Filter by tool name" style="max-width:200px">
        <input id="act-q" type="search" placeholder="Search target or summary…" aria-label="Search activity" style="min-width:180px">
        <button type="button" id="act-pause">${icon("activity")}<span>Pause</span></button>
        <button type="button" id="act-clear" class="btn-danger">${icon("trash")}<span>Clear log</span></button>
      </div>
      <div id="act-feed-container"></div>
      <div class="btn-row" style="justify-content:center;margin-top:12px">
        <button type="button" id="act-more" class="btn-sm">Load older events</button>
      </div>
    </div>
  `;

  const container = document.getElementById("act-feed-container");
  _feed = createActivityFeed({
    container,
    limit: 30,
    pollMs: 2500,
    showControls: true,
  });

  const applyFilters = safe(async () => {
    await _feed.setFilters({
      outcome: document.getElementById("act-outcome").value,
      tool: document.getElementById("act-tool").value.trim(),
      q: document.getElementById("act-q").value.trim(),
    });
  });

  document.getElementById("act-outcome").addEventListener("change", applyFilters);
  document.getElementById("act-tool").addEventListener("input", applyFilters);
  document.getElementById("act-q").addEventListener("input", applyFilters);

  document.getElementById("act-pause").addEventListener("click", (e) => {
    const next = _feed.setPaused(!_feed.isPaused());
    const label = e.currentTarget.querySelector("span");
    if (label) label.textContent = next ? "Resume" : "Pause";
    toast(next ? "Live updates paused." : "Live updates resumed.", "info", 1600);
  });

  document.getElementById("act-more").addEventListener("click", safe(async () => {
    const added = await _feed.loadMore();
    if (!added) toast("No older events.", "info", 1800);
  }));

  document.getElementById("act-clear").addEventListener("click", safe(async () => {
    const ok = await confirmDialog({
      title: "Clear activity log?",
      body: `<p>This removes recorded MCP event history for this view. Vault notes are never affected.</p>`,
      confirmLabel: "Clear log",
      danger: true,
    });
    if (!ok) return;
    const res = await DEL("/api/activity");
    toast(`Cleared ${res.deleted} event(s).`, "success");
    await _feed.loadInitial();
  }));

  onRoute("activity", ({ query }) => {
    const outcome = query.get("outcome") || "";
    const tool = query.get("tool") || "";
    document.getElementById("act-outcome").value = outcome;
    document.getElementById("act-tool").value = tool;
    _feed.setFilters({ outcome, tool, q: document.getElementById("act-q").value.trim() }).catch(() => {});
    _feed.setVault(state.multi ? state.activeVault : "");
    _feed.start();
  });
}
