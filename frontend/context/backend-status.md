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
| `POST /runs` | stub | `backend/core/app.py`; serves the fixture while `USE_FIXTURES=1` |
| `GET /runs/:id/events` | stub | `backend/core/app.py`; serves the fixture while `USE_FIXTURES=1` |
| `GET /runs/:id/peers` | stub | `backend/core/app.py`; serves the fixture while `USE_FIXTURES=1` |
| `POST /peers/:id/decision` | stub | `backend/core/app.py`; serves the fixture while `USE_FIXTURES=1` |
| `GET /runs/:id/valuation` | stub | `backend/core/app.py`; serves the fixture while `USE_FIXTURES=1` |
| `GET /runs/:id/diff` | stub | `backend/core/app.py`; serves the fixture while `USE_FIXTURES=1` |
| `GET /runs/:id/queue` | stub | `backend/core/app.py`; serves the fixture while `USE_FIXTURES=1` |
| `POST /queue/:id/resolve` | stub | `backend/core/app.py`; serves the fixture while `USE_FIXTURES=1` |
| `POST /runs/:id/export` | stub | `backend/core/app.py`; serves the fixture while `USE_FIXTURES=1` |
| `GET /passages/:id` | stub | `backend/core/app.py`; serves the fixture while `USE_FIXTURES=1` |

Deployed API URL: not yet. Railway config is on main (`railway.toml`); `.env.example` says to set `NEXT_PUBLIC_API_URL` in Vercel to the Railway URL once deployed.

No `GET /runs/:id` bundle endpoint exists; `lib/api.ts` `getRunBundle` must compose the bundle from the per-resource routes in unit 10 (or ask Hide for one). Response shapes of the stubs are not yet checked against `shared/schemas.ts`.

Last pull: 2026-12-05, origin/main `65f653c`: fixture gained filing `fil_424b4`, passage `psg_424b4_offering` and verified metric `ipo_price` ($27.00) sourcing the actual IPO price (Koushik, a52bd19; no schema change); Roshan's shifted debt-row fix (PR #9); agents demo excludes the target's own 424B4. Earlier: `24dafef` (PRs #6–#8), `e25729e`. Roshan's modules landed (PR #5): `backend/ingest` (EDGAR resolution, filing cache, passages, verify gates), `backend/peers` (as-of-valid 424B4 comparables), `backend/valuation` (verified peer-multiple engine, sandboxed math). `backend/core` does not import them yet, so the API still serves the fixture; endpoints stay `stub` until core wires them (`USE_FIXTURES=0` path). No `shared/` or route changes.

## Contract Change Log

| Time | Change in `shared/` | Frontend impact | Done |
| --- | --- | --- | --- |
| 12:22 | Initial `schemas.ts` + `run_demo.json` (commit `9bb942e`) | Baseline | yes |
| ~13:30 | Fixture: revenue tie-out diff item split into two versions with their own quotes (commit `9820c6c`) | None for units 01–02 (values only, same shape); unit 07 renders multi-version tie-outs | yes |
| ~15:00 | Fixture: S-1/A No. 2 `price_range_high` $28.00 metric added (commit `0e2cee1`) | Football field now draws the full S-1/A range; no code change | yes |

## How to Check (read-only)

- What changed in the contract: `git log --oneline -- shared/` and `git diff <last-seen-commit> -- shared/`
- What the backend shipped: `git log --oneline -- backend/`
- Which endpoints exist: search `backend/core/` for route decorators (e.g. `@app.get`, `@router.post`).
- Live check once deployed: `curl $NEXT_PUBLIC_API_URL/runs/run_demo/valuation`

## Rules

- Read `shared/` and `backend/` to understand shapes and behavior; never modify them.
- If the contract changes, update `lib/api.ts` and the affected screens in a dedicated unit, and log it above.
- If the frontend needs a new field, ask the owner in the team chat; do not work around it in the UI.
