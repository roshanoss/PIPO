# Unit 09: Setup & Progress Feed

Flow-first: plain, correct; SSE and the agent orb come later (units 10–11).

## Goal

`/` is the start page: company or ticker, as-of date, mode, Start (`POST /runs`), plus one-click example chips; starting a run opens `/runs/:id?tab=progress`. The Progress tab shows the pipeline stages with done / active / pending state derived from `run.stage`, with a one-line summary from the run data for each finished stage.

## Design

### Setup (`/`)

- App bar on top (same as the run page). Centered column, 560px wide, 96px from the top.
- Title "Value an IPO" (`font-display` 40/48); sub-line 15/22 `text-ink-muted`: "Peers, filings and every number traced to its source."
- Form card (`rounded-2xl border border-line bg-surface p-6 shadow-container`):
  - "Company or ticker" text input (required).
  - "As of" date input (required).
  - Mode: segmented radio group "Backtest" / "Live" with a 12/16 hint under it ("Backtest: the real IPO price is revealed at the end." / "Live: filed range only.").
  - "Start run" primary button, full width; pending "Starting…"; errors in an `error-bg` alert.
- Examples: "Try an example" caption and chips (`rounded-full border border-line`, hover `bg-hover`); one click starts that run. Only "Northwind Ledger, Inc." (backtest, as of Nov 20, 2026) exists today; the other two pre-warmed companies are an open question for the team.
- Fixture mode note under the card (12/16 muted, database icon): "Demo data: every run opens the Northwind Ledger demo until the API is connected."

### Progress tab

- Header "Progress" 18/26 + current stage label muted.
- Vertical list of stages (Stage order). Each row: status icon (done: `CircleCheck` `text-success`; active: `brand` dot with `shadow-glow` and pulse; pending: `Circle` `text-ink-faint`), label 15/22, status line 14/20 muted.
- Labels: Created · Reading filings · Proposing peers · Extracting numbers · Valuing · Comparing filings · Analyst review · Ready to export · Exported.
- Status lines for done stages come from run data (counts only): filings read (company filings), peers proposed / approved, metrics extracted / needing review, method label, diff items flagged. Active `review`: "`n` items waiting" with a link to the Review tab.

## Implementation

- `lib/api.ts`: `createRun({ company, asOf, mode })` → `POST /runs` (Run, Zod). Fixture mode returns the fixture run.
- `lib/queries.ts`: `useCreateRun()`.
- `app/page.tsx` (server) composes `AppBar` + `components/setup/setup-form.tsx` (client; `useRouter` push on success).
- `components/run/progress/progress-panel.tsx`; `RunTabPanel` renders it for `progress`.
- Delete the unit 01 token page content (replaced).

## Dependencies

- None new.

## Verify when done

- [ ] `/` shows the form and the Northwind chip; the chip opens `/runs/run_demo?tab=progress`
- [ ] Submitting the form with empty fields is blocked with native required messages
- [ ] Progress lists 9 stages: 6 done with summaries, "Analyst review" active with "2 items waiting", 2 pending
- [ ] After clearing the queue and exporting, Progress shows "Exported" as done
- [ ] No TypeScript errors
- [ ] No console errors
- [ ] Desktop layout works at 1280px and wider
- [ ] npm run build passes
