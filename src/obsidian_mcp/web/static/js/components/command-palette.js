/* Accessible Command Palette (Ctrl/Cmd+K) & Keyboard Shortcuts Help (?) (U06). */

import { GET, PUT } from "../api.js";
import { VIEW_TITLES, navigate } from "../router.js";
import { state, updateState } from "../state.js";
import { confirmDialog, cycleTheme, escapeHtml, getRecents, icon, toast } from "../ui.js";
import { highlightMatches, rankItems } from "./fuzzy.js";

function isEditableTarget(el) {
  if (!el) return false;
  const tag = (el.tagName || "").toLowerCase();
  if (tag === "input" || tag === "textarea" || tag === "select") return true;
  if (el.isContentEditable) return true;
  if (el.closest?.("[contenteditable='true'], .cm-editor, .CodeMirror")) return true;
  return false;
}

const SHORTCUTS = [
  { keys: "Ctrl / Cmd + K", desc: "Open command palette" },
  { keys: "?", desc: "Show keyboard shortcuts" },
  { keys: "↑ / ↓", desc: "Move selection in palette or search results" },
  { keys: "Enter", desc: "Run selected command or open note" },
  { keys: "Esc", desc: "Close open dialog or command palette" },
  { keys: "Ctrl / Cmd + S", desc: "Save active note (in Notes editor)" },
];

