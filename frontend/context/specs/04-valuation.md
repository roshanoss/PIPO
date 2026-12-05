# Unit 04: Valuation (static football field)

Flow-first: plain, correct, no animation (motion lands in unit 11).

## Goal

The Valuation tab shows a hand-built SVG football field comparing the peer-implied price per share with the filed price ranges, plus a peer multiples table whose inputs are ValueCells, so every number on the screen is either sourced or visibly derived from sourced inputs. Replaces the temporary metrics table from unit 02.

## Design

- Section header: "Valuation" 18/26 and method label (`EV / Revenue`, from `valuation.method`) with "3 approved peers" in `text-ink-muted`.
- Legend row (12/16): hatched swatch "Peer-implied (estimate)", solid swatch "Filed range".
- Football field (full width, `rounded-xl border border-line bg-surface p-6`):
  - Left column 220px: row labels (label 14/20 `text-ink`; sub-label 12/16 `text-ink-muted`).
  - Right: a shared price axis ($/share). Domain = min/max of all plotted values padded to the nearest $2 outward; gridlines and tick labels every $2 (`chart-grid`, `ink-muted` 12/16, `tabular-nums`).
  - Row 1, peer-implied: bar from `impliedPricePerShare.low` to `.high`, diagonal hatch over `chart-1`; 2px `ink` median tick. Values (low, median, high) are calculated: plain text, not buttons, with a dotted underline and `title="Calculated in code from the peer inputs below"`.
  - Row 2, S-1 filed range: solid `chart-2` bar from the `price_range_low` to `price_range_high` metrics of the S-1; both end values are ValueCells.
  - Row 3, S-1/A filed range: for each later filing that revises the range (from the `price_range_*` diff items), plot what exists. In the fixture only the low ($26.00, S-1/A Nov 10) exists: a `chart-2` marker at the low plus the text "High not in extracted data". Never invent the missing end.
  - Value labels sit under the bar ends, positioned by percentage (inline style allowed for computed positions).
- Peer multiples table (below, same table style as unit 02): Peer (company, IPO date), IPO price, Shares outstanding, Revenue (all ValueCells from `peerMultiples[].inputs`), EV/Revenue (calculated, `formatMultiple`, dotted underline). Footer row: Low / Median / High multiple (calculated).
- The actual IPO price line is not shown here; it appears at the reveal (unit 06).
- `method: 'unsupported'`: an empty state with `unsupportedReason` instead of the chart. Missing `impliedPricePerShare`: chart shows filed ranges only plus a note.

## Implementation

- `components/run/valuation/valuation-panel.tsx` (composes), `football-field.tsx` (SVG + overlays), `peer-multiples-table.tsx`.
- `components/shared/calculated-value.tsx`: formatted, non-interactive, dotted underline + title. The frontend still computes nothing; it only formats backend numbers.
- Axis math (domain, tick positions, percentage of a value on the axis) is presentation geometry, kept in `football-field.tsx`.
- `RunTabPanel` renders `ValuationPanel` for `valuation`; delete `metrics-table.tsx`.

## Dependencies

- None new.

## Verify when done

- [ ] Peer-implied bar spans $18.44–$27.34 with the median tick at $22.74, hatched
- [ ] S-1 bar spans $22.00–$25.00; both ends open their source passages
- [ ] S-1/A shows the $26.00 low (opens its source) and states the high is missing
- [ ] Every peer input opens its 424B4 passage; multiples are visibly marked as calculated
- [ ] No numbers computed in the frontend (only formatted)
- [ ] Drawer open: chart and table still readable and clickable
- [ ] No TypeScript errors
- [ ] No console errors
- [ ] Desktop layout works at 1280px and wider
- [ ] npm run build passes
