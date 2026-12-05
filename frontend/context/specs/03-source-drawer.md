# Unit 03: Source Drawer & ValueCell

## Goal

Every displayed number is a `ValueCell`; clicking it opens a right-side source drawer that fetches the passage (`GET /passages/:id` via `lib/api.ts`) and highlights `source.quote` inside it. Proven on the metrics table in the Valuation tab.

## Design

### ValueCell

- A `<button>` showing the formatted value (`lib/format.ts`), `tabular-nums`, medium weight, inherits alignment from its cell.
- Verified: `text-ink`; on hover a 1px `brand` underline (offset 4px); focus-visible ring `focus`.
- Needs review (`status: 'needs_review'` or `verified: false`): `warning` dot (6px) before the number, `warning-bg` background, `rounded` (4px), 2px 6px padding. Accessible name includes "needs review".
- Open (its source is the one in the drawer): `bg-selected`.
- Accessible name: "`<label>` `<value>`, open source".

### Source drawer

- Fixed right panel, 480px wide, inset 16px from top/right/bottom, `bg-elevated`, 1px `border-line`, `rounded-2xl`, `shadow-container`. Non-modal: the page stays usable, and clicking another number swaps the passage.
- Enters from the right in 200ms ease-out (framer-motion), exits in 150ms; with `prefers-reduced-motion` it appears instantly.
- Header (24px padding, `border-b border-line-subtle`): caption "Source" in `text-ink-muted` 12/16; below it the metric label 18/26 `text-ink` and the formatted value right-aligned 18/26 `tabular-nums`. Close button (X, `h-5 w-5`) top right; Escape also closes.
- Filing row: form in `font-mono` (`S-1/A`), filed date, passage section in `text-ink-muted`, and "View on SEC" link (opens `filing.url` in a new tab, external-link icon).
- Passage body: `font-mono` 13/22 `text-ink-secondary`, max readable width; the quote wrapped in `<mark>`: `info-bg` background with a 2px `brand` bar on the left of each line fragment (`box-decoration-break: clone`), `text-ink`. The highlight fades in (250ms) just after the text renders and is scrolled into view.
- If the quote is not found verbatim in the passage: show the passage unhighlighted plus a `warning-bg` notice "Quote not found verbatim in this passage" (icon + text). This is a trust failure the user must see.
- Loading: three `bg-subtle` skeleton lines. Error: the typed `ApiError` message in an `error-bg` box.

## Implementation

- `framer-motion` for the drawer motion.
- `components/shared/source-drawer-provider.tsx` (`"use client"`): context holding the open target `{ label, value, unit, source, needsReview }` plus `openSource`, `closeSource`. Rendered once per run page (inside `RunBody`) with the `runId`, so the drawer can read filings from the cached run bundle.
- `components/shared/source-drawer.tsx`: the panel; `usePassage(passageId)` from `lib/queries.ts` (wraps `api.getPassage`). Focus moves to the drawer heading on open and returns to the triggering ValueCell on close.
- `components/shared/value-cell.tsx`: props `{ label, value, unit, source, needsReview }`; a `fromMetric(metric)` helper builds props from a `Metric`.
- Quote matching: `passage.text.indexOf(source.quote)`; split into before / quote / after. No fuzzy matching.
- Metrics table: the Value column renders `ValueCell`; the separate `warning-bg` cell styling moves into ValueCell.

## Dependencies

- framer-motion (drawer motion, per architecture)

## Verify when done

- [ ] Clicking any value in the metrics table opens the drawer with the right filing, section and passage
- [ ] The quote is highlighted and visible without scrolling the drawer by hand
- [ ] Clicking a different value while open swaps the passage; Escape and the X close it; focus returns to the cell
- [ ] The needs-review cell shows the warning dot and tint, and its label says "needs review"
- [ ] "View on SEC" opens the filing URL in a new tab
- [ ] Reduced motion: no slide
- [ ] No component other than `lib/api.ts` fetches
- [ ] No TypeScript errors
- [ ] No console errors
- [ ] Desktop layout works at 1280px and wider
- [ ] npm run build passes
