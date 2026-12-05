# Progress Tracker

Update this file after every meaningful implementation change.

## Current Phase

- Units 01–11 implemented. Keep the demo in fixture mode. Unit 10 awaits deployed integration testing.

## Current Goal

- Every screen rendering from the fixture; source drawer and football field first.

## Completed

- Unit 17: Figma Changes version cells now use per-diff positions for React keys; repeated quotes no longer create duplicate-key console errors.

- Unit 16: Figma prepared run added in fixture mode, with per-run cache and a start-page example. Figma's review gate stays locked with its open items. API mode remains separate.

- Unit 15: Valuation now shows only the 3D chart. A price evidence row directly below it keeps filed endpoints clickable and peer estimates marked as calculated. The scene has no unsourced numeric labels.

- Unit 14: presentation polish across Progress, Peers, Valuation and Changes, with stronger headings, compact progress stages, distinct peer decisions and a calmer valuation frame. Both 3D scenes use a dark presentation surface with readable labels. Production build and browser layout checked at 1280×800.

- Unit 13: compact workspace header, text-led navigation and a responsive Review queue with a separate export area.

- Unit 12: Joey requested a light analyst workspace. Light surfaces, navy type, teal controls and separate chart colors now carry across the fixture demo. The run tabs use beUI SharedLayoutBg alongside the existing TextShimmer and Confetti.

- Unit 10 frontend wiring: the existing bundle GET is joined by a run-scoped SSE subscription with event validation, replay deduplication and cache refresh. Fixture mode skips the connection. Railway verification remains pending.

