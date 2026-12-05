# Unit 07: Changes (S-1 vs S-1/A)

Flow-first: plain, correct, no animation.

## Goal

The Changes tab lists every diff item (`GET /runs/:id/diff`, from the bundle) in one full-width table: what changed between filings, tie-out failures and inconsistencies, each value a ValueCell that opens its passage, with the backend's note explaining the flag.

## Design

- Header: "Changes" 18/26 + "`n` flagged across `k` filings" muted.
- Table (same style as the peer multiples table; no vertical lines; 44px min rows): Metric · Flag · Values across filings · Note · Review.
- Order: tie-out failures, then inconsistencies, then changes.
- Flag badges (icon + label, `rounded` 12/16): Tie-out (`bg-error-bg text-error`), Inconsistent (`bg-warning-bg text-warning`), Changed (`bg-subtle text-ink-secondary`).
- Values:
  - Changed: first version struck through in `text-ink-muted` (old), arrow, last version in `text-ink` (new); each prefixed by its filing (`font-mono` form + short date).
  - Tie-out / inconsistent: every version in filing order, each with its filing label; the row is tinted (`bg-error-bg` for tie-out) and the metric name is `text-error` for tie-out.
- Note: the diff item's `note`, 14/20 `text-ink-secondary`, wraps.
- Review: if a review item refers to the diff (`refId === diff.id`): "In review" (warning) or "Resolved" (success) with icon; otherwise "—".
- Empty: "No differences found between the S-1 and its amendments."

## Implementation

- `ValueCell` gets an optional `superseded` prop: `line-through text-ink-muted`, accessible name adds "superseded".
- Unit per diff: the unit of a run metric with the same `name` (as in unit 05); none found → plain number.
- `components/run/changes/changes-panel.tsx`, `diff-row.tsx`; `RunTabPanel` renders it for `changes`.
- No arithmetic: the tie-out explanation comes only from `note`.

## Dependencies

- None new.

## Verify when done

- [ ] Three rows: revenue tie-out (red row, three values), net loss inconsistent ($58.3M vs $61.0M), price range low changed ($22.00 struck → $26.00)
- [ ] Every value opens its source passage
- [ ] The price range row shows "Resolved"
- [ ] No TypeScript errors
- [ ] No console errors
- [ ] Desktop layout works at 1280px and wider
- [ ] npm run build passes
