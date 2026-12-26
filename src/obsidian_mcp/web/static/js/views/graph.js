/* Upgraded Graph view (U08) — lightweight SVG renderer with pan/zoom, search, cap guard, and tag-edge toggle. */

import { GET } from "../api.js";
import { navigate, onRoute } from "../router.js";
import { escapeHtml, toast } from "../ui.js";
import { DEFAULT_NODE_CAP, prepareGraphView } from "./graph-layout.js";

export function initGraphView() {
  const section = document.getElementById("view-graph");
  if (!section) return;

  const loadBtn = document.getElementById("load-graph");
  const outputPre = document.getElementById("graph-output");
  const stageEl = document.getElementById("graph-stage");
  const metaEl = document.getElementById("graph-meta");
  const filterInput = document.getElementById("graph-filter");
  const tagEdgesToggle = document.getElementById("graph-tag-edges");
  const zoomInBtn = document.getElementById("graph-zoom-in");
  const zoomOutBtn = document.getElementById("graph-zoom-out");
  const zoomResetBtn = document.getElementById("graph-zoom-reset");

  let rawData = null;
  let filterText = "";
  let scale = 1;
  let tx = 0;
  let ty = 0;
  let dragging = false;
  let dragStart = { x: 0, y: 0 };

  function applyTransform() {
    const g = stageEl?.querySelector("#graph-viewport");
    if (g) g.setAttribute("transform", `translate(${tx} ${ty}) scale(${scale})`);
  }

  function renderGraph() {
    if (!stageEl || !rawData) return;
    const view = prepareGraphView(rawData, {
      query: filterText,
      maxNodes: DEFAULT_NODE_CAP,
      width: 820,
      height: 500,
    });

    if (metaEl) {
      const capMsg = view.capped
        ? ` · Showing top ${view.nodes.length} of ${view.totalMatching} matching nodes (filter to narrow)`
        : "";
      metaEl.textContent = `${view.totalNodes} nodes · ${view.totalEdges} edges${capMsg}`;
    }

    if (!view.nodes.length) {
      stageEl.innerHTML = `<div class="empty" style="padding:40px">No graph nodes match "${escapeHtml(filterText)}".</div>`;
      return;
    }

    const edgeLines = view.edges
      .map(
        (e) =>
          `<line x1="${e.x1}" y1="${e.y1}" x2="${e.x2}" y2="${e.y2}" stroke="${e.type === "tag" ? "var(--warn-dot)" : "var(--border-strong)"}" stroke-width="1.2" stroke-opacity="0.65" />`
      )
      .join("");

    const nodeCircles = view.nodes
      .map((n) => {
        const r = Math.min(12, 4 + Math.sqrt(n.degree) * 1.4);
        return `
          <g class="graph-node" data-note="${escapeHtml(n.id)}" style="cursor:pointer" tabindex="0" role="button" aria-label="Open ${escapeHtml(n.id)}">
            <circle cx="${n.x}" cy="${n.y}" r="${r.toFixed(1)}" fill="var(--accent)" stroke="var(--surface)" stroke-width="1.5" />
            <text x="${n.x}" y="${(n.y + r + 11).toFixed(1)}" text-anchor="middle" font-size="10" fill="var(--ink)">${escapeHtml(n.label.slice(0, 20))}</text>
          </g>`;
      })
      .join("");

    stageEl.innerHTML = `
      <svg viewBox="0 0 820 500" role="img" aria-label="Vault relationship graph">
        <g id="graph-viewport" transform="translate(${tx} ${ty}) scale(${scale})">
          ${edgeLines}
          ${nodeCircles}
        </g>
      </svg>`;

    const svg = stageEl.querySelector("svg");
    svg?.addEventListener("pointerdown", (e) => {
      if (e.target.closest(".graph-node")) return;
      dragging = true;
      dragStart = { x: e.clientX - tx, y: e.clientY - ty };
      svg.setPointerCapture?.(e.pointerId);
    });
    svg?.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      tx = e.clientX - dragStart.x;
      ty = e.clientY - dragStart.y;
      applyTransform();
    });
    svg?.addEventListener("pointerup", () => { dragging = false; });
    svg?.addEventListener("wheel", (e) => {
      e.preventDefault();
      const factor = e.deltaY < 0 ? 1.15 : 0.87;
      scale = Math.max(0.3, Math.min(4, scale * factor));
      applyTransform();
    }, { passive: false });
  }

  async function loadGraph() {
    const includeTags = Boolean(tagEdgesToggle?.checked);
    if (metaEl) metaEl.textContent = "Loading graph…";
    try {
      rawData = await GET(`/api/tools/relationship-graph?include_tag_edges=${includeTags}`);
      if (outputPre) {
        outputPre.textContent = `Nodes: ${rawData.nodes?.length || 0} · Edges: ${rawData.edges?.length || 0}\n\n` + JSON.stringify(rawData, null, 2);
      }
      scale = 1;
      tx = 0;
      ty = 0;
      renderGraph();
    } catch (err) {
      if (metaEl) metaEl.textContent = "";
      if (stageEl) stageEl.innerHTML = `<div class="card" style="margin:16px;border-color:var(--danger-dot)"><p class="hint">${escapeHtml(err.message)}</p></div>`;
    }
  }

  stageEl?.addEventListener("click", (e) => {
    const node = e.target.closest(".graph-node");
    if (node) {
      navigate("notes");
      window.__obsidianMcpLegacy?.readNote?.(node.dataset.note)?.catch?.((err) => toast(err.message, "error"));
    }
  });
  stageEl?.addEventListener("keydown", (e) => {
    const node = e.target.closest(".graph-node");
    if (node && (e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      navigate("notes");
      window.__obsidianMcpLegacy?.readNote?.(node.dataset.note)?.catch?.((err) => toast(err.message, "error"));
    }
  });

  loadBtn?.addEventListener("click", loadGraph);
  tagEdgesToggle?.addEventListener("change", () => { if (rawData) loadGraph(); });
  filterInput?.addEventListener("input", (e) => {
    filterText = e.target.value;
    renderGraph();
  });
  zoomInBtn?.addEventListener("click", () => { scale = Math.min(4, scale * 1.25); applyTransform(); });
  zoomOutBtn?.addEventListener("click", () => { scale = Math.max(0.3, scale * 0.8); applyTransform(); });
  zoomResetBtn?.addEventListener("click", () => { scale = 1; tx = 0; ty = 0; applyTransform(); });

  onRoute("graph", () => {
    if (!rawData) loadGraph();
  });
}
