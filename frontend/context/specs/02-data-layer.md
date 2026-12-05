# Unit 02: Data Layer

## Goal

Add the single data boundary (`lib/api.ts`, fixture mode), the single formatter (`lib/format.ts`) and TanStack Query, and prove them with a `/runs/[runId]` route that shows the run header for `run_demo` from `shared/fixtures/run_demo.json`.

## Design

- `/runs/run_demo`: same page + main container as unit 01 (`bg-page`, `bg-surface`, `rounded-2xl`, 32px padding).
- Header row: left, company name in `font-display` 40/48 `text-ink`; below it a 14/20 `text-ink-muted` line: `CIK 0001999001 · As of Nov 20, 2026` (CIK in `font-mono`).
- Header right: two pills (`rounded-full`, 12/16, 4px 10px padding): mode pill (`bg-subtle text-ink-secondary`, text "Backtest" / "Live") and stage pill (`bg-subtle text-brand`, human label from the stage map below).
- Below the header, a temporary debug list (removed in unit 04): one row per metric in the fixture with `name`, `period`, and the formatted value right-aligned with `tabular-nums`. This verifies `format.ts`; it is plain text for now because `ValueCell` arrives in unit 03.
- Loading state: header area shows two `bg-subtle` skeleton bars. Error state: a `bg-error-bg` box with `text-error` icon + message from the typed error. No spinner.
- Unknown run id (anything other than the fixture's id in fixture mode): the error state with "Run not found".

## Implementation

### Contract validation (`lib/schemas.ts`)

- Zod schemas mirroring `shared/schemas.ts` one-to-one (`RunSchema`, `FilingSchema`, `PassageSchema`, `SourceSchema`, `MetricSchema`, `PeerSchema`, `RangeSchema`, `PeerMultipleSchema`, `ValuationSchema`, `DiffVersionSchema`, `DiffItemSchema`, `ReviewItemSchema`, `RunBundleSchema`).
- Types come from `shared/schemas.ts` (`import type { RunBundle } from "@shared/schemas"`); add a compile-time check that each `z.infer` equals the shared type, so a contract change breaks the build instead of drifting.
- Add the path alias `@shared/*` → `../shared/*` in `tsconfig.json`. Importing outside `frontend/` needs `turbopack.root` (repo root) in `next.config.ts`; confirm `npm run build` resolves it.

### API boundary (`lib/api.ts`)

- `const API_URL = process.env.NEXT_PUBLIC_API_URL` — unset means fixture mode.
- Exported functions (only `getRun` is used by a screen in this unit; the rest are typed stubs for later units, fixture-backed):
  - `getRunBundle(runId): Promise<RunBundle>`
  - `getPassage(passageId): Promise<Passage>`
- Fixture mode: import `@shared/fixtures/run_demo.json`, parse once with `RunBundleSchema`, return slices. `runId !== bundle.run.id` → `ApiError("not_found", "Run not found")`.
- API mode: `fetch(`${API_URL}${path}`)`, parse with the matching Zod schema. Map non-2xx to `ApiError` with `status`; keep the 409 body (`open count`) for unit 05.
- One error type: `class ApiError { kind: "not_found" | "conflict" | "network" | "invalid_response"; message; status? }`. Zod failures become `invalid_response`. Components never see a raw exception.
- Do not implement mutations (`POST`) or SSE in this unit.

### Formatting (`lib/format.ts`)

- `formatMetric(value, unit)`:
  - `USD_millions`: ≥ 1000 → `$1.24B`; else `$312.5M` (1 decimal).
  - `USD_per_share`: `$34.00` (2 decimals).
  - `shares`: `152.4M shares` (1 decimal, M/B suffix). (Not in `ui-context.md`; confirm.)
  - Unknown unit: plain number with grouping, and `console.warn` once.
- `formatPercent(0.184)` → `18.4%`; `formatMultiple(4.2)` → `4.2x`.
- Negatives use the minus sign `−` (U+2212), e.g. `−$58.3M`.
- `formatDate("2026-11-20")` → `Nov 20, 2026`; parse as a plain date (no timezone shift).
- Pure functions, no React. All `Intl.NumberFormat` instances created once at module level with `en-US`.

### Query setup

- `app/providers.tsx` (`"use client"`): `QueryClientProvider` with one `QueryClient` per browser session (`useState`), `staleTime: Infinity` in fixture mode.
- `layout.tsx` wraps `children` in `Providers`.
- `lib/queries.ts`: `runQueryKey(runId)` and `useRunBundle(runId)` (wraps `getRunBundle`). Later units add hooks here.

### Route `app/runs/[runId]/page.tsx`

- Server component that reads `params` and renders `<RunHeader runId=… />`.
- `components/run/run-header.tsx` (`"use client"`): uses `useRunBundle`; renders header, pills, debug metric list, loading and error states from Design.
- Stage labels: `created` Created · `ingesting` Reading filings · `peers_proposed` Peers proposed · `extracting` Extracting · `valued` Valued · `diffed` Changes found · `review` In review · `export_ready` Ready to export · `exported` Exported.

## Dependencies

- `zod` (boundary validation)
- `@tanstack/react-query` (server-state cache)

## Verify when done

- [ ] `/runs/run_demo` shows "Northwind Ledger, Inc.", the CIK, "As of Nov 20, 2026", a "Backtest" pill and an "In review" pill
- [ ] `/runs/nope` shows the "Run not found" error state
- [ ] Every fixture metric renders formatted correctly (spot-check `$412.6M`, `$22.00`, `152.4M shares` against the fixture)
- [ ] `formatMetric(-58.3, "USD_millions")` returns `−$58.3M`; `formatMetric(1240, "USD_millions")` returns `$1.24B`
- [ ] Breaking a field name in a copy of the fixture produces an `invalid_response` error, not a crash
- [ ] No component imports the fixture or calls `fetch` directly; only `lib/api.ts` does
- [ ] Nothing in `shared/` or `backend/` changed
- [ ] No TypeScript errors
- [ ] No console errors
- [ ] Desktop layout works at 1280px and wider
- [ ] npm run build passes
