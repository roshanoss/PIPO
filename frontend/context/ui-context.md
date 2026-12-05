# UI Context

## Theme

The default analyst workspace uses navy text on white surfaces with a pale blue-grey page and teal navigation. Use the semantic palette in `app/globals.css` for exact colors and elevation. Estimated ranges are indigo, filed ranges teal, and the IPO reveal amber. Keep text labels, shapes and hatching so meaning survives a monochrome printout.

Domain rules:

- Verified number: plain `text-ink`; on hover, a thin `brand` underline (it is clickable).
- Unverified / needs review: `warning` dot + `warning-bg` cell; listed in the review queue.
- Tie-out failure: `error` text + `error-bg` row + "Tie-out" badge.
- Changed between versions: old value struck through in `ink-faint`, new value in `ink`, "Changed" badge.
- Source highlight in the drawer: `info-bg` background with a 2px `brand` left bar.
- Estimated ranges (peer-implied valuation) use a diagonal hatch over `chart-1`; filed ranges are solid `chart-2`; the actual IPO price is a dashed `chart-actual` line.
- Status is never shown by color alone; always add a text label or icon (`StatusBadge`: icon + label; needs review / rejected also get their `-bg` tint).
- `ink-faint` is for disabled text and chart axis labels only; it fails AA as readable text on `surface`. Secondary readable text uses `ink-muted` or lighter.

## Typography

| Role | Font | Variable |
| --- | --- | --- |
| Page titles (display) | Newsreader (serif) | `--font-display` |
| UI text | Inter | `--font-sans` |
| Filing references / IDs / passages | JetBrains Mono | `--font-mono` |

- Serif only for page titles; never for numbers, tables or controls.
- All numbers use tabular figures, regular or medium weight, right-aligned in tables.
- Scale (px / line-height): 12/16 caption · 14/20 table and labels · 15/22 body · 18/26 section title · 32/38 hero number · 40/48 page title.
- Formats: `$1.24B`, `$312.5M`, `18.4%`, `4.2x`, `$34.00` per share, minus sign for negatives.

## Border Radius

| Context | Class |
| --- | --- |
| Badges, small markers | `rounded` (4px) |
| Inputs, buttons, rows | `rounded-lg` (8px) |
| Cards, peer cards, KPI cards | `rounded-xl` (12px) |
| Main surface, drawer | `rounded-2xl` (16px) |
| Pills, chips, avatars | `rounded-full` |

## Component Library

shadcn/ui primitives restyled with these tokens (never default styling); framer-motion for all motion; hand-built SVG for the football field; libraries.dev for two accents. No 3D.

Motion rules:

- Default transitions 150–250ms ease-out. Staggered reveals 40–60ms per item.
- Football field: bars grow from the median outward on first load; the actual IPO price line drops in from above on reveal.
- Source drawer: slides in from the right in 200ms; the quote highlight fades in after the text renders.
- Agent working: libraries.dev orb on the active stage in the progress feed.
- Export unlock: libraries.dev border beam around the Export button when the queue reaches zero.
- Reveal: bell icon swings with a short chime (sound plays only after a user click, per browser autoplay rules).
- Respect `prefers-reduced-motion`: replace motion with instant state changes.

## Layout Patterns

Unit 13 updates the run shell to a compact company header and text navigation. Review separates open evidence rows from export readiness. The two columns stack when opening a drawer leaves insufficient space. Keep icons for status, external links and actions.

- App shell: full viewport on `page`; a 56px app bar (serif "PIPO" wordmark + "IPO valuation agent" left, data-source indicator right), then the `surface` area with 32px side/bottom padding; min width 1280px (laptop screen share). Hide the Next.js dev badge (`devIndicators: false`).
- Run header: run id in mono caption, serif company title, a meta row (CIK, As of, Filings) left; mode pill (outline, icon) and stage pill (`bg-subtle`, pulsing `brand` dot) right.
- Screens (team plan): Setup · Progress feed · Peer review · Valuation (hero) · Changes · Review queue · Reveal. After Setup, the last five are underline tabs synced to the URL; Reveal is a moment on the Valuation screen, not its own page.
- Source drawer: right side, 480px, `elevated`, `rounded-2xl`, always reachable from any number on any screen.
- Peer review: grid of peer cards (3 per row), each with reason, citations and Approve / Reject.
- Valuation: football field as the hero, full width, with a small legend and the method label above it.
- Changes: full-width table, no vertical lines, 44px rows.
- Review: a divided list of open items, resolved history below, and export readiness in a separate column when space permits.

## Icons

Lucide React. Outline icons, 1.5px stroke. `h-4 w-4` in tables and tabs, `h-5 w-5` in buttons. Bell icon reserved for the reveal.
