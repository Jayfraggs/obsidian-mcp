# Concept design tokens (light theme, from the concept canvas)

These are starting values. The accent is a placeholder to be reconciled with the real icon (U01).
Dark-theme values were NOT designed in the concept — derive them and verify contrast.

| Token | Value | Use |
|---|---|---|
| ground | #f7f6fb | app background |
| surface | #ffffff | cards, top bar |
| ink | #17151f | text, sidebar background |
| muted | #6b6880 | secondary text (5.4:1 on white) |
| border / border-strong | #e4e1ee / #d6d2e6 | card edges / controls |
| accent (placeholder) | #6d5bd0 | primary buttons, selection (white text 5.2:1) |
| accent-soft / accent-ink | #ece9fb / #4a3bb0 | chips, selected card tint |
| sidebar-text / -muted / -active | #c9c5dc / #9a96b3 / #2b2745 | nav |
| success soft / ink | #e3f4ea / #14623a | badges; dot #1a7f4b |
| warn soft / ink | #fdf0d9 / #7a4504 | badges; dot #a15c07 |
| danger soft / ink | #fde8e6 / #9c1c12 | blocked / destructive |
| code chip bg / ink | #f1effa / #3b2f94 | tool names (monospace) |

Radii: 8 controls, 12 cards, 99 pills. Layout: sidebar 232px, top bar 60px, page padding 28px, gap 20px,
card padding 18px. Type: 14px base; h1 22/700; h2 15/700; small 12; tool names in `ui-monospace` 12px.
Icons: 16px, 1.6px stroke, round caps, inline SVG sprite (no emoji).
