# Architecture Context (frontend)

> If anything here conflicts with the team brief or `shared/schemas.ts`, those win.

## Stack

| Layer | Technology | Role |
| --- | --- | --- |
| Framework | Next.js (App Router) + TypeScript (strict) | Frontend app in `frontend/` |
| UI | Tailwind CSS v4 + shadcn/ui (restyled) | Tokens from `ui-context.md`; primitives (sheet, dialog, tabs) |
| Motion | framer-motion | Transitions, staggered reveals, football field, reveal |
| Chart | Hand-built SVG | Football field (no chart library) |
| Accents | libraries.dev (Orb, Beam) | Agent-working orb; export-unlock beam |
| Server state | TanStack Query | Fetch and cache run data; SSE updates the cache |
| Contract | `shared/schemas.ts` (read-only) | All types, incl. `RunBundle` |
| Fixture | `shared/fixtures/run_demo.json` (read-only) | Data source until the API is ready |
| Hosting | Vercel | Auto-deploy from `main` |

## System Boundaries

- `frontend/app/` — routes only: `/` (Setup) and `/runs/[runId]` (Progress, Peers, Valuation, Changes, Review tabs).
- `frontend/components/ui/` — restyled shadcn primitives.
- `frontend/components/run/` — the screens.
- `frontend/components/shared/` — `ValueCell`, `SourceDrawer`, `StatusBadge`, `EmptyState`.
- `frontend/lib/api.ts` — the only place that talks to the backend; reads the fixture when `NEXT_PUBLIC_API_URL` is unset.
- `frontend/lib/format.ts` — the only place that formats numbers (units `USD_millions`, `USD_per_share`, `shares`) and dates.
- `shared/`, `backend/` — read-only for frontend work. See `backend-status.md` for how to watch them.

## API → Screen Map

| Endpoint | Screen |
| --- | --- |
| `POST /runs` | Setup |
| `GET /runs/:id/events` (SSE) | Progress feed |
| `GET /runs/:id/peers` · `POST /peers/:id/decision` | Peer review |
| `GET /runs/:id/valuation` | Valuation |
| `GET /runs/:id/diff` | Changes |
| `GET /runs/:id/queue` · `POST /queue/:id/resolve` · `POST /runs/:id/export` | Review queue |
| `GET /passages/:id` | Source drawer |

## Storage Model

- The backend (MongoDB) is the source of truth.
- The browser keeps a TanStack Query cache of the current run only.
- No frontend persistence.

## Auth and Access Model

- No auth for the hackathon. The export gate is enforced by the backend (409); the frontend shows the reason and never bypasses it.

## Invariants

1. Every displayed number is a `ValueCell` that opens the source drawer. No plain-text numbers.
2. The frontend never computes valuation numbers; it only formats.
3. Unverified metrics (`verified: false` or `status: 'needs_review'`) are always visibly marked.
4. Export is never triggered while the queue has open items; a 409 is shown with its reason.
5. All API access goes through `lib/api.ts`; fixture → API changes only `NEXT_PUBLIC_API_URL`.
6. Nothing in `shared/` or `backend/` is edited from frontend work.
