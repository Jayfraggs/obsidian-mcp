/* Review Links view (U03) — read-only list of unresolved wikilinks with Open note action. */

import { GET } from "../api.js";
import { navigate, onRoute } from "../router.js";
import { escapeHtml, icon, toast } from "../ui.js";

export function initReviewLinksView() {
  const root = document.getElementById("review-links-root");
  if (!root) return;

  root.addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-open-note]");
    if (!btn) return;
    const notePath = btn.dataset.openNote;
    navigate("notes");
    try {
      if (window.__obsidianMcpLegacy?.readNote) {
        await window.__obsidianMcpLegacy.readNote(notePath);
      }
    } catch (err) {
      toast(err?.message || `Failed to open ${notePath}`, "error");
    }
  });

  async function refresh() {
    root.innerHTML = `<div class="card"><p class="hint">Loading unresolved links…</p></div>`;
    try {
      const data = await GET("/api/links/unresolved?limit=200");
      if (!data.ready) {
        root.innerHTML = `
          <div class="card">
            <div class="card-title">${icon("info")}Backlink index not ready</div>
            <p class="hint">Unresolved links will appear here once the backlink index finishes building.</p>
          </div>`;
        return;
      }
      const items = data.items || [];
      if (!items.length) {
        root.innerHTML = `
          <div class="card">
            <div class="card-title">${icon("check")}No unresolved links</div>
            <p class="hint">Every indexed wikilink and internal markdown link resolves to an existing note.</p>
          </div>`;
        return;
      }

      const rows = items
        .map((item) => {
          const sources = (item.sources || [])
            .map(
              (src) =>
                `<button type="button" class="btn-sm" data-open-note="${escapeHtml(src)}" title="Open ${escapeHtml(src)}">${icon("file")}${escapeHtml(src)}</button>`
            )
            .join(" ");
          return `
            <tr>
              <td><span class="code-chip">[[${escapeHtml(item.target)}]]</span></td>
              <td>${escapeHtml(String(item.count))}</td>
              <td><div class="btn-row" style="margin-top:0">${sources}</div></td>
            </tr>`;
        })
        .join("");

      const truncated =
        data.total > items.length
          ? `<div class="hint" style="margin-top:10px">Showing first ${items.length} of ${data.total} unresolved link targets.</div>`
          : "";

      root.innerHTML = `
        <div class="card">
          <div class="card-title" style="justify-content:space-between">
            <span>${escapeHtml(String(data.total))} unresolved link target(s)</span>
            <button type="button" class="btn-sm" data-health-route="overview" id="review-back-btn">${icon("home")}Back to Overview</button>
          </div>
          <div style="overflow-x:auto">
            <table class="data-table">
              <thead>
                <tr><th>Missing target</th><th>Refs</th><th>Source note(s)</th></tr>
              </thead>
              <tbody>${rows}</tbody>
            </table>
          </div>
          ${truncated}
        </div>`;

      root.querySelector("#review-back-btn")?.addEventListener("click", () => navigate("overview"));
    } catch (err) {
      root.innerHTML = `
        <div class="card" style="border-color:var(--danger-dot)">
          <div class="card-title">Failed to load unresolved links</div>
          <p class="hint">${escapeHtml(err.message || "Unexpected error")}</p>
        </div>`;
    }
  }

  onRoute("review-links", refresh);
}
