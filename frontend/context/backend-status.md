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

Routes in `backend/core/app.py` (checked at `0e41dc0`): `POST /runs` (starts `orchestrate` in the background), `GET /runs/{id}/events` (SSE), `/peers`, `POST /peers/{id}/decision`, `/valuation` (404 "valuation not ready" until the pipeline saves it), `/diff`, `/queue`, `POST /queue/{id}/resolve`, `POST /runs/{id}/export` (409 `{openCount, message}`), `GET /passages/{id}` (no filing attached), plus `/`, `/health`, `/archil`. CORS allows `*`.

Gaps for unit 10: no `GET /runs/{id}` (run and its stage), no metrics list, no filings list. The frontend needs all three (header, valuation inputs, review subjects, drawer filing row). Simplest fix: ask Hide for `GET /runs/{id}` returning the full `RunBundle` (the store already holds every slice). Without it the frontend can only compose peers, valuation, diff and queue.

Last pull: 2026-12-05, origin/main `351bf10`: backend-only resilience changes (`f4d602b` skips local Cognee so peer recall cannot hang; `351bf10` adds Gemini extraction rate-limit retries); no `shared/` or route changes. Still no `GET /runs/{id}` or deployed API URL. Earlier: `0e41dc0` (Roshan's PRs #10–#12: target CIK excluded from peer rows in any position, fixture pin read from one checksum file), `65f653c` (Koushik sourced the actual IPO price with a 424B4 `ipo_price` metric, a52bd19; PR #9), `24dafef` (PRs #6–#8), `e25729e`. Roshan's modules (PR #5): `backend/ingest`, `backend/peers`, `backend/valuation`. Correction: `backend/core/orchestrator.py` already loads them (and `backend/agents` extract/diff) via `importlib` when `USE_FIXTURES=0`; with the default `USE_FIXTURES=1` the API serves the fixture through the real routes.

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