export function initCommandPalette() {
  let backdrop = null;
  let opener = null;
  let searchAbort = null;
  let searchTimer = null;
  let noteResults = [];
  let flatOptions = [];
  let activeIndex = 0;

  function buildStaticGroups() {
    const goTo = Object.entries(VIEW_TITLES).map(([id, label]) => ({
      id: `view:${id}`,
      group: "Go to",
      label,
      sub: `#/${id}`,
      iconId: id === "overview" ? "home" : id === "review-links" ? "link" : id === "permissions" ? "shield" : id === "vaults" ? "database" : id === "activity" ? "activity" : id === "settings" ? "settings" : id === "docs" ? "book" : id === "graph" ? "graph" : id === "search" ? "search" : id === "notes" ? "file" : "plug",
      run: () => navigate(id),
    }));

    const actions = [
      {
        id: "act:theme",
        group: "Actions",
        label: "Toggle theme",
        sub: `Current: ${state.theme || "system"}`,
        iconId: "sun",
        run: () => {
          const next = cycleTheme(state.theme);
          updateState({ theme: next });
          toast(`Theme set to ${next}.`, "info", 1800);
        },
      },
      {
        id: "act:review-links",
        group: "Actions",
        label: "Review unresolved links",
        sub: "Inspect missing wikilinks",
        iconId: "link",
        run: () => navigate("review-links"),
      },
      {
        id: "act:docs",
        group: "Actions",
        label: "Open documentation",
        sub: "Plugin & MCP tool reference",
        iconId: "book",
        run: () => navigate("docs"),
      },
      {
        id: "act:shortcuts",
        group: "Actions",
        label: "Keyboard shortcuts",
        sub: "Press ? anywhere",
        iconId: "info",
        run: () => openHelp(),
      },
    ];

    for (const p of ["read_only", "safe_write", "admin"]) {
      actions.push({
        id: `act:profile:${p}`,
        group: "Actions",
        label: `Set profile: ${p.replace("_", " ")}`,
        sub: "Change permission profile",
        iconId: "shield",
        run: async () => {
          if (p === "admin" && state.profile !== "admin") {
            const ok = await confirmDialog({
              title: "Switch to Admin profile?",
              body: "Admin enables destructive actions (delete, rename, move, bulk replace, and tag renames) for all connected AI clients on this machine for this vault.",
              confirmLabel: "Switch to Admin",
              danger: true,
            });
            if (!ok) return;
          }
          try {
            const summary = await PUT("/api/permissions/profile", { profile: p });
            updateState({
              profile: summary.profile,
              allowedActions: summary.allowed_actions || [],
              blockedActions: summary.blocked_actions || [],
            });
            const sel = document.getElementById("profile");
            if (sel) sel.value = summary.profile;
            window.dispatchEvent(new CustomEvent("obsidian:profile-changed", { detail: { profile: summary.profile } }));
            toast(`Profile set to ${p.replace("_", " ")}.`, "success");
          } catch (err) {
            toast(err.message, "error");
          }
        },
      });
    }

    if (state.multi && Array.isArray(state.vaults)) {
      for (const v of state.vaults) {
        if (!v.active) {
          actions.push({
            id: `act:vault:${v.name}`,
            group: "Actions",
            label: `Switch vault to ${v.name}`,
            sub: v.path || "",
            iconId: "database",
            run: async () => {
              try {
                await PUT("/api/vaults/active", { name: v.name });
                await window.__obsidianMcpLegacy?.loadVaults?.();
                await window.__obsidianMcpLegacy?.loadStatus?.();
                toast(`Switched to vault "${v.name}".`, "success");
              } catch (err) {
                toast(err.message, "error");
              }
            },
          });
        }
      }
    }

    const recents = getRecents().map((r) => ({
      id: `recent:${r.kind}:${r.id}`,
      group: "Recent",
      label: r.label || r.id,
      sub: r.kind === "note" ? r.id : r.hash || "",
      iconId: r.kind === "note" ? "file" : "clock",
      run: () => {
        if (r.kind === "note") {
          navigate("notes");
          window.__obsidianMcpLegacy?.readNote?.(r.id);
        } else {
          navigate(r.id);
        }
      },
    }));

    return { recents, goTo, actions };
  }

  function renderList(query) {
    if (!backdrop) return;
    const listEl = backdrop.querySelector("#palette-listbox");
    const statusEl = backdrop.querySelector("#palette-status");
    const inputEl = backdrop.querySelector("#palette-input");
    if (!listEl || !statusEl || !inputEl) return;

    const { recents, goTo, actions } = buildStaticGroups();
    const groups = [];
    const rHits = rankItems(query, recents, 6);
    if (rHits.length) groups.push({ title: "Recent", hits: rHits });

    const gHits = rankItems(query, goTo, 8);
    if (gHits.length) groups.push({ title: "Go to", hits: gHits });

    if (noteResults.length) {
      groups.push({
        title: "Notes",
        hits: noteResults.slice(0, 8).map((n) => ({
          item: {
            id: `note:${n.path}`,
            group: "Notes",
            label: n.path,
            sub: n.snippet || "",
            iconId: "file",
            run: async () => {
              navigate("notes");
              await window.__obsidianMcpLegacy?.readNote?.(n.path);
            },
          },
          indices: [],
        })),
      });
    }

    const aHits = rankItems(query, actions, 8);
    if (aHits.length) groups.push({ title: "Actions", hits: aHits });

    flatOptions = [];
    let html = "";
    for (const g of groups) {
      html += `<div class="palette-group-label" role="presentation">${escapeHtml(g.title)}</div>`;
      for (const h of g.hits) {
        const idx = flatOptions.length;
        flatOptions.push(h.item);
        const optId = `palette-opt-${idx}`;
        const labelHtml = highlightMatches(h.item.label, h.indices, escapeHtml);
        html += `
          <div id="${optId}" role="option" class="palette-option" data-idx="${idx}" aria-selected="${String(idx === activeIndex)}">
            ${icon(h.item.iconId || "search")}
            <span class="palette-opt-main">
              <span class="palette-opt-label">${labelHtml}</span>
              ${h.item.sub ? `<span class="palette-opt-sub">${escapeHtml(h.item.sub)}</span>` : ""}
            </span>
          </div>`;
      }
    }

    if (!flatOptions.length) {
      html = `<div class="palette-empty">No matching views, notes, or actions.</div>`;
    }

    if (activeIndex >= flatOptions.length) activeIndex = Math.max(0, flatOptions.length - 1);
    listEl.innerHTML = html;
    syncActiveDescendant();
    statusEl.textContent = `${flatOptions.length} result${flatOptions.length === 1 ? "" : "s"} available.`;
  }

  function syncActiveDescendant() {
    if (!backdrop) return;
    const inputEl = backdrop.querySelector("#palette-input");
    backdrop.querySelectorAll(".palette-option").forEach((el) => {
      const active = Number(el.dataset.idx) === activeIndex;
      el.setAttribute("aria-selected", String(active));
      if (active) {
        el.scrollIntoView?.({ block: "nearest" });
        inputEl?.setAttribute("aria-activedescendant", el.id);
      }
    });
    if (!flatOptions.length) inputEl?.removeAttribute("aria-activedescendant");
  }

  function scheduleNoteSearch(query) {
    clearTimeout(searchTimer);
    if (searchAbort) {
      searchAbort.abort();
      searchAbort = null;
    }
    const q = query.trim();
    if (q.length < 2) {
      noteResults = [];
      renderList(query);
      return;
    }
    searchTimer = setTimeout(async () => {
      searchAbort = new AbortController();
      try {
        const res = await GET(`/api/search?q=${encodeURIComponent(q)}&limit=8`, {
          signal: searchAbort.signal,
        });
        const items = Array.isArray(res) ? res : res?.results || [];
        noteResults = items.map((r) => ({
          path: typeof r === "string" ? r : r.path || r.note || "",
          snippet: typeof r === "string" ? "" : r.snippet || r.matches?.[0] || "",
        })).filter((x) => x.path);
        renderList(backdrop?.querySelector("#palette-input")?.value || "");
      } catch (err) {
        if (err?.name !== "AbortError") {
          noteResults = [];
        }
      }
    }, 180);
  }

  function close() {
    clearTimeout(searchTimer);
    searchAbort?.abort();
    searchAbort = null;
    if (backdrop) {
      backdrop.remove();
      backdrop = null;
    }
    if (opener && typeof opener.focus === "function") {
      try { opener.focus(); } catch { /* ignore */ }
    }
    opener = null;
  }

  function runOption(idx) {
    const opt = flatOptions[idx];
    if (!opt) return;
    close();
    opt.run();
  }

  function open() {
    if (backdrop) {
      backdrop.querySelector("#palette-input")?.focus();
      return;
    }
    opener = document.activeElement;
    noteResults = [];
    activeIndex = 0;

    backdrop = document.createElement("div");
    backdrop.className = "dialog-backdrop palette-backdrop";
    backdrop.innerHTML = `
      <div class="dialog-box palette-box" role="dialog" aria-modal="true" aria-label="Command palette">
        <div class="palette-input-wrap">
          ${icon("search")}
          <label for="palette-input" class="sr-only">Search views, notes, and actions</label>
          <input id="palette-input" type="text" role="combobox" aria-expanded="true"
            aria-controls="palette-listbox" aria-autocomplete="list"
            placeholder="Jump to a view, search notes, or run an action…" autocomplete="off" spellcheck="false">
          <button type="button" class="btn-sm" id="palette-close" aria-label="Close command palette">Esc</button>
        </div>
        <div id="palette-listbox" role="listbox" class="palette-listbox" aria-label="Command palette results"></div>
        <div class="palette-footer">
          <span id="palette-status" class="sr-only" aria-live="polite"></span>
          <span>↑/↓ navigate · Enter open · Esc close · ? shortcuts</span>
        </div>
      </div>`;
    document.body.appendChild(backdrop);

    const inputEl = backdrop.querySelector("#palette-input");
    inputEl?.focus();
    renderList("");

    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) close();
      const opt = e.target.closest(".palette-option");
      if (opt) runOption(Number(opt.dataset.idx));
    });
    backdrop.querySelector("#palette-close")?.addEventListener("click", close);

    inputEl?.addEventListener("input", (e) => {
      activeIndex = 0;
      const val = e.target.value;
      renderList(val);
      scheduleNoteSearch(val);
    });

    backdrop.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        close();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        if (flatOptions.length) {
          activeIndex = (activeIndex + 1) % flatOptions.length;
          syncActiveDescendant();
        }
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        if (flatOptions.length) {
          activeIndex = (activeIndex - 1 + flatOptions.length) % flatOptions.length;
          syncActiveDescendant();
        }
      } else if (e.key === "Enter") {
        e.preventDefault();
        runOption(activeIndex);
      } else if (e.key === "Tab") {
        // Simple focus trap between input and close button
        const focusables = [inputEl, backdrop.querySelector("#palette-close")].filter(Boolean);
        if (focusables.length === 2) {
          e.preventDefault();
          const idx = focusables.indexOf(document.activeElement);
          focusables[(idx + 1) % focusables.length].focus();
        }
      }
    });
  }

  function openHelp() {
    const prev = document.activeElement;
    const hb = document.createElement("div");
    hb.className = "dialog-backdrop";
    const rows = SHORTCUTS.map(
      (s) => `<tr><td><span class="code-chip">${escapeHtml(s.keys)}</span></td><td>${escapeHtml(s.desc)}</td></tr>`
    ).join("");
    hb.innerHTML = `
      <div class="dialog-box" role="dialog" aria-modal="true" aria-labelledby="shortcuts-title">
        <div class="dialog-head" style="display:flex;justify-content:space-between;align-items:center">
          <h2 id="shortcuts-title" style="font-size:16px;margin:0">Keyboard shortcuts</h2>
          <button type="button" class="btn-sm" id="shortcuts-close">Close</button>
        </div>
        <div class="dialog-body">
          <table class="data-table"><tbody>${rows}</tbody></table>
        </div>
      </div>`;
    document.body.appendChild(hb);
    const dismiss = () => {
      hb.remove();
      document.removeEventListener("keydown", onKey);
      try { prev?.focus?.(); } catch { /* ignore */ }
    };
    const onKey = (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        dismiss();
      }
    };
    hb.addEventListener("click", (e) => {
      if (e.target === hb) dismiss();
    });
    hb.querySelector("#shortcuts-close")?.addEventListener("click", dismiss);
    hb.querySelector("#shortcuts-close")?.focus();
    document.addEventListener("keydown", onKey);
  }

  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      open();
      return;
    }
    if (e.key === "?" && !e.ctrlKey && !e.metaKey && !e.altKey && !isEditableTarget(e.target) && !backdrop) {
      e.preventDefault();
      openHelp();
    }
  });

  window.__openCommandPalette = open;
  window.__openShortcutsHelp = openHelp;
}
