/* Upgraded Search view (U08) — debounced query, AbortController, highlighted snippets, keyboard nav, retry. */

import { GET } from "../api.js";
import { navigate, onRoute } from "../router.js";
import { escapeHtml, toast } from "../ui.js";

function highlightQuery(text, query) {
  const safe = escapeHtml(text || "");
  const q = String(query || "").trim();
  if (!q) return safe;
  const escaped = q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  try {
    return safe.replace(new RegExp(`(${escaped})`, "gi"), "<mark>$1</mark>");
  } catch {
    return safe;
  }
}

export function initSearchView() {
  const queryInput = document.getElementById("search-query");
  const searchBtn = document.getElementById("search-btn");
  const resultsEl = document.getElementById("search-results");
  const metaEl = document.getElementById("search-meta");
  if (!queryInput || !resultsEl) return;

  let timer = null;
  let abortCtrl = null;
  let items = [];
  let activeIdx = 0;

  function syncSelection() {
    resultsEl.querySelectorAll(".result-item").forEach((el, idx) => {
      const sel = idx === activeIdx;
      el.setAttribute("aria-selected", String(sel));
      el.style.outline = sel ? "2px solid var(--accent)" : "";
      if (sel) el.scrollIntoView?.({ block: "nearest" });
    });
  }

  function renderResults(q, backendLabel = "") {
    if (metaEl) {
      metaEl.textContent = items.length
        ? `${items.length} result(s)${backendLabel ? ` · backend: ${backendLabel}` : ""}`
        : q
          ? "0 results"
          : "";
    }
    if (!q.trim()) {
      resultsEl.innerHTML = `<div class="empty">Type at least 2 characters to search your vault.</div>`;
      return;
    }
    if (!items.length) {
      resultsEl.innerHTML = `<div class="empty">No notes matched "${escapeHtml(q)}". Try fewer words or create a new note.</div>`;
      return;
    }
    resultsEl.innerHTML = items
      .map(
        (r, idx) => `
          <div class="result-item" role="option" tabindex="0" data-idx="${idx}" data-note="${escapeHtml(r.path)}" aria-selected="${String(idx === activeIdx)}">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
              <span class="result-path">${highlightQuery(r.path, q)}</span>
              ${r.score !== undefined ? `<span class="badge neutral">${escapeHtml(String(r.score))}%</span>` : ""}
            </div>
            <div class="result-preview">${highlightQuery(r.preview || r.snippet || "", q)}</div>
          </div>`
      )
      .join("");
    syncSelection();
  }

  async function runSearch(q) {
    const trimmed = q.trim();
    if (abortCtrl) abortCtrl.abort();
    if (!trimmed) {
      items = [];
      renderResults("");
      return;
    }
    abortCtrl = new AbortController();
    resultsEl.innerHTML = `<div class="hint" style="padding:12px">Searching…</div>`;
    try {
      const res = await GET(`/api/search?q=${encodeURIComponent(trimmed)}&limit=20`, {
        signal: abortCtrl.signal,
      });
      const list = Array.isArray(res) ? res : res?.results || [];
      const backend = !Array.isArray(res) && res?.backend ? String(res.backend) : "";
      items = list;
      activeIdx = 0;
      renderResults(trimmed, backend);
    } catch (err) {
      if (err?.name === "AbortError") return;
      resultsEl.innerHTML = `
        <div class="card" style="border-color:var(--danger-dot)">
          <div class="card-title">Search failed</div>
          <p class="hint" style="margin-bottom:8px">${escapeHtml(err.message || "Unexpected error")}</p>
          <button type="button" class="btn-sm" id="search-retry-btn">Retry</button>
        </div>`;
      resultsEl.querySelector("#search-retry-btn")?.addEventListener("click", () => runSearch(trimmed));
    }
  }

  function openNoteAt(idx) {
    const item = items[idx];
    if (!item?.path) return;
    navigate("notes");
    window.__obsidianMcpLegacy?.readNote?.(item.path)?.catch?.((e) => toast(e.message, "error"));
  }

  searchBtn?.addEventListener("click", () => runSearch(queryInput.value));
  queryInput.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (queryInput.value.trim().length >= 2 || !queryInput.value.trim()) {
        runSearch(queryInput.value);
      }
    }, 200);
  });

  queryInput.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" && items.length) {
      e.preventDefault();
      activeIdx = (activeIdx + 1) % items.length;
      syncSelection();
    } else if (e.key === "ArrowUp" && items.length) {
      e.preventDefault();
      activeIdx = (activeIdx - 1 + items.length) % items.length;
      syncSelection();
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (items.length) openNoteAt(activeIdx);
      else runSearch(queryInput.value);
    }
  });

  resultsEl.addEventListener("click", (e) => {
    const el = e.target.closest("[data-idx]");
    if (el) openNoteAt(Number(el.dataset.idx));
  });
  resultsEl.addEventListener("keydown", (e) => {
    const el = e.target.closest("[data-idx]");
    if (el && (e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      openNoteAt(Number(el.dataset.idx));
    }
  });

  onRoute("search", () => {
    queryInput.focus();
  });
}
