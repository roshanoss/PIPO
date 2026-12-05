# Unit 05: Review Queue & Export Gate

Flow-first: plain, correct, no beam or bell (unit 06/11).

## Goal

The Review tab lists open review items with their plain reason and the thing under review (sourced numbers as ValueCells), lets the analyst resolve each one, and gates Export: while items are open, Export returns the backend's 409 and the UI shows its message and open count; at zero, Export succeeds and the run becomes `exported`.

## Design

- Review tab label shows an open-count badge (`rounded-full bg-warning-bg text-warning`, 12/16, `tabular-nums`) when count > 0.
- Header: "Review queue" 18/26 + "`n` open · `m` resolved" muted.
- Open items: one row each (`rounded-xl border border-line bg-surface p-4`, 12px gap):
  - Kind badge (`rounded bg-subtle text-ink-secondary` 12/16): Metric / Peer / Change.
  - Reason 15/22 `text-ink`.
  - Subject: metric → label + ValueCell; diff → metric label + one ValueCell per version with filing form; peer → company name + "Decide in Peers" link (`?tab=peers`).
  - Action right: "Mark resolved" secondary button (`border-line`, `hover:bg-hover`, focus ring); pending state "Resolving…" disabled.
- Resolved items: a quieter list below ("Resolved"), `text-ink-muted`, check icon, "by `resolvedBy` · `date`".
- Empty open list: "Queue is clear. Export is open." with check icon.
- Export bar: sticky at the bottom of the panel (`bg-elevated border border-line rounded-xl`, 16px padding). Left: status text. Right: Export button.
  - Open items: button secondary with lock icon, label "Export"; clicking calls the API and shows the 409 message in a `warning-bg` alert ("Export blocked: 2 review items still open.").
  - Zero open: primary button (`bg-brand text-on-brand`), label "Export". Success: stage pill becomes "Exported", button becomes "Exported" disabled with check.
  - Errors other than 409: `error-bg` alert with the message.

## Implementation

- `lib/api.ts`: `resolveReviewItem(itemId)` → `POST /queue/:id/resolve` `{ resolvedBy: "analyst" }`, returns `ReviewItem`; `exportRun(runId)` → `POST /runs/:id/export`, returns `{ ok, stage }`; 409 → `ApiError("conflict", detail.message)` with `body.detail.openCount`.
- Fixture mode mirrors the backend in memory (immutable updates of the parsed bundle; reset on reload): resolve sets `status`, `resolvedBy`, `resolvedAt`; when no item is open the run stage becomes `export_ready` (unless `created` / `ingesting` / `exported`); export with open items throws the same 409; success sets stage `exported`.
- `lib/queries.ts`: `useResolveReviewItem(runId)` and `useExportRun(runId)` (`useMutation`, invalidate the run query on success).
- `components/run/review/review-panel.tsx`, `review-item-card.tsx`, `export-bar.tsx`. `RunTabs` takes `openCount`.

## Dependencies

- None new.

## Verify when done

- [ ] Review tab shows badge "2" and two open items (net loss conflict, Quillmark peer) plus two resolved
- [ ] The net loss item shows both values as ValueCells that open their sources
- [ ] Export with open items shows "Export blocked: 2 review items still open."
- [ ] Resolving both: badge disappears, stage pill "Ready to export", Export becomes primary
- [ ] Export at zero: stage pill "Exported", button disabled "Exported"
- [ ] Reload resets fixture state (documented limitation until unit 10)
- [ ] No TypeScript errors
- [ ] No console errors
- [ ] Desktop layout works at 1280px and wider
- [ ] npm run build passes
