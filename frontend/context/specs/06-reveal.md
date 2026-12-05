# Unit 06: Reveal (minimal)

Flow-first: the line appears, no bell, chime, drop-in or beam (unit 11).

## Goal

In backtest mode, once the review queue is empty, the actual IPO price (`valuation.actualIpoPrice`) appears on the football field as a dashed `chart-actual` line with a label, and the Valuation header states where it landed relative to the peer-implied range. Before that, the Valuation tab says the price is revealed when the queue is clear.

## Design

- Locked (backtest, open items > 0): a 13/18 muted line under the chart with a lock icon: "The actual IPO price is revealed once the review queue is empty (`n` open)." with a link to the Review tab.
- Revealed (backtest, open = 0, `actualIpoPrice` present):
  - A vertical dashed 2px `chart-actual` line spanning all chart rows at the price; a label at the top: "Actual IPO $27.00" (`text-chart-actual`, 12/16, medium).
  - Legend gains "Actual IPO price" (dashed swatch).
  - A result line above the chart (14/20): "Actual IPO price $27.00 landed inside the peer-implied range ($18.44–$27.34)" (or "above" / "below"). A comparison of backend numbers only; nothing is calculated.
  - In the result line the price is a ValueCell for the metric with `name === "ipo_price"` and `entity === run.company` (team rule; peers have `ipo_price` metrics too), used only if its value equals `actualIpoPrice` (424B4, added by Koushik in a52bd19). If none exists it falls back to plain text with `title="Source not in the run data yet"`.
- Live mode: nothing is shown.
- Review tab export bar, when the queue is clear in backtest mode: a "See the reveal" link to the Valuation tab.

## Implementation

- `FootballField` takes optional `actual?: number`; the axis domain includes it.
- `ValuationPanel` decides locked / revealed from `run.mode`, `actualIpoPrice` and the open review count.
- `ExportBar` gets `showRevealLink`.

## Dependencies

- None new.

## Verify when done

- [ ] Fresh load: Valuation shows the locked note "(2 open)", no actual line
- [ ] After resolving both items: dashed line at $27.00 with label, legend entry, "landed inside the peer-implied range ($18.44–$27.34)"
- [ ] Review export bar shows "See the reveal" when the queue is clear
- [ ] No TypeScript errors
- [ ] No console errors
- [ ] Desktop layout works at 1280px and wider
- [ ] npm run build passes
