# U06 — Command palette (Ctrl/Cmd + K)
Branch `ui/command-palette` · Needs: U01 · Risk: low

## Goal
One keyboard-first way to jump anywhere, find notes, run actions.

## Work items
1. Open with Ctrl/Cmd+K and from the top-bar search trigger; close with Esc; restore focus to the opener.
2. Sources, grouped: **Go to** (views), **Notes** (debounced `/api/search`, cancel stale requests), **Actions**
   (switch vault, set profile, toggle theme, review links, open docs), **Recent** (last opened notes/views,
   `localStorage` in try/catch). Only list actions that exist.
3. Matching: small in-house fuzzy matcher (no new dependency); highlight matches; stable ordering; max ~8 per group.
4. Accessible combobox/dialog pattern: `role="dialog"` + labelled input + `role="listbox"`/`option` with
   `aria-activedescendant`, focus trap, announces result counts via `aria-live`, works with screen readers.
5. Keyboard help overlay (`?`). No global handler may break typing in inputs/textareas/CodeMirror-like editors.
6. Respect `prefers-reduced-motion`; works in both themes; mobile: reachable from a visible button.

## Tests
Matcher unit tests (JS test file runnable with plain Node if available, else documented manual cases); smoke
test opening/closing; manual a11y checklist with keyboard-only walkthrough.

## Acceptance
Every nav destination reachable by keyboard in ≤3 keystrokes after Ctrl K; no dependency added.

Follow the Finish protocol in the main pack's `00_CONTEXT.md`.
