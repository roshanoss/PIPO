# Progress Tracker

Update this file after every meaningful implementation change.

## Current Phase

- Planning: context files and build plan written; no code yet.

## Current Goal

- Copy `AGENTS.md` + `context/` into `pipo/frontend/`, then build unit 01.

## Completed

- Six context files drafted from the official templates (2026-12-04).
- Build plan `context/specs/00-build-plan.md` with 11 frontend units (2026-12-04).

## In Progress

- None yet.

## Next Up

- Build unit 01 using `context/specs/01-project-setup.md`.
- Then write spec 02 (workspace shell with demo data).

## Open Questions

- Can pre-written code be brought to the hackathon? (ask in #ask-organizers)
- Backend teammate (Joe or Daniel) and their stack.
- Market data source for multiples.
- Which already-IPO'd company to use for the demo.
- Final check of color tokens once the first screens are built.
- How to identify recent IPO peers (e.g. 424B4 filings in a sector over the last 12–24 months) — backend teammate to confirm.

## Architecture Decisions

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
