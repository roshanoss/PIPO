# AI Workflow Rules

## Approach

Build this project incrementally using a spec-driven workflow. The context files define what to build, how to build it, and the current state of progress. Always implement against the spec in `context/specs/` — do not infer or invent behavior from scratch. Build UI shells against `shared/fixtures/run_demo.json` first; wire to the real backend in a dedicated unit later.

## Scoping Rules

- Work on one feature unit at a time.
- Prefer small, verifiable increments over large speculative changes.
- Do not combine unrelated system boundaries in a single implementation step.
- Do not go beyond the scope of the current spec, even if a next step looks obvious.

## When to Split Work

Split an implementation step if it combines:

- UI shell work and backend wiring
- More than one workspace tab or feature in `components/run/`
- Data-layer changes (`lib/api.ts`) and feature UI
- Behavior not clearly defined in the context files

If a change cannot be verified end to end quickly, the scope is too broad — split it.

## Handling Missing Requirements

- Do not invent product behavior not defined in the context files.
- If a requirement is ambiguous, resolve it in the relevant context file before implementing.
- If a requirement is missing, add it as an open question in `progress-tracker.md` and stop before continuing.
- Do not invent data. If the fixture is missing a field, stop and ask the team; never edit `shared/`.

## Protected Files

Do not modify the following unless explicitly instructed:

- `components/ui/*` after a primitive has been added and restyled
- Everything in `shared/` and `backend/` (team-owned): read them freely, never modify them
- `context/*.md` other than `progress-tracker.md`
- Any third-party library internals
- `.env*` files (never commit them)

## Keeping Docs in Sync

Update the relevant context file whenever implementation changes:

- System architecture or boundaries
- Storage model decisions
- Code conventions or standards
- Feature scope
- UI tokens or layout patterns

## Before Moving to the Next Unit

1. The current unit works end to end within its defined scope.
2. No invariant defined in `architecture.md` was violated.
3. Every item in the spec's "Verify when done" checklist is checked.
4. `progress-tracker.md` reflects the completed work.
5. `npm run build` passes.
