/* Overview landing view (U03) — stats, quick actions, live activity, and honest health checks. */

import { GET } from "../api.js";
import { createActivityFeed } from "../components/activity-feed.js";
import { navigate, onRoute } from "../router.js";
import { state, updateState } from "../state.js";
import { escapeHtml, formatRelativeTime, icon } from "../ui.js";

function healthDotClass(level) {
  if (level === "error") return "red";
  if (level === "warn") return "amber";
  return "green";
}

function healthBadgeClass(level) {
  if (level === "error") return "danger";
  if (level === "warn") return "warn";
  return "ok";
}

function renderStats(data) {
  const indexReady = Boolean(data.index?.ready);
  const noteVal =
    data.note_count !== null && data.note_count !== undefined
      ? String(data.note_count)
      : indexReady
        ? "0"
        : "building…";
  const noteSub = !indexReady
    ? "Backlink index pending"
    : data.note_count === 0
      ? "Empty vault — create your first note"
      : data.index?.updated_at
        ? `Index updated ${formatRelativeTime(data.index.updated_at)}`
        : "Index ready";

  const todayCalls = data.activity?.today_total ?? 0;
  const todayBlocked = data.activity?.today_blocked ?? 0;
  const lastCallTs = data.activity?.last_event_ts ?? null;
  const lastCallVal = lastCallTs ? formatRelativeTime(lastCallTs) : "None yet";
  const lastCallSub = lastCallTs
    ? `Last MCP tool: ${data.activity?.last_tool || "unknown"}`
    : "No MCP calls recorded yet";

  return `
    <div class="stat-grid">
      <div class="stat-card">
        <div class="stat-label">Notes</div>
        <div class="stat-value">${escapeHtml(noteVal)}</div>
        <div class="stat-sub">${escapeHtml(noteSub)}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Allowed tools</div>
        <div class="stat-value">${escapeHtml(String(data.tools_allowed))} / ${escapeHtml(String(data.tools_total))}</div>
        <div class="stat-sub">Profile: ${escapeHtml(data.profile)}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Calls today</div>
        <div class="stat-value">${escapeHtml(String(todayCalls))}</div>
        <div class="stat-sub">${todayBlocked > 0 ? `${todayBlocked} blocked today` : "0 blocked today"}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Last MCP call</div>
        <div class="stat-value" style="font-size:20px">${escapeHtml(lastCallVal)}</div>
        <div class="stat-sub">${escapeHtml(lastCallSub)}</div>
      </div>
    </div>`;
}

function renderQuickActions() {
  return `
    <div class="btn-row" style="margin-bottom:16px" aria-label="Quick actions">
      <button type="button" class="btn-primary" data-quick="new-note">${icon("note")}New note</button>
      <button type="button" data-quick="search">${icon("search")}Search vault</button>
      <button type="button" data-quick="vaults">${icon("vaults")}${state.multi ? "Switch vault" : "Manage vaults"}</button>
    </div>`;
}

function renderEmptyVaultBanner(data) {
  if (!data.adapter_ok) {
    return `
      <div class="card" style="border-color:var(--danger-dot)">
        <div class="card-title"><span class="status-dot red" aria-hidden="true"></span>Adapter unreachable</div>
        <p class="hint" style="margin-bottom:10px">
          The active vault adapter (${escapeHtml(data.adapter)}) failed its health check.
          Verify the vault path exists or that Obsidian Local REST API is running and configured.
        </p>
        <button type="button" class="btn-primary btn-sm" data-health-route="vaults">Open Vaults</button>
      </div>`;
  }
  if (data.index?.ready && data.note_count === 0) {
    return `
      <div class="card">
        <div class="card-title">${icon("note")}Empty vault</div>
        <p class="hint" style="margin-bottom:10px">No markdown notes were found in this vault yet. Create your first note to populate the index.</p>
        <button type="button" class="btn-primary btn-sm" data-quick="new-note">Create first note</button>
      </div>`;
  }
  return "";
}

function renderHealthPanel(data) {
  const checks = data.health || [];
  const items = checks
    .map((h) => {
      const action = h.action_route
        ? `<button type="button" class="btn-sm" data-health-route="${escapeHtml(h.action_route)}" style="margin-top:8px">${escapeHtml(h.action_label || "Inspect")}</button>`
        : "";
      return `
        <li style="padding:10px 0;border-bottom:1px solid var(--border)">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
            <span style="display:inline-flex;align-items:center;gap:8px;font-weight:600;font-size:13px">
              <span class="status-dot ${healthDotClass(h.status)}" aria-hidden="true"></span>
              ${escapeHtml(h.message)}
            </span>
            <span class="badge ${healthBadgeClass(h.status)}">${escapeHtml(h.status)}</span>
          </div>
          ${h.detail ? `<div class="hint" style="margin-top:4px">${escapeHtml(h.detail)}</div>` : ""}
          ${action}
        </li>`;
    })
    .join("");

  const trashLine =
    data.trash_count !== null && data.trash_count !== undefined
      ? `<div class="hint" style="margin-top:10px">Soft-delete trash: ${escapeHtml(String(data.trash_count))} file(s)</div>`
      : "";

  return `
    <div class="card">
      <div class="card-title">
        ${icon("shield")}Health
        <span class="badge ${healthBadgeClass(data.status_level)}" style="margin-left:auto">${escapeHtml(data.status_label)}</span>
      </div>
      <ul style="list-style:none;margin:0;padding:0">${items || '<li class="hint">No checks available.</li>'}</ul>
      ${trashLine}
    </div>`;
}

