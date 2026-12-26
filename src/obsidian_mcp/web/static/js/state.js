/* Shared reactive client state for Obsidian MCP Web UI. */

const _listeners = new Set();

export const state = {
  profile: "safe_write",
  blockedActions: [],
  allowedActions: [],
  vaults: [],
  multi: false,
  activeVault: "default",
  status: null,
  adapterVault: null,
  adapterKeySet: false,
  currentView: "overview",
  currentParam: "",
  theme: "system",
  permissionsMatrix: null,
};

export function updateState(patch) {
  Object.assign(state, patch);
  _listeners.forEach((fn) => fn(state, patch));
}

export function subscribe(fn) {
  _listeners.add(fn);
  return () => _listeners.delete(fn);
}
