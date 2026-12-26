/* Reusable live activity-feed component (U02) used on Overview and Activity views. */

import { GET, POST } from "../api.js";
import { escapeHtml, formatClockTime, formatRelativeTime, icon, toast } from "../ui.js";

function outcomeBadge(outcome) {
  if (outcome === "ok") return `<span class="badge ok">ok</span>`;
  if (outcome === "blocked") return `<span class="badge danger">blocked</span>`;
  return `<span class="badge warn">error</span>`;
}

function extractTrashPath(ev) {
  if (ev.tool !== "delete_note" || ev.outcome !== "ok") return null;
  const m = (ev.summary || "").match(/trashed_to=(.+)$/);
  return m ? m[1].trim() : null;
}

export function createActivityFeed({
  container,
  limit = 12,
  vault = "",
  pollMs = 2000,
  showControls = false,
  onNewEvents = null,
} = {}) {
  let events = [];
  let latestId = null;
  let paused = false;
  let timer = null;
  let filters = { outcome: "", tool: "", q: "" };

  function render() {
    if (!container) return;
    if (!events.length) {
      container.innerHTML = `<div class="empty">${icon("activity")}<div>No MCP activity recorded yet.</div><div class="hint">Tool calls made by connected MCP clients will appear here live.</div></div>`;
      return;
    }
    const items = events
      .map((ev) => {
        const target = (ev.targets || []).join(", ") || ev.summary || "";
        const trashPath = extractTrashPath(ev);
        const restoreBtn = trashPath
          ? `<button type="button" class="btn-sm" data-restore="${escapeHtml(trashPath)}">${icon("refresh")}Restore</button>`
          : "";
        return `
          <li class="activity-row" data-id="${ev.id}">
            <span class="activity-time" title="${escapeHtml(formatClockTime(ev.ts))}">${escapeHtml(formatRelativeTime(ev.ts))}</span>
            <span class="code-chip">${escapeHtml(ev.tool)}</span>
            <span class="activity-target" title="${escapeHtml(target)}">${escapeHtml(target)}</span>
            ${outcomeBadge(ev.outcome)}
            ${restoreBtn}
          </li>`;
      })
      .join("");
    container.innerHTML = `<ul class="activity-list" aria-live="polite" aria-relevant="additions">${items}</ul>`;
  }

  container?.addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-restore]");
    if (!btn) return;
    const tp = btn.dataset.restore;
    btn.disabled = true;
    try {
      const res = await POST("/api/activity/restore", { trash_path: tp });
      toast(`Restored ${res.restored_to || res.path || tp}.`, "success");
    } catch (err) {
      toast(err.message, "error");
    } finally {
      btn.disabled = false;
    }
  });

  function buildParams(extra = {}) {
    const p = new URLSearchParams({ limit: String(limit) });
    if (vault) p.set("vault", vault);
    if (filters.outcome) p.set("outcome", filters.outcome);
    if (filters.tool) p.set("tool", filters.tool);
    if (filters.q) p.set("q", filters.q);
    Object.entries(extra).forEach(([k, v]) => {
      if (v !== null && v !== undefined && v !== "") p.set(k, String(v));
    });
    return p;
  }

  async function loadInitial() {
    const data = await GET(`/api/activity?${buildParams()}`);
    events = data.events || [];
    latestId = events.length ? events[0].id : null;
    render();
    return events;
  }

  async function poll() {
    if (paused) return;
    try {
      const extra = latestId ? { since_id: latestId } : {};
      const data = await GET(`/api/activity?${buildParams(extra)}`);
      const fresh = data.events || [];
      if (fresh.length) {
        const seen = new Set(events.map((e) => e.id));
        const unique = fresh.filter((e) => !seen.has(e.id));
        if (unique.length) {
          events = [...unique, ...events].slice(0, Math.max(limit, events.length + unique.length));
          latestId = events[0].id;
          render();
          if (onNewEvents) onNewEvents(unique);
        }
      }
    } catch {
      /* ignore transient poll error */
    }
  }

  async function loadMore() {
    if (!events.length) return 0;
    const oldestId = events[events.length - 1].id;
    const data = await GET(`/api/activity?${buildParams({ before_id: oldestId })}`);
    const older = data.events || [];
    if (older.length) {
      events = [...events, ...older];
      render();
    }
    return older.length;
  }

  function start() {
    stop();
    loadInitial().catch(() => {});
    if (pollMs > 0) timer = setInterval(poll, pollMs);
  }

  function stop() {
    if (timer) {
      clearInterval(timer);
      timer = null;
    }
  }

  return {
    start,
    stop,
    loadInitial,
    loadMore,
    setFilters(next) {
      filters = { ...filters, ...next };
      return loadInitial();
    },
    setVault(v) {
      vault = v || "";
      return loadInitial();
    },
    setPaused(flag) {
      paused = !!flag;
      return paused;
    },
    isPaused: () => paused,
    _showControls: showControls,
  };
}
