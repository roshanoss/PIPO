# Code Standards

## General

- Keep modules small and single-purpose; split a component when it passes ~150 lines.
- Fix root causes; do not layer workarounds.
- Do not mix unrelated concerns in one component or route.
- Use the type names from `shared/schemas.ts` exactly (`Run`, `Metric`, `Peer`, `Valuation`, `DiffItem`, `ReviewItem`); never invent synonyms or redefine them.

## TypeScript

- Strict mode is required throughout the project.
- Avoid `any`; use explicit interfaces or narrowly scoped types, or `unknown` plus a Zod schema.
- Validate all external input (API responses, fixtures, URL params) with Zod at the boundary before trusting it.
- Type component props with an explicit `interface Props`.

## Next.js

- Default to server components.
- Add `"use client"` only when browser interactivity requires it.
- Pages in `app/` compose feature components; they contain no business logic.
- Keep workspace tab state in the URL (`?tab=`) so any view can be linked and reloaded.

## Styling

- Use the CSS custom property tokens from `ui-context.md`; no hardcoded hex values or Tailwind palette colors.
- Follow the border radius scale and spacing scale defined in `ui-context.md`.
- No inline `style` except for computed values (e.g. chart positions).
- Every displayed number goes through `ValueCell`, which formats via `lib/format.ts` and opens the source drawer.
- Motion uses framer-motion only; the football field is hand-built SVG.

## API Routes

- The frontend has no API routes of its own for the hackathon; all requests go through `lib/api.ts` to the teammate's backend.
- `lib/api.ts` serves `shared/fixtures/run_demo.json` when `NEXT_PUBLIC_API_URL` is not set; switching to the real backend changes nothing else.
- Parse every response with Zod before it reaches a component.
- Handle errors in one place in `lib/api.ts`; components receive a typed error state, never a raw exception.

## Data and Storage

- The backend is the source of truth for the run; the TanStack Query cache is a copy.
- Server-sent events update the cached run; components read only from the cache.
- The fixture is `shared/fixtures/run_demo.json`; never edit it from the frontend. If it lacks something, ask Koushik.
- Never place confidential or real client data in fixtures.

## File Organization

- `app/` — routes and page composition
- `components/ui/` — restyled shadcn primitives
- `components/run/` — run workspace features
- `components/shared/` — reusable domain building blocks
- `lib/` — `api.ts`, `format.ts`, `utils.ts`
- `context/` — the six context files and `specs/`
