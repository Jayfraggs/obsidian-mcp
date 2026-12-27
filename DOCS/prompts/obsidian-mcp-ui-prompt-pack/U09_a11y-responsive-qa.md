# U09 — Accessibility, responsive layout, and QA pass
Branch `ui/polish-a11y` · Needs: all U-prompts · Risk: low

## Goal
Make the finished UI genuinely usable by everyone on any screen, and prove it.

## Work items
1. **WCAG 2.1 AA audit** of every view in both themes: contrast (text, icons, focus rings, badges, disabled
   states), labels for every control, heading order, landmarks (`header`, `nav`, `main`), skip link, visible
   focus, keyboard operation of all dialogs/menus/palette, `aria-live` for toasts and the activity feed,
   status never conveyed by colour alone. Fix findings; list anything deferred with a reason.
2. **Responsive:** sidebar becomes an off-canvas drawer below ~900 px; top bar condenses (icons +
   overflow); tables/lists reflow or scroll inside their own container; 390 px width must have no horizontal
   page scroll and ≥44 px touch targets.
3. **Motion:** honour `prefers-reduced-motion` everywhere; no motion needed to understand state.
4. **State catalogue:** screenshot or list every loading/empty/error/success state per view and confirm each exists.
5. **Microcopy pass:** plain language, consistent verbs, no jargon in primary actions, errors say what to do next.
6. **Performance:** no layout shift on load; views initialise lazily; report total static payload size and
   request count for first load.
7. **Docs:** finish `DOCS/features/web-ui.md` (architecture, tokens, adding a view/tool, theming, shortcuts,
   accessibility notes), update README screenshots/section and `DOCS/AICONTEXT.md`. If screenshots are
   generated (Playwright), store them under `DOCS/images/` and state how to regenerate them.
8. Confirm the icon appears correctly everywhere (logo, favicon, wizard unchanged) and no CDN request is made
   (check the network log in the PR).

## Evidence required in the PR
Audit table (issue, severity, status), before/after contrast numbers for tokens, mobile and desktop
screenshots if possible, and the tooling used (state clearly what was manual vs automated). Don't claim
"WCAG compliant" — say what was tested.

Follow the Finish protocol in the main pack's `00_CONTEXT.md`.