export function initOverviewView() {
  const root = document.getElementById("overview-root");
  if (!root) return;

  let feed = null;
  let lastVault = null;
  let isActive = false;

  function teardownFeed() {
    if (feed && typeof feed.stop === "function") feed.stop();
    feed = null;
  }

  function routeToTarget(routeStr) {
    if (!routeStr) return;
    const [pathPart, qs] = routeStr.split("?");
    navigate(pathPart, "", qs || null);
  }

  root.addEventListener("click", (e) => {
    const quick = e.target.closest("[data-quick]");
    if (quick) {
      const action = quick.dataset.quick;
      if (action === "new-note") {
        navigate("notes");
        document.getElementById("clear-note")?.click();
        document.getElementById("note-path")?.focus();
      } else if (action === "search") {
        navigate("search");
        document.getElementById("search-query")?.focus();
      } else if (action === "vaults") {
        navigate("vaults");
      }
      return;
    }
    const healthBtn = e.target.closest("[data-health-route]");
    if (healthBtn) {
      routeToTarget(healthBtn.dataset.healthRoute);
    }
  });

  async function refresh() {
    try {
      const data = await GET("/api/overview");
      updateState({ overview: data });
      lastVault = data.vault;

      const activitySlot = document.getElementById("overview-activity-slot");
      const statsSlot = document.getElementById("overview-stats-slot");
      const healthSlot = document.getElementById("overview-health-slot");
      const bannerSlot = document.getElementById("overview-banner-slot");

      if (!statsSlot || !healthSlot || !activitySlot || !bannerSlot) {
        root.innerHTML = `
          <div id="overview-banner-slot"></div>
          <div id="overview-stats-slot"></div>
          ${renderQuickActions()}
          <div class="overview-grid">
            <div class="card">
              <div class="card-title" style="justify-content:space-between">
                <span style="display:inline-flex;align-items:center;gap:8px">${icon("activity")}Recent activity</span>
                <button type="button" class="btn-sm" data-health-route="activity">View all</button>
              </div>
              <div id="overview-activity-slot"></div>
            </div>
            <div id="overview-health-slot"></div>
          </div>`;
      }

      document.getElementById("overview-banner-slot").innerHTML = renderEmptyVaultBanner(data);
      document.getElementById("overview-stats-slot").innerHTML = renderStats(data);
      document.getElementById("overview-health-slot").innerHTML = renderHealthPanel(data);

      const feedHost = document.getElementById("overview-activity-slot");
      if (!feed || feed._vault !== data.vault) {
        teardownFeed();
        feed = createActivityFeed({
          container: feedHost,
          limit: 8,
          vault: state.multi ? data.vault : "",
          pollMs: 2500,
          showControls: false,
        });
        feed._vault = data.vault;
        await feed.loadInitial();
        if (isActive) feed.start();
      } else if (isActive) {
        feed.start();
      }
    } catch (err) {
      root.innerHTML = `
        <div class="card" style="border-color:var(--danger-dot)">
          <div class="card-title">Failed to load overview</div>
          <p class="hint">${escapeHtml(err.message || "Unexpected error")}</p>
        </div>`;
    }
  }

  onRoute("overview", () => {
    isActive = true;
    refresh();
  });

  // Pause live polling when navigating away from overview
  window.addEventListener("hashchange", () => {
    const hash = window.location.hash || "";
    const nowOverview = !hash || hash === "#/overview" || hash.startsWith("#/overview?");
    if (!nowOverview && isActive) {
      isActive = false;
      feed?.stop?.();
    }
  });

  // Re-fetch when vault or profile changes while on overview
  document.getElementById("vault-select")?.addEventListener("change", () => {
    if (isActive) {
      teardownFeed();
      setTimeout(refresh, 150);
    }
  });
  document.getElementById("profile-select")?.addEventListener("change", () => {
    if (isActive) setTimeout(refresh, 150);
  });

  // Expose helper for tests/debugging
  window.__obsidianOverview = { refresh, getLastVault: () => lastVault };
}
