# PIPO — Frontend Overview

> Frontend view of the product. If anything here conflicts with the team brief or `shared/schemas.ts`, the team brief and `shared/schemas.ts` win.

## Overview

PIPO (Pre-IPO) estimates what a company is worth at IPO and shows what changed between its S-1 and every S-1/A, with every number traced to a source passage. A human approves peers and flagged numbers, and nothing exports until the review queue is empty. Event: Agentic Finance Hack, submission 4:30 PM ET on 2026-12-05; prompt: "Build finance agents that can act safely and earn trust." The frontend owns everything the judges see.

## Trust Rules the UI Must Show

1. Every number is traceable: clicking it opens its source passage with the quote highlighted.
2. Unverified or ambiguous items are visibly marked and listed in the review queue with a plain reason.
3. Export is locked until the review queue is empty (the API returns 409 with the open count).
4. The math runs in code on the backend; the UI only displays and formats it.

## Modes

- **Backtest**: the company already IPO'd; the real IPO price is revealed against our range.
- **Live**: S-1 filed, not yet priced; range only.

## Screens

1. **Setup**: company name or ticker, as-of date, mode, Start; three pre-warmed companies as one-click chips.
2. **Progress feed**: live stage list (`GET /runs/:id/events`) with friendly status lines.
3. **Peer review**: one card per peer with reason, citations, Approve / Reject (optional reason).
4. **Valuation (hero)**: hand-built SVG football field — peer-implied price range, filed price range per S-1/A, median ticks, and a dashed actual-IPO-price line that appears only at the reveal. Every number opens the source drawer.
5. **Changes**: S-1 vs S-1/A diff table; changed numbers highlighted, tie-out failures in red; rows open their sources.
6. **Review queue**: open-count badge, resolvable items; Export disabled with the 409 reason until the count is zero.
7. **Reveal**: when the queue hits zero, the bell rings (animation + sound); in backtest mode the real IPO price drops onto the football field.

Plus the **source drawer**: a right-side panel that fetches `GET /passages/:id` and highlights `Metric.source.quote`. It must work from every number on every screen.

## Demo Script (90 seconds)

1. Enter a company in backtest mode and press Start.
2. Approve the proposed peers (reasons and citations visible).
3. The football field appears; click a number to show its highlighted source.
4. Open Changes; show a flagged S-1/A change or tie-out failure.
5. Try to export; get blocked with the open count.
6. Clear the queue; the bell rings.
7. Reveal the real IPO price against our range.

## Scope (frontend)

### In Scope

- The 7 screens and the source drawer above
- Fixture mode (no backend) and API mode (`NEXT_PUBLIC_API_URL` set)
- Dark theme, framer-motion, laptop screen size for the demo video

### Out of Scope

- Any backend logic, data fetching from SEC, or valuation math
- Editing `shared/` or `backend/`
- 3D, light theme, mobile layouts, auth

## Success Criteria (team "Done when")

1. All screens render from the fixture with no backend running.
2. Clicking any number opens its highlighted source passage.
3. Export is blocked with a clear message until the queue is empty, then the bell and reveal play.
4. Layout works on a laptop screen shared for the demo video.
