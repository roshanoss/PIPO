# UI Context

## Theme

Light only for the hackathon. A calm, editorial finance workspace: warm off-white surfaces, soft large containers, low-contrast chrome, and numbers set in clean sans type. Data is the hero; chrome stays quiet. Trust is visible: every number shows where it came from and how sure the agent is.

Primary reference: Rogo's product UI (principles only, not brand assets). What we take from it:

- Warm off-white page with a slightly brighter, softly bordered main container; large radii and almost no shadow.
- Pill tabs for switching entity views (icon + label; active pill is white with a hairline border, inactive pills are filled light grey).
- Underline tabs for page sections (thin dark indicator under the active tab).
- Tables with no vertical lines, light horizontal separators, generous row height, muted header labels with small icons, and entity names as quiet underlined links.
- Small identity markers before names: letter avatars for people, small square logos for companies, outline icons for objects.
- Tree navigation with thin vertical guide lines; the selected row is a rounded light-grey fill.
- Serif display type for page titles only; sans everywhere else.
- KPI cards: small muted label, larger regular-weight value, light border, no fill color.
- Charts in muted, desaturated colors with dashed gridlines; a diagonal hatch marks projected or estimated ranges.

Secondary references: Backbase Design System (semantic token model, banking-grade contrast) and Adyen platform components (transaction tables, filters, detail panels).

Avoid: default shadcn look, saturated colors, gradients (except the chart fills below), glassmorphism, heavy shadows, bold-weight numbers, more than one accent color, copying Rogo's logo, wordmark or brand color.

## Colors

All components must use these tokens — no hardcoded hex values, no Tailwind palette colors. Values are a first draft to be tuned.

| Role | CSS Variable | Value |
| --- | --- | --- |
| Page background | `--bg-base` | `#F4F3F0` |
| Main container | `--bg-surface` | `#FCFCFA` |
| Card / white pill / active tab | `--bg-elevated` | `#FFFFFF` |
| Inactive pill, table header, nested area | `--bg-muted` | `#EEEDEA` |
| Hovered row | `--bg-hover` | `#F3F2EF` |
| Selected row / tree item | `--bg-selected` | `#ECEBE7` |
| Primary text (titles, body, numbers) | `--text-primary` | `#1C1B19` |
| Secondary text (row text, values) | `--text-secondary` | `#3D3C39` |
| Muted text (labels, headers, captions) | `--text-muted` | `#77756F` |
| Faint text (disabled, axis labels) | `--text-faint` | `#ABA9A3` |
| Primary accent (active tab indicator, primary button, focus) | `--accent-primary` | `#2B3A55` |
| Text on primary accent | `--accent-on-primary` | `#FFFFFF` |
| Link underline | `--accent-link-underline` | `#D6D4CF` |
| Border (containers, cards, inputs) | `--border-default` | `#E4E2DD` |
| Separator (table rows, dividers, tree guides) | `--border-subtle` | `#EAE8E4` |
| Focus ring | `--border-focus` | `#4A5F8A` |
| Error / rejected background | `--state-error-bg` | `#F8E9E6` |
| Error / rejected text | `--state-error` | `#9B3A2E` |
| Success / approved background | `--state-success-bg` | `#E8F0E9` |
| Success / approved text | `--state-success` | `#3D6B4A` |
| Warning / needs approval / low confidence background | `--state-warning-bg` | `#F7EEDB` |
| Warning text | `--state-warning` | `#8A6420` |
| Info / source highlight background | `--state-info-bg` | `#E9EDF4` |
| Info text | `--state-info` | `#2B3A55` |
| Positive delta | `--data-positive` | `#3D6B4A` |
| Negative delta | `--data-negative` | `#9B3A2E` |
| Chart series 1 (mauve) | `--chart-1` | `#9C8796` |
| Chart series 2 (slate blue) | `--chart-2` | `#6E8299` |
| Chart series 3 (sage) | `--chart-3` | `#86A08C` |
| Chart series 4 (light blue) | `--chart-4` | `#A9C0D6` |
| Chart gridline | `--chart-grid` | `#E1DFDA` |

Tailwind utility names for these tokens (defined in `app/globals.css` via `@theme inline`): `page`, `surface`, `elevated`, `subtle`, `hover`, `selected`, `ink`, `ink-secondary`, `ink-muted`, `ink-faint`, `brand`, `on-brand`, `link-underline`, `line`, `line-subtle`, `focus`, `error`/`error-bg`, `success`/`success-bg`, `warning`/`warning-bg`, `info`/`info-bg`, `positive`, `negative`, `chart-1`…`chart-4`, `chart-grid`. Example: `bg-surface text-ink border-line`.

