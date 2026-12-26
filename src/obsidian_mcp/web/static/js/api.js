/* Single network seam for the Obsidian MCP Web UI.
 * Extracts `#token=` from the URL fragment into sessionStorage (the fragment is
 * never sent in HTTP requests) and attaches `Authorization: Bearer <token>` on
 * every `/api/*` request. Never call `fetch()` directly outside this module.
 */

const TOKEN_KEY = "obsidian_mcp_token";

export function captureFragmentToken() {
  const hash = window.location.hash || "";
  if (!hash || !hash.includes("token=")) return;
  // Support both `#token=...` and `#/route?token=...`
  const raw = hash.slice(1);
  if (raw.startsWith("/")) {
    const [route, qs] = raw.split("?");
    if (!qs) return;
    const params = new URLSearchParams(qs);
    const tok = params.get("token");
    if (!tok) return;
    try { sessionStorage.setItem(TOKEN_KEY, tok); } catch { /* ignore */ }
    params.delete("token");
    const rest = params.toString();
    const clean = `${window.location.pathname}${window.location.search}#${route}${rest ? `?${rest}` : ""}`;
    window.history.replaceState(null, "", clean);
    return;
  }
  const params = new URLSearchParams(raw);
  const tok = params.get("token");
  if (!tok) return;
  try { sessionStorage.setItem(TOKEN_KEY, tok); } catch { /* ignore */ }
  params.delete("token");
  const rest = params.toString();
  const clean = `${window.location.pathname}${window.location.search}${rest ? `#${rest}` : ""}`;
  window.history.replaceState(null, "", clean);
}

export function getAuthToken() {
  try {
    return sessionStorage.getItem(TOKEN_KEY) || "";
  } catch {
    return "";
  }
}

export function setAuthToken(token) {
  try {
    if (token) sessionStorage.setItem(TOKEN_KEY, token.trim());
    else sessionStorage.removeItem(TOKEN_KEY);
  } catch { /* ignore */ }
}

const _authListeners = new Set();
export function onAuthRequired(fn) {
  _authListeners.add(fn);
  return () => _authListeners.delete(fn);
}

export async function api(url, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  if (opts.body !== undefined && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const token = getAuthToken();
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  const res = await fetch(url, { ...opts, headers });
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (res.status === 401) {
    const msg = "Authentication required — open the tokenized URL printed by obsidian-mcp-web (/#token=…).";
    _authListeners.forEach((fn) => fn(msg));
    const err = new Error(msg);
    err.status = 401;
    throw err;
  }
  if (!res.ok) {
    const msg = data?.detail?.message || (typeof data?.detail === "string" ? data.detail : null) || `Request failed (${res.status})`;
    const err = new Error(msg);
    err.status = res.status;
    err.code = data?.detail?.code || null;
    err.detail = data?.detail || null;
    throw err;
  }
  return data;
}

export const GET = (url, opts) => api(url, opts);
export const POST = (url, body, opts = {}) => api(url, { ...opts, method: "POST", body: JSON.stringify(body ?? {}) });
export const PUT = (url, body, opts = {}) => api(url, { ...opts, method: "PUT", body: JSON.stringify(body ?? {}) });
export const DEL = (url, opts = {}) => api(url, { ...opts, method: "DELETE" });

captureFragmentToken();
