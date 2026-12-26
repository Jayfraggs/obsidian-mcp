/* Upgraded Notes view (U08) — folder tree, preview/edit, expected_version 409 conflict guard, Ctrl+S, breadcrumbs, Open in Obsidian. */

import { GET, PUT } from "../api.js";
import { onRoute } from "../router.js";
import { state } from "../state.js";
import { confirmDialog, escapeHtml, icon, openInObsidianUrl, recordRecent, toast } from "../ui.js";

function renderSimpleMarkdown(md) {
  const lines = escapeHtml(md || "").split("\n");
  return lines
    .map((ln) => {
      if (/^###\s+/.test(ln)) return `<h3>${ln.replace(/^###\s+/, "")}</h3>`;
      if (/^##\s+/.test(ln)) return `<h2>${ln.replace(/^##\s+/, "")}</h2>`;
      if (/^#\s+/.test(ln)) return `<h1>${ln.replace(/^#\s+/, "")}</h1>`;
      if (/^-\s+/.test(ln)) return `<div style="padding-left:14px">• ${ln.slice(2)}</div>`;
      if (!ln.trim()) return `<div style="height:8px"></div>`;
      return `<p style="margin:4px 0">${ln.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/`([^`]+)`/g, '<span class="code-chip">$1</span>')}</p>`;
    })
    .join("");
}

function groupByFolder(paths) {
  const map = new Map();
  for (const p of paths) {
    const idx = p.lastIndexOf("/");
    const folder = idx === -1 ? "(root)" : p.slice(0, idx);
    if (!map.has(folder)) map.set(folder, []);
    map.get(folder).push(p);
  }
  return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]));
}

export function initNotesView() {
  const section = document.getElementById("view-notes");
  if (!section) return;

  let allNotes = [];
  let filterText = "";
  let currentPath = "";
  let expectedVersion = null;
  let savedContent = "";
  let mode = "edit"; // "edit" | "preview"

  const listEl = document.getElementById("notes-list");
  const pathInput = document.getElementById("note-path");
  const contentInput = document.getElementById("note-content");
  const saveBtn = document.getElementById("save-note");
  const clearBtn = document.getElementById("clear-note");
  const refreshBtn = document.getElementById("refresh-notes");
  const filterInput = document.getElementById("notes-filter");
  const breadcrumbEl = document.getElementById("note-breadcrumbs");
  const openObsLink = document.getElementById("note-open-obsidian");
  const previewEl = document.getElementById("note-preview");
  const modeEditBtn = document.getElementById("note-mode-edit");
  const modePreviewBtn = document.getElementById("note-mode-preview");
  const dirtyBadge = document.getElementById("note-dirty-badge");

  function isDirty() {
    if (!contentInput) return false;
    return contentInput.value !== savedContent && (currentPath || contentInput.value.length > 0);
  }

  function syncMeta() {
    const dirty = isDirty();
    if (dirtyBadge) dirtyBadge.hidden = !dirty;
    if (breadcrumbEl) {
      const val = (pathInput?.value || "").trim();
      breadcrumbEl.innerHTML = val
        ? val.split("/").map((seg) => `<span class="code-chip">${escapeHtml(seg)}</span>`).join(' <span class="hint">/</span> ')
        : `<span class="hint">New note (unsaved)</span>`;
    }
    if (openObsLink) {
      const val = (pathInput?.value || "").trim();
      if (val) {
        openObsLink.href = openInObsidianUrl(state.activeVault || state.status?.vault || "", val);
        openObsLink.hidden = false;
      } else {
        openObsLink.hidden = true;
      }
    }
    if (saveBtn) {
      saveBtn.disabled = (state.blockedActions || []).includes("update_note");
    }
  }

  function setMode(next) {
    mode = next;
    const isPrev = mode === "preview";
    if (contentInput) contentInput.hidden = isPrev;
    if (previewEl) {
      previewEl.hidden = !isPrev;
      if (isPrev) previewEl.innerHTML = renderSimpleMarkdown(contentInput?.value || "");
    }
    modeEditBtn?.classList.toggle("active", !isPrev);
    modePreviewBtn?.classList.toggle("active", isPrev);
  }

  function renderList() {
    if (!listEl) return;
    const q = filterText.trim().toLowerCase();
    const filtered = allNotes.filter((p) => p.endsWith(".md") && (!q || p.toLowerCase().includes(q)));
    if (!filtered.length) {
      listEl.innerHTML = `<li style="padding:12px;color:var(--muted);font-size:12px">${allNotes.length ? "No notes match filter." : "No notes found. Enter a path and click Save to create your first note."}</li>`;
      return;
    }
    const groups = groupByFolder(filtered);
    listEl.innerHTML = groups
      .map(([folder, files]) => {
        const header = `<li class="palette-group-label" style="padding:8px 8px 2px">${escapeHtml(folder)} (${files.length})</li>`;
        const rows = files
          .map((p) => {
            const name = p.split("/").pop();
            const active = p === currentPath;
            return `<li><button type="button" data-note="${escapeHtml(p)}" title="${escapeHtml(p)}" style="${active ? "background:var(--accent-soft);color:var(--accent-ink);font-weight:600" : ""}">${escapeHtml(name)}</button></li>`;
          })
          .join("");
        return header + rows;
      })
      .join("");
  }

  async function loadNotes() {
    try {
      allNotes = await GET("/api/notes");
      renderList();
    } catch (err) {
      if (listEl) listEl.innerHTML = `<li style="padding:12px;color:var(--danger-ink);font-size:12px">${escapeHtml(err.message)}</li>`;
    }
  }

  async function guardUnsaved() {
    if (!isDirty()) return true;
    return confirmDialog({
      title: "Discard unsaved changes?",
      body: `You have unsaved edits${currentPath ? ` in ${currentPath}` : ""}. Continue and discard them?`,
      confirmLabel: "Discard changes",
      danger: true,
    });
  }

  async function readNote(path, { force = false } = {}) {
    if (!force && path !== currentPath && !(await guardUnsaved())) return;
    try {
      const note = await GET(`/api/notes/${encodeURIComponent(path)}`);
      currentPath = note.path;
      expectedVersion = note.version || null;
      savedContent = note.content ?? "";
      if (pathInput) pathInput.value = note.path;
      if (contentInput) contentInput.value = savedContent;
      recordRecent({ kind: "note", id: note.path, label: note.path.split("/").pop() || note.path });
      setMode("edit");
      syncMeta();
      renderList();
    } catch (err) {
      toast(err.message || `Failed to read ${path}`, "error");
    }
  }

  async function saveNote({ ignoreVersion = false } = {}) {
    const targetPath = (pathInput?.value || "").trim();
    const content = contentInput?.value ?? "";
    if (!targetPath) {
      toast("Enter a note path.", "error");
      pathInput?.focus();
      return;
    }
    const payload = { content };
    if (!ignoreVersion && expectedVersion && targetPath === currentPath) {
      payload.expected_version = expectedVersion;
    }
    try {
      const res = await PUT(`/api/notes/${encodeURIComponent(targetPath)}`, payload);
      currentPath = res?.path || targetPath;
      expectedVersion = res?.version || null;
      savedContent = content;
      toast("Note saved.", "success", 2000);
      syncMeta();
      await loadNotes();
    } catch (err) {
      if (err?.status === 409) {
        const overwrite = await confirmDialog({
          title: "Note changed on disk",
          body: `"${targetPath}" was modified outside this editor since you opened it. Click "Overwrite" to save your version anyway, or "Reload latest" (Cancel) to load the disk version.`,
          confirmLabel: "Overwrite",
          cancelLabel: "Reload latest",
          danger: true,
        });
        if (overwrite) {
          await saveNote({ ignoreVersion: true });
        } else {
          await readNote(targetPath, { force: true });
        }
        return;
      }
      toast(err.message || "Failed to save note.", "error");
    }
  }

  refreshBtn?.addEventListener("click", loadNotes);
  filterInput?.addEventListener("input", (e) => {
    filterText = e.target.value;
    renderList();
  });
  listEl?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-note]");
    if (btn) readNote(btn.dataset.note);
  });
  saveBtn?.addEventListener("click", () => saveNote());
  clearBtn?.addEventListener("click", async () => {
    if (!(await guardUnsaved())) return;
    currentPath = "";
    expectedVersion = null;
    savedContent = "";
    if (pathInput) pathInput.value = "";
    if (contentInput) contentInput.value = "";
    syncMeta();
    renderList();
  });
  pathInput?.addEventListener("input", syncMeta);
  contentInput?.addEventListener("input", syncMeta);
  modeEditBtn?.addEventListener("click", () => setMode("edit"));
  modePreviewBtn?.addEventListener("click", () => setMode("preview"));

  // Ctrl/Cmd+S inside the Notes view
  section.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      saveNote();
    }
  });

  // Expose compatible hooks used by Review Links, Search, Graph, Command Palette
  window.__obsidianMcpLegacy = {
    ...(window.__obsidianMcpLegacy || {}),
    loadNotes,
    readNote,
  };

  onRoute("notes", () => {
    syncMeta();
    if (!allNotes.length) loadNotes();
  });
}
