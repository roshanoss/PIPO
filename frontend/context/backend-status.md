# Backend Status (read-only watch list)

> The frontend never edits `shared/` or `backend/`. This file tracks what the backend has shipped so the frontend knows when to switch from the fixture to the real API. Update it after every `git pull`.

## Owners

| Area | Folder | Owner |
| --- | --- | --- |
| Contract + fixture | `shared/` | Koushik |
| API, state machine, Mongo, queue, export gate, deploy | `backend/core/` | Hide |
| EDGAR ingest, peers, valuation | `backend/ingest/`, `backend/peers/`, `backend/valuation/` | Roshan |
| Extraction, verifier, diff | `backend/agents/` | Koushik |

## Endpoint Readiness

Status: `fixture` (use `run_demo.json`) → `stub` (API exists, returns fixture data) → `real` (live data).

| Endpoint | Status | Notes |
| --- | --- | --- |
| `POST /runs` | fixture | |
| `GET /runs/:id/events` | fixture | |
| `GET /runs/:id/peers` | fixture | |
| `POST /peers/:id/decision` | fixture | |
| `GET /runs/:id/valuation` | fixture | |
| `GET /runs/:id/diff` | fixture | |
| `GET /runs/:id/queue` | fixture | |
| `POST /queue/:id/resolve` | fixture | |
| `POST /runs/:id/export` | fixture | |
| `GET /passages/:id` | fixture | |

Deployed API URL: not yet (set `NEXT_PUBLIC_API_URL` when Hide shares it).

## Contract Change Log

| Time | Change in `shared/` | Frontend impact | Done |
| --- | --- | --- | --- |
| 12:22 | Initial `schemas.ts` + `run_demo.json` (commit `9bb942e`) | Baseline | yes |

## How to Check (read-only)

- What changed in the contract: `git log --oneline -- shared/` and `git diff <last-seen-commit> -- shared/`
- What the backend shipped: `git log --oneline -- backend/`
- Which endpoints exist: search `backend/core/` for route decorators (e.g. `@app.get`, `@router.post`).
- Live check once deployed: `curl $NEXT_PUBLIC_API_URL/runs/run_demo/valuation`

## Rules

- Read `shared/` and `backend/` to understand shapes and behavior; never modify them.
- If the contract changes, update `lib/api.ts` and the affected screens in a dedicated unit, and log it above.
- If the frontend needs a new field, ask the owner in the team chat; do not work around it in the UI.