- Unit 11 production correction, 2026-12-05: replaced all drei `Html` labels in both 3D views with in-canvas `Text`. This removes the React `removeChild` errors reproduced when unmounting the canvases in an optimized build. Re-ran the full 1280×800 demo flow; both 3D views render cleanly, source drawer and export/reveal work, lint and production build pass, and the production console has no errors (React Three Fiber still logs its upstream `THREE.Clock` deprecation warning).
- Unit 01: Setup & tokens (`context/specs/01-project-setup.md`), started 2026-12-05. Implemented (Next.js 16.5, Tailwind 4.3, shadcn new-york/neutral via `shadcn@3`); build, tsc and lint pass; swatches, fonts and radii checked in the browser.
- Unit 02: Data layer (`context/specs/02-data-layer.md`), started 2026-12-05. Implemented: `lib/schemas.ts` (Zod mirrors with compile-time contract checks), `lib/api.ts` (fixture mode + typed `ApiError`), `lib/format.ts`, `lib/queries.ts`, TanStack Query provider, `/runs/[runId]` header with a temporary debug metric list. Build, tsc and lint pass; `/runs/run_demo` and `/runs/nope` checked in the browser.
- Shell polish (2026-12-05, Joey asked, impeccable polish): app bar, dark `shadow-container`, run header with meta row and mode/stage pills, URL-synced underline tabs (`?tab=`, default `valuation`; other tabs show a placeholder naming their unit), metrics table with source filing and `StatusBadge`, dev badge hidden. Added `frontend/PRODUCT.md` (impeccable context, derived from the context files). `ui-context.md` updated to match.
- Unit 03: Source drawer & ValueCell (`context/specs/03-source-drawer.md`), 2026-12-05. `ValueCell` (verified / needs-review / open states) opens a non-modal 480px drawer (framer-motion slide, reduced-motion aware) that fetches the passage via `usePassage`, shows filing form, date, section and "View on SEC", and fades in the highlighted quote (or warns if the quote is not verbatim). The panel area pads right while the drawer is open so every number stays clickable. Metrics table values are ValueCells. Checked in the browser: open, swap, Escape, focus return.
- Unit 11 (part 3): Agent football field on Progress (3D, agents as players passing the ball through the stages, touchdown + confetti at export ready), 2026-12-05. Checked in the browser.
- Unit 11 (part 2): 3D football field toggle (react-three-fiber, lazy-loaded), beUI confetti on the reveal and shimmer on the active Progress stage (`context/specs/11-polish.md`), 2026-12-05. Checked in the browser; drei `Html` logs a React 19 unmount warning in dev.
- Unit 11 (part 1): Motion pass (`context/specs/11-polish.md`), 2026-12-05. Football field bars grow outward (implied from its median, filed from centre, 60ms row stagger; labels visible throughout); the actual IPO line drops in on reveal; a bell swings beside the reveal result with a Web Audio chime (auto only after a user gesture, once per run; bell click replays); a circling `brand` border beam on Export when the queue clears. Reduced motion: no movement, static ring. Checked in the browser.
- Unit 06: Reveal, minimal (`context/specs/06-reveal.md`), 2026-12-05. Backtest only: while review items are open the Valuation tab shows a locked note with the open count and a link to Review; at zero, a dashed `chart-actual` line and label at `valuation.actualIpoPrice` ($27.00), a legend entry and the line "landed inside / above / below the peer-implied range" (comparison only, no math); the price is a ValueCell opening the 424B4 `ipo_price` metric Koushik added (a52bd19). Review export bar links to the reveal. No bell, chime or beam (unit 11). Checked in the browser.
- Unit 09: Setup & progress (`context/specs/09-setup-progress.md`), 2026-12-05. `/` is the start page (company/ticker, as-of, Backtest/Live, Start → `POST /runs`, then `/runs/:id?tab=progress`) with a one-click Northwind example chip and a demo-data note; replaces the unit 01 token page. Progress tab: 9 stages, done/active/pending from `run.stage`, count-only summaries, links to Review. `RunTabPanel` is now an exhaustive switch (no placeholders left). SSE live updates are unit 10.
- Unit 07: Changes (`context/specs/07-changes.md`), 2026-12-05. Changes tab: one table of diff items (tie-out, inconsistent, changed), values per filing as ValueCells (old value `superseded`: struck, muted), backend note, linked review status; tie-out rows tinted `error-bg`. Added `formatShortDate`. Football field now shows the full S-1/A $26–$28 range from the updated fixture. Checked in the browser with the drawer open.
- Unit 08: Peer review (`context/specs/08-peer-review.md`), 2026-12-05. Peers tab: 3-column cards (proposed first) with decision badge, reason, calculated EV/Revenue, 424B4 citation links, Approve / Reject with optional inline reason. `lib/api.ts` `decidePeer` → `POST /peers/:id/decision`; fixture mode sets the decision and resolves the peer's open review item, like the backend. Checked in the browser: approve and reject both drop the Review badge.
- Unit 05: Review queue & export gate (`context/specs/05-review-queue.md`), 2026-12-05. Review tab with open-count badge, item cards (reason, subject as ValueCells incl. conflicting diff versions, Mark resolved), resolved list, sticky export bar that shows the 409 message while items are open and exports at zero. `lib/api.ts` gained `resolveReviewItem` / `exportRun` (POST, FastAPI `detail` messages); fixture mode mirrors the backend in memory (resolve, `export_ready` stage refresh, 409, `exported`), reset on reload. Full flow checked in the browser.
- Unit 04: Valuation, static (`context/specs/04-valuation.md`), 2026-12-05. SVG football field: hatched peer-implied range with median tick, filed range per filing (selected from `price_range_*` metrics and diff versions, never computed), shared $2 axis; peer multiples table with inputs as ValueCells and multiples as `CalculatedValue` (dotted, not clickable). Replaced the temporary metrics table. Checked in the browser with the drawer open.
- Six context files drafted from the official templates (2026-12-04).
- Build plan `context/specs/00-build-plan.md` with 11 frontend units (2026-12-04).

## In Progress

- None.

## Next Up

Flow-first order (team decision 2026-12-05): make every screen work end to end with clean, plain UI first; wire the backend when Roshan's modules land; visual polish (animation, beam, bell, maybe 3D) last.

Deployment check 2026-12-05: both `pipo-957b.vercel.app` and `nycpipo.vercel.app` still serve the Northwind-only build after Figma reached GitHub main. No GitHub deployment check appeared for `4fc0ac8`; local Vercel CLI token is invalid. The Vercel owner needs to inspect the project connection and redeploy current main.

