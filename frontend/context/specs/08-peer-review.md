# Unit 08: Peer Review

Flow-first: plain, correct, no animation.

## Goal

The Peers tab shows one card per proposed comparable with its reason and citations, and lets the analyst approve or reject (with an optional reason). A decision resolves the peer's open review item, exactly like `POST /peers/:id/decision`.

## Design

- Header: "Peers" 18/26 + "`a` approved · `p` to decide · `r` rejected" muted; right, muted note "Peers must have IPO'd before the S-1 (`date`)".
- Grid of cards, 3 per row, 16px gap; order: proposed, approved, rejected.
- Card (`rounded-xl border border-line bg-surface p-5`, flex column):
  - Top: company 15/22 `text-ink`; below, `IPO <date>` and CIK (`font-mono`) 12/16 muted. Decision badge right (icon + label): Approved (`text-success`), Rejected (`bg-error-bg text-error`), Needs decision (`bg-warning-bg text-warning`).
  - Reason 14/20 `text-ink-secondary`.
  - EV/Revenue multiple if the peer is in `valuation.peerMultiples` (`CalculatedValue`).
  - Citations: each a link (title, external-link icon) to its URL, new tab.
  - Actions (proposed only), bottom: "Approve" (`bg-brand text-on-brand`) and "Reject" (outline). Reject expands an inline optional reason input (placeholder "Reason (optional)") with "Confirm reject" and "Cancel". Pending: buttons disabled, "Saving…".
  - Decided cards show no actions.

## Implementation

- `lib/api.ts`: `decidePeer(peerId, decision, reason)` → `POST /peers/:id/decision` `{ decision, reason, resolvedBy: "analyst" }`, returns `Peer` (Zod). Fixture mode: set the decision, resolve open review items whose `refId` is the peer (`resolvedBy`, `resolvedAt`), refresh the stage (same rule as unit 05).
- `lib/queries.ts`: `useDecidePeer(runId)`; invalidate the run query on success.
- `components/run/peers/peers-panel.tsx`, `peer-card.tsx`; `RunTabPanel` renders it for `peers`.
- The valuation is not recomputed in fixture mode (the backend owns that).

## Dependencies

- None new.

## Verify when done

- [ ] Five cards: Quillmark first with "Needs decision", three approved, Brightforge rejected
- [ ] Citations open the 424B4 URLs in a new tab
- [ ] Approving Quillmark: badge Approved, Review tab badge drops from 2 to 1, its queue item shows as resolved
- [ ] Rejecting with a reason works the same way (after reload)
- [ ] No TypeScript errors
- [ ] No console errors
- [ ] Desktop layout works at 1280px and wider
- [ ] npm run build passes