Domain rules:

- Confidence high: no marker. Medium: small dot in `--state-warning`. Low: `--state-warning-bg` cell + dot; the value also appears in the review queue.
- Source highlight: `--state-info-bg` background with a 2px left bar in `--accent-primary`.
- Changed between filing versions: old value struck through in `--text-faint`, new value in `--text-primary`, small "changed" badge.
- Estimated or derived ranges (e.g. the valuation range) use the diagonal hatch pattern; reported values are solid.
- Area charts: series color at the line, fading to transparent toward the baseline; dashed gridlines in `--chart-grid`.
- Status is never shown by color alone; every status also has a text label or icon.

## Typography

| Role | Font | Variable |
| --- | --- | --- |
| Page titles (display) | Newsreader (serif) | `--font-display` |
| UI text | Inter | `--font-sans` |
| Filing references / IDs | JetBrains Mono | `--font-mono` |

- Serif only for page titles (e.g. "Valuation", "Filings"); never for numbers, tables or controls.
- All numbers use tabular figures (`tabular-nums`) and regular or medium weight, never bold. Right-aligned in tables; text left-aligned.
- Scale (px / line-height): 12/16 caption · 14/20 table and labels · 15/22 body · 18/26 section title · 28/34 KPI value · 40/48 page title (serif).
- Weights: 400 and 500 only (600 for rare emphasis).
- Formats: `$1.24B`, `$312.5M`, `18.4%` (one decimal), `4.2x` for multiples, minus sign for negatives.

## Border Radius

| Context | Class |
| --- | --- |
| Badges, small markers, logo squares | `rounded` (4px) |
| Inputs, buttons, selected rows, tree items | `rounded-lg` (8px) |
| Cards, KPI cards, panels | `rounded-xl` (12px) |
| Main container, detail sheet | `rounded-2xl` (16px) |
| Pill tabs, avatars | `rounded-full` |

## Component Library

shadcn/ui on top of Tailwind. Components live in `components/ui/`. Add new primitives with the shadcn CLI, then restyle them with the tokens above; never ship shadcn's default styling. Tables use TanStack Table; charts use Recharts styled with tokens.

- Pill tabs: icon + label, 36px tall, `rounded-full`; active = `--bg-elevated` + hairline `--border-default`; inactive = `--bg-muted`, `--text-muted`.
- Underline tabs: label only, `--text-muted`; active = `--text-primary` with a 2px `--accent-primary` underline.
- Table: header row in `--text-muted` with optional 16px icon; rows 48px (40px compact); 1px `--border-subtle` separators; no vertical lines, no zebra striping; entity names are links with a 1px `--accent-link-underline` underline.
- KPI card: `--bg-elevated`, 1px `--border-default`, `rounded-xl`, label 14px `--text-muted`, value 28px regular.
- Elevation: borders separate surfaces. One soft shadow only, for the main container and popovers: `0 1px 2px rgba(28,27,25,0.04), 0 8px 24px rgba(28,27,25,0.04)`.
- Motion: 150ms ease-out for hover/open/close, no bounce. libraries.dev is used in exactly two places — a "thinking" orb on the active step of the run timeline, and a soft border glow on the review card awaiting approval — both disabled under `prefers-reduced-motion` with a static icon fallback.

## Layout Patterns

- App shell: full viewport on `--bg-base`; the workspace sits in one main container (`--bg-surface`, `rounded-2xl`, 1px `--border-default`) with 24–32px inner padding. Desktop-first, min 1280px.
- Workspace header: serif page title, then underline tabs (Timeline, Filings, Peers, Valuation, Review, Memo), synced to `?tab=`.
- Entity switching within a tab uses pill tabs (e.g. Changes / Tie-outs in Filings).
- KPI row: 3–4 KPI cards above the main table or chart.
- Detail panel: a separate rounded container on the right (480px), titled, with a close button; used for source passages and review items.
- Filing versions: tree with thin vertical guide lines (filing → section → table), selected item as a rounded `--bg-selected` row.
- Spacing scale: 4, 8, 12, 16, 20, 24, 32, 40, 48.
- Modals: centered, used only for confirming export.

## Icons

Lucide React. Outline icons only, 1.5px stroke. Sizes: `h-4 w-4` in tables and headers, `h-5 w-5` in tabs, buttons and navigation. Company identity: small 20px square logo or a letter avatar; never decorative icons.