1. When the Railway URL is available, test API mode separately from the fixture demo.
2. Production fixture rehearsal at 1280×800 passed through both chart views, both resolutions, export and the $27.00 reveal with its 424B4 source. No console errors. TypeScript, lint, build and simulated SSE checks passed.

## Open Questions

- A third pre-warmed company remains undecided. Northwind and Figma are available in fixture mode.
- Run events (`GET /runs/:id/events`, SSE) have shape `{id, runId, stage, message, at}` in `backend/core`, but no type in `shared/schemas.ts`. Unit 10 will add a frontend Zod schema unless the team adds it to the contract.
- Resolving a peer item directly from the queue (backend allows it) still leaves the peer `proposed`; the queue card links to Peers for the real decision. Fine for the demo; revisit if judges try it.
- API mode: `getRunBundle` already calls `GET /runs/:id`; Hide shipped the matching full-bundle route at `e3ce7f8`. Live verification awaits the Railway URL.
- Share counts are formatted as `152.4M shares`; `ui-context.md` does not define a share format. Confirm.
- Spec 01 asks for Tailwind colors `link-underline` (`--accent-link-underline`), `info` (`--state-info`) and `chart-4`, but `ui-context.md` defines no such tokens. Left out of unit 01; add the tokens to `ui-context.md` first if they are needed.
- Can pre-written code be brought to the hackathon? (ask in #ask-organizers)
- Backend teammate (Joe or Daniel) and their stack.
- Market data source for multiples.
- Which already-IPO'd company to use for the demo.
- Final check of color tokens once the first screens are built.
- How to identify recent IPO peers (e.g. 424B4 filings in a sector over the last 12–24 months) — backend teammate to confirm.

## Architecture Decisions

- Flow first, polish last (2026-12-05, team): a clean working end-to-end UI beats a polished partial one. Each unit ships plain and correct; motion and visual effects wait for unit 11. 3D stays out of scope until the flow and backend wiring are done.
- Spec-driven workflow with six context files, so the AI agent builds against defined rules instead of guessing.
- Frontend builds against `shared/fixtures/run_demo.json` first, so UI work is not blocked on the backend; `shared/schemas.ts` is the boundary.
- Hackathon UI follows the team plan: dark theme, framer-motion, hand-built SVG football field, no 3D. A light Rogo-style version is kept outside this repo for after the hackathon.
- All financial math lives in backend code, so numbers are exact and auditable.
- UI uses shadcn/ui primitives restyled with our own tokens (references: Backbase, Adyen), so the app doesn't look like a default template.
- Public data only (a company that already IPO'd), so no confidential work data is used.
- Positioning narrowed to IPO-only views (recent-IPO peers + S-1/S-1A change log), so Parity is niche rather than a smaller copy of broad banking AI platforms such as Rogo.
- UI direction follows Rogo's principles (warm neutrals, soft containers, serif titles, muted charts) without copying brand assets.

## Session Notes

- 2026-12-05 12:22: `shared/schemas.ts` and `shared/fixtures/run_demo.json` are on main (Koushik). Root `AGENTS.md`, `.env.example` and `frontend/` scaffold are not on main yet.
- Fixture: `RunBundle` = run, filings, passages, metrics, peers, valuation, diffItems, reviewItems. Demo company "Northwind Ledger, Inc." (fake), backtest mode, stage `review`.
- Metric units in the fixture: `USD_millions`, `USD_per_share`, `shares`. `lib/format.ts` must handle all three.
- Football field data: peer-implied price = `valuation.impliedPricePerShare` (18.44–27.34, median 22.74); filed price range = metrics `price_range_low`/`price_range_high` (22–25) plus the earlier S-1 value from the `price_range_low` diff item; actual IPO price = `valuation.actualIpoPrice` (27.00).
- Root `.gitignore` only covers Python files; the Next.js scaffold's own `frontend/.gitignore` must cover `node_modules`, `.next` and `.env*`. Also ignore `.DS_Store`.

- Event: Agentic Finance Hack, NYC, 2026-12-05. Build window 11:00–16:30, demos from 17:00.
- Team chose this idea, renamed PIPO (2026-12-05). Joey owns the frontend (role C). Team contract (API + Metric object) is defined by the integration owner (D).
