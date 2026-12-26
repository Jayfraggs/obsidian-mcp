/* Main entrypoint for the Obsidian MCP Web UI (U01). */

import { onAuthRequired } from "./api.js";
import { initCommandPalette } from "./components/command-palette.js";
import { initLegacyViews } from "./legacy.js";
import { navigate, startRouter } from "./router.js";
import { state, subscribe, updateState } from "./state.js";
import { applyTheme, cycleTheme, getSavedTheme, icon, toast } from "./ui.js";
import { initActivityView } from "./views/activity.js";
import { initGraphView } from "./views/graph.js";
import { initNotesView } from "./views/notes.js";
import { initOverviewView } from "./views/overview.js";
import { initPermissionsView } from "./views/permissions.js";
import { initPluginWorkbench } from "./views/plugins/workbench.js";
import { initReviewLinksView } from "./views/review-links.js";
import { initSearchView } from "./views/search.js";
import { initVaultsView } from "./views/vaults.js";

function initShell() {
  // Theme toggle (light -> dark -> system)
  const initialTheme = getSavedTheme();
  updateState({ theme: applyTheme(initialTheme) });
  document.getElementById("theme-toggle")?.addEventListener("click", () => {
    const next = cycleTheme(state.theme);
    updateState({ theme: next });
    toast(`Theme set to ${next}.`, "info", 1800);
  });

  // Mobile drawer toggle
  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  const menuBtn = document.getElementById("menu-btn");
  function closeDrawer() {
    sidebar?.classList.remove("open");
    backdrop?.classList.remove("open");
    menuBtn?.setAttribute("aria-expanded", "false");
  }
  menuBtn?.addEventListener("click", () => {
    const open = sidebar?.classList.toggle("open");
    backdrop?.classList.toggle("open", !!open);
    menuBtn.setAttribute("aria-expanded", String(!!open));
  });
  backdrop?.addEventListener("click", closeDrawer);

  // Collapsible Plugins sidebar group
  const plugToggle = document.getElementById("plugins-group-toggle");
  const plugItems = document.getElementById("plugins-group-items");
  if (plugToggle && plugItems) {
    let collapsed = false;
    try { collapsed = localStorage.getItem("obsidian_mcp_plugins_collapsed") === "1"; } catch { /* ignore */ }
    const sync = () => {
      plugToggle.setAttribute("aria-expanded", String(!collapsed));
      plugItems.hidden = collapsed;
    };
    sync();
    plugToggle.addEventListener("click", () => {
      collapsed = !collapsed;
      try { localStorage.setItem("obsidian_mcp_plugins_collapsed", collapsed ? "1" : "0"); } catch { /* ignore */ }
      sync();
    });
  }

  // Auth banner on HTTP 401
  const authBanner = document.getElementById("auth-banner");
  onAuthRequired((msg) => {
    if (authBanner) {
      authBanner.hidden = false;
      const textEl = authBanner.querySelector(".auth-banner-text");
      if (textEl) textEl.textContent = msg;
    }
  });

  // Command palette trigger stub (upgraded in U06)
  document.getElementById("cmd-trigger")?.addEventListener("click", () => {
    if (window.__openCommandPalette) {
      window.__openCommandPalette();
    } else {
      navigate("search");
      document.getElementById("search-query")?.focus();
    }
  });

  // Keep topbar status pill honest and identical to /api/overview wording
  subscribe((s) => {
    const pill = document.getElementById("server-status-pill");
    if (pill && s.overview) {
      const level = s.overview.status_level || (s.overview.adapter_ok ? "ok" : "error");
      const dot = level === "error" ? "red" : level === "warn" ? "amber" : "green";
      const cls = level === "error" ? "error" : level === "warn" ? "warn" : "ok";
      pill.className = `topbar-status-pill ${cls}`;
      pill.innerHTML = `<span class="status-dot ${dot}" aria-hidden="true"></span><span>${s.overview.status_label}</span>`;
      if (s.status) {
        pill.title = `${s.status.server_name} · ${s.status.vault_path}`;
      }
    } else if (pill && s.status) {
      const hasErr = Boolean(s.status.vault_error) || s.status.adapter === "unavailable";
      pill.className = `topbar-status-pill ${hasErr ? "error" : "ok"}`;
      const label = hasErr
        ? "Adapter unreachable"
        : `${s.status.adapter} ready`;
      pill.innerHTML = `<span class="status-dot ${hasErr ? "red" : "green"}" aria-hidden="true"></span><span>${label}</span>`;
      pill.title = `${s.status.server_name} · ${s.status.vault_path}`;
    }
    const singleVault = document.getElementById("vault-single-name");
    if (singleVault) {
      singleVault.hidden = !!s.multi;
      if (s.status) singleVault.textContent = s.status.vault || s.activeVault || "default";
    }
  });

  // Hydrate inline SVG icon marks inside static shell if any placeholders exist
  document.querySelectorAll("[data-icon]").forEach((el) => {
    el.innerHTML = icon(el.dataset.icon);
  });
}

initShell();
initLegacyViews();
initActivityView();
initOverviewView();
initNotesView();
initSearchView();
initGraphView();
initPermissionsView();
initPluginWorkbench();
initReviewLinksView();
initVaultsView();
initCommandPalette();
startRouter();
