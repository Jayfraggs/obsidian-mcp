# U04 — Vault manager
Branch `ui/vault-manager` · Needs: U01, main prompt 10 · Risk: HIGH (config persistence, secrets)

## Goal
Manage multiple vaults in the UI, each with its own connection and REST API key.

## Verified facts (re-verify)
- Existing: `GET /api/vaults`, `PUT /api/vaults/active`; adapter settings endpoints act on the active adapter.
- No add/edit/delete vault routes found. Tk wizard has multi-vault support (`test_setup_wizard_vaults.py`).
- Product requirement: each Obsidian vault has its own REST API key; this must be reflected in the web UI
  and the setup wizard.

## Step 0 (read-only)
1. Read `vault/registry.py`, `config.py`, and how the wizard persists vaults/keys (file, format, location,
   permissions). The web UI must use the same store and format — no second source of truth.
2. How does `PUT /api/vaults/active` currently take effect in the running MCP server process? Does the MCP
   server see the change without restart? Report honestly; design the UI copy around the real behaviour.

## Work items
1. Backend: `POST /api/vaults`, `PUT /api/vaults/{id}`, `DELETE /api/vaults/{id}` (unregisters only — never
   deletes files; refuse to remove the last vault; handle removing the active one), `POST /api/vaults/{id}/test`.
2. Validation: path exists, is a directory, readable; no duplicates or nesting of existing vaults; unique
   names; REST mode requires host/port/key and tests reachability; clear, specific error messages.
3. Secrets: write-only. Responses carry `{key_set: true, hint: "••••a3f9"}`; updates accept a new key or none
   (keep existing). Never log keys. Store with the same protection the wizard uses; report what that is.
4. UI per concept: vault list (name, active badge, path in monospace, adapter chip, note count, index status),
   an edit panel (name, folder path, connection Filesystem/REST/Auto, key replace, test connection, save),
   add-vault flow, dashed add card, switch/edit/remove with confirmation. Folder paths are typed (the browser
   cannot open server-side folder pickers); validate live.
5. Top-bar vault switcher reflects changes immediately.
6. Wizard parity audit: list any field the web UI exposes that the Tk wizard lacks or vice versa. Fix only
   trivial gaps; report the rest as follow-ups.
7. If the HTTP transport (main prompt 12) is not merged, say in docs that switching the active vault applies
   to the stdio server as determined in Step 0.

## Tests
CRUD via `TestClient`; persistence in the shared store; key masking everywhere; refuse unsafe operations;
Windows-style paths; removing the active vault; REST test with a mocked server; wizard store compatibility.

## Acceptance
A vault added in the web UI appears in the wizard store and vice versa; keys never leave the server; docs updated.

Follow the Finish protocol in the main pack's `00_CONTEXT.md`.
