/* Shared UI helpers: toast, escaping, accessible confirm dialog, theme toggle, Obsidian URI. */

const THEME_KEY = "obsidian_mcp_theme";
const RECENT_KEY = "obsidian_mcp_recent";

let _toastTimer = null;

export function toast(msg, type = "info", ms = 3600) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = msg;
  el.className = `show ${type}`;
  clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => el.classList.remove("show"), ms);
}

export function safe(fn) {
  return (...args) =>
    Promise.resolve()
      .then(() => fn(...args))
      .catch((err) => {
        if (err?.name === "AbortError") return;
        toast(err?.message || "Unexpected error", "error");
      });
}

export function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function icon(id, cls = "") {
  return `<svg class="svg-icon ${cls}" aria-hidden="true"><use href="#ic-${escapeHtml(id)}"></use></svg>`;
}

export function openInObsidianUrl(vaultName, filePath) {
  const v = encodeURIComponent(vaultName || "");
  const f = encodeURIComponent((filePath || "").replace(/\.md$/i, ""));
  return `obsidian://open?vault=${v}&file=${f}`;
}

export function formatRelativeTime(tsSecondsOrIso) {
  if (!tsSecondsOrIso) return "Never";
  const ms =
    typeof tsSecondsOrIso === "number"
      ? tsSecondsOrIso > 1e12 ? tsSecondsOrIso : tsSecondsOrIso * 1000
      : Date.parse(tsSecondsOrIso);
  if (Number.isNaN(ms)) return "Unknown";
  const diff = Math.max(0, Math.floor((Date.now() - ms) / 1000));
  if (diff < 10) return "just now";
  if (diff < 60) return `${diff}s ago`;
  if (diff < 3600) return `${Math.floor(diff / 60)} min ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  return `${Math.floor(diff / 86400)}d ago`;
}

export function formatClockTime(tsSecondsOrIso) {
  if (!tsSecondsOrIso) return "";
  const ms =
    typeof tsSecondsOrIso === "number"
      ? tsSecondsOrIso > 1e12 ? tsSecondsOrIso : tsSecondsOrIso * 1000
      : Date.parse(tsSecondsOrIso);
  if (Number.isNaN(ms)) return "";
  return new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

/* ── Theme persistence (light | dark | system) ─────────────────────── */
export function getSavedTheme() {
  try {
    const val = localStorage.getItem(THEME_KEY);
    return val === "light" || val === "dark" || val === "system" ? val : "system";
  } catch {
    return "system";
  }
}

export function applyTheme(mode) {
  const normalized = mode === "light" || mode === "dark" ? mode : "system";
  if (normalized === "system") {
    document.documentElement.removeAttribute("data-theme");
  } else {
    document.documentElement.setAttribute("data-theme", normalized);
  }
  try {
    localStorage.setItem(THEME_KEY, normalized);
  } catch { /* ignore */ }
  const btn = document.getElementById("theme-toggle");
  if (btn) {
    const iconId = normalized === "dark" ? "moon" : normalized === "light" ? "sun" : "monitor";
    btn.innerHTML = icon(iconId);
    btn.title = `Theme: ${normalized} (click to switch)`;
    btn.setAttribute("aria-label", `Theme: ${normalized}. Activate to switch theme.`);
  }
  return normalized;
}

export function cycleTheme(current) {
  const order = ["system", "light", "dark"];
  const next = order[(order.indexOf(current) + 1) % order.length];
  return applyTheme(next);
}

/* ── Recent items (command palette + nav) ──────────────────────────── */
export function recordRecent(item) {
  try {
    const list = getRecents().filter((r) => !(r.kind === item.kind && r.id === item.id));
    list.unshift({ ...item, ts: Date.now() });
    localStorage.setItem(RECENT_KEY, JSON.stringify(list.slice(0, 12)));
  } catch { /* ignore */ }
}

export function getRecents() {
  try {
    const raw = localStorage.getItem(RECENT_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

/* ── Accessible confirmation dialog ────────────────────────────────── */
export function confirmDialog({
  title = "Confirm action",
  body = "",
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  danger = false,
} = {}) {
  return new Promise((resolve) => {
    const opener = document.activeElement;
    const backdrop = document.createElement("div");
    backdrop.className = "dialog-backdrop";
    backdrop.innerHTML = `
      <div class="dialog-box" role="alertdialog" aria-modal="true" aria-labelledby="dlg-title" aria-describedby="dlg-desc">
        <div class="dialog-head">
          <h2 id="dlg-title">${escapeHtml(title)}</h2>
          <button type="button" class="icon-btn" data-cancel aria-label="Close dialog">${icon("x")}</button>
        </div>
        <div class="dialog-body" id="dlg-desc">${body}</div>
        <div class="dialog-foot">
          <button type="button" data-cancel>${escapeHtml(cancelLabel)}</button>
          <button type="button" class="${danger ? "btn-danger" : "btn-primary"}" data-ok>${escapeHtml(confirmLabel)}</button>
        </div>
      </div>
    `;

    function cleanup(result) {
      document.removeEventListener("keydown", onKey);
      backdrop.remove();
      if (opener && typeof opener.focus === "function") opener.focus();
      resolve(result);
    }

    function onKey(e) {
      if (e.key === "Escape") {
        e.preventDefault();
        cleanup(false);
      } else if (e.key === "Tab") {
        const focusables = [...backdrop.querySelectorAll("button")];
        if (!focusables.length) return;
        const idx = focusables.indexOf(document.activeElement);
        if (e.shiftKey && idx <= 0) {
          e.preventDefault();
          focusables[focusables.length - 1].focus();
        } else if (!e.shiftKey && idx === focusables.length - 1) {
          e.preventDefault();
          focusables[0].focus();
        }
      }
    }

    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop || e.target.closest("[data-cancel]")) cleanup(false);
      else if (e.target.closest("[data-ok]")) cleanup(true);
    });
    document.addEventListener("keydown", onKey);
    document.body.appendChild(backdrop);
    backdrop.querySelector("[data-ok]")?.focus();
  });
}

export async function copyToClipboard(text, label = "Copied to clipboard.") {
  try {
    await navigator.clipboard.writeText(text);
    toast(label, "success");
  } catch {
    toast("Could not copy automatically — copy manually.", "error");
  }
}
