/* Hash-based router (#/overview, #/notes, #/plugins/<tool>, ...).
 * Preserves browser back/forward, sets aria-current="page", updates document.title,
 * closes the mobile drawer, and moves focus to the view heading.
 */

import { recordRecent } from "./ui.js";

export const VIEW_TITLES = {
  overview: "Overview",
  notes: "Notes",
  search: "Search",
  knowledge: "Knowledge",
  graph: "Graph",
  plugins: "Plugins",
  dataview: "Dataview",
  tasks: "Tasks",
  templater: "Templater",
  excalidraw: "Excalidraw",
  omnisearch: "Omnisearch",
  vaults: "Vaults",
  permissions: "Permissions",
  rules: "AI Rules",
  activity: "Activity",
  settings: "Settings",
  docs: "Docs",
  "review-links": "Review Links",
};

const _hooks = new Map();

export function onRoute(viewName, fn) {
  if (!_hooks.has(viewName)) _hooks.set(viewName, []);
  _hooks.get(viewName).push(fn);
}

const LEGACY_PLUGIN_ROUTES = {
  knowledge: "knowledge-build-moc",
  dataview: "dataview-dashboard",
  tasks: "tasks-aggregate",
  templater: "templater-list",
  excalidraw: "excalidraw-architecture",
  omnisearch: "omnisearch-optimise",
};

export function parseHash() {
  const raw = (window.location.hash || "").replace(/^#/, "");
  if (!raw || raw.startsWith("token=")) {
    return { view: "overview", param: "", query: new URLSearchParams() };
  }
  const [pathPart, qs] = raw.split("?");
  const cleaned = pathPart.replace(/^\/+/, "");
  const parts = cleaned.split("/");
  const candidate = parts[0] || "overview";
  if (LEGACY_PLUGIN_ROUTES[candidate] && !document.getElementById(`view-${candidate}`)) {
    return {
      view: "plugins",
      param: parts.slice(1).join("/") || LEGACY_PLUGIN_ROUTES[candidate],
      query: new URLSearchParams(qs || ""),
    };
  }
  const view = VIEW_TITLES[candidate] && document.getElementById(`view-${candidate}`) ? candidate : "overview";
  const param = parts.slice(1).map((p) => decodeURIComponent(p)).join("/");
  return { view, param, query: new URLSearchParams(qs || "") };
}

export function navigate(view, param = "", query = null) {
  let hash = `#/${view}`;
  if (param) hash += `/${param.split("/").map(encodeURIComponent).join("/")}`;
  if (query) {
    const qs = query instanceof URLSearchParams ? query.toString() : new URLSearchParams(query).toString();
    if (qs) hash += `?${qs}`;
  }
  if (window.location.hash === hash) {
    activateRoute();
  } else {
    window.location.hash = hash;
  }
}

export function activateRoute() {
  const { view, param, query } = parseHash();

  document.querySelectorAll(".view").forEach((el) => el.classList.remove("active"));
  const target = document.getElementById(`view-${view}`);
  if (target) target.classList.add("active");

  document.querySelectorAll(".nav-btn").forEach((btn) => {
    const active = btn.dataset.view === view;
    btn.classList.toggle("active", active);
    if (active) btn.setAttribute("aria-current", "page");
    else btn.removeAttribute("aria-current");
  });

  document.title = `${VIEW_TITLES[view] || "Obsidian MCP"} — Obsidian MCP`;

  // Close mobile drawer on navigation
  document.getElementById("sidebar")?.classList.remove("open");
  document.getElementById("sidebar-backdrop")?.classList.remove("open");

  recordRecent({ kind: "view", id: view, label: VIEW_TITLES[view] || view, hash: `#/${view}` });

  const heading = target?.querySelector(".view-header h2, .view-header h1");
  if (heading) {
    if (!heading.hasAttribute("tabindex")) heading.setAttribute("tabindex", "-1");
    heading.focus({ preventScroll: true });
  }

  const fns = _hooks.get(view) || [];
  fns.forEach((fn) => fn({ view, param, query }));
}

export function startRouter() {
  window.addEventListener("hashchange", activateRoute);
  document.querySelectorAll("[data-view]").forEach((btn) => {
    btn.addEventListener("click", () => navigate(btn.dataset.view));
  });
  activateRoute();
}
