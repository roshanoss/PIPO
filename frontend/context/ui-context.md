# UI Context

## Theme

Dark only. Hackathon edition: a dark, cinematic finance console built to impress in a 90-second demo, while staying restrained and readable. Deep near-black layered surfaces, cool grey text, one luminous accent, and glow used only to mark meaning (agent working, verified, flagged, revealed). Numbers stay crisp and calm; the drama lives in motion. Trust is visible: every number is clickable and opens its highlighted source.

A light, Rogo-style version exists outside this repo for after the hackathon. Do not use it now.

Avoid: neon overload, more than one accent hue, glow on body text, gradients behind tables, animation that delays reading a number, 3D (out of scope per the team plan).

## Colors

All components must use these tokens — no hardcoded hex values, no Tailwind palette colors.

| Role | CSS Variable | Value |
| --- | --- | --- |
| Page background | `--bg-base` | `#090B0E` |
| Main surface | `--bg-surface` | `#0F1216` |
| Card / drawer / popover | `--bg-elevated` | `#151920` |
| Inactive pill, table header, nested area | `--bg-muted` | `#1C2129` |
| Hovered row | `--bg-hover` | `#1A1F27` |
| Selected row | `--bg-selected` | `#212835` |
| Primary text (titles, numbers) | `--text-primary` | `#ECEFF3` |
| Secondary text | `--text-secondary` | `#C3C9D2` |
| Muted text (labels, headers) | `--text-muted` | `#8A93A1` |
| Faint text (disabled, axis labels) | `--text-faint` | `#5A6270` |
| Primary accent (buttons, focus, active tab, links) | `--accent-primary` | `#7CC4FF` |
| Text on primary accent | `--accent-on-primary` | `#06121F` |
| Accent glow (agent working, highlights) | `--accent-glow` | `rgba(124,196,255,0.35)` |
| Border (cards, inputs) | `--border-default` | `#262C36` |
| Separator (table rows, dividers) | `--border-subtle` | `#1D222A` |
| Focus ring | `--border-focus` | `#7CC4FF` |
| Verified / approved | `--state-success` | `#5FD39A` |
| Verified background | `--state-success-bg` | `rgba(95,211,154,0.12)` |
| Needs review / warning | `--state-warning` | `#F2B65A` |
| Warning background | `--state-warning-bg` | `rgba(242,182,90,0.12)` |
| Tie-out fail / rejected / error | `--state-error` | `#FF7A7A` |
| Error background | `--state-error-bg` | `rgba(255,122,122,0.12)` |
| Source highlight background | `--state-info-bg` | `rgba(124,196,255,0.16)` |
| Positive delta | `--data-positive` | `#5FD39A` |
| Negative delta | `--data-negative` | `#FF7A7A` |
| Chart: peer-implied range | `--chart-1` | `#7CC4FF` |
| Chart: filed price range (S-1/A) | `--chart-2` | `#B79CFF` |
| Chart: secondary series | `--chart-3` | `#6FD3C4` |
| Chart: actual IPO price line | `--chart-actual` | `#F5D76E` |
| Chart gridline | `--chart-grid` | `#20262F` |

Tailwind utility names (defined in `app/globals.css` via `@theme inline`): `page`, `surface`, `elevated`, `subtle`, `hover`, `selected`, `ink`, `ink-secondary`, `ink-muted`, `ink-faint`, `brand`, `on-brand`, `line`, `line-subtle`, `focus`, `success`/`success-bg`, `warning`/`warning-bg`, `error`/`error-bg`, `info-bg`, `positive`, `negative`, `chart-1`…`chart-3`, `chart-actual`, `chart-grid`. Glow is a shadow token: `shadow-glow` = `0 0 24px var(--accent-glow)`. Surface elevation is `shadow-container` = faint top highlight `inset 0 1px 0 rgba(255,255,255,0.04)` plus a deep soft drop (`0 1px 2px rgba(0,0,0,0.4), 0 24px 48px -16px rgba(0,0,0,0.55)`).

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

- App shell: full viewport on `page`; a 56px app bar (serif "PIPO" wordmark + "IPO valuation agent" left, data-source indicator right), then the `surface` area with 32px side/bottom padding; min width 1280px (laptop screen share). Hide the Next.js dev badge (`devIndicators: false`).
- Run header: run id in mono caption, serif company title, a meta row (CIK, As of, Filings) left; mode pill (outline, icon) and stage pill (`bg-subtle`, pulsing `brand` dot) right.
- Screens (team plan): Setup · Progress feed · Peer review · Valuation (hero) · Changes · Review queue · Reveal. After Setup, the last five are underline tabs synced to the URL; Reveal is a moment on the Valuation screen, not its own page.
- Source drawer: right side, 480px, `elevated`, `rounded-2xl`, always reachable from any number on any screen.
- Peer review: grid of peer cards (3 per row), each with reason, citations and Approve / Reject.
- Valuation: football field as the hero, full width, with a small legend and the method label above it.
- Changes: full-width table, no vertical lines, 44px rows.
- Review: list of items with an open-count badge; Export button fixed at the bottom right.

## Icons

Lucide React. Outline icons, 1.5px stroke. `h-4 w-4` in tables and tabs, `h-5 w-5` in buttons. Bell icon reserved for the reveal.
