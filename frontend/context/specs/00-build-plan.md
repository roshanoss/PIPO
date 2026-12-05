# 00 — Build Plan (frontend, team plan)

Order follows the team brief: get the Valuation screen and the source drawer working first, then the rest. Every unit builds against `shared/fixtures/run_demo.json` until the API is ready.

| # | Unit | Visible result | Depends on | Priority |
| --- | --- | --- | --- | --- |
| 01 | Setup & tokens | Next.js app in `frontend/`, dark tokens, fonts, empty shell | — | Must |
| 02 | Data layer | `lib/api.ts` (fixture mode), `lib/format.ts`, TanStack Query; `/runs/demo` shows the run header from the fixture | 01, fixture on main | Must |
| 03 | Source drawer & ValueCell | Any number opens the right drawer with the passage and highlighted quote | 02 | Must |
| 04 | Valuation (hero) | SVG football field: peer-implied range (hatched), filed price ranges per S-1/A, median ticks, animated bars | 03 | Must |
| 05 | Review queue & export gate | Open-count badge, resolve actions, Export disabled with the 409 reason | 03 | Must |
| 06 | Reveal | Queue hits zero → export unlocks (beam), bell + chime, actual IPO price line drops onto the football field | 04, 05 | Must |
| 07 | Changes | S-1 vs S-1/A diff table: changed rows highlighted, tie-out failures in red, rows open sources | 03 | Must |
| 08 | Peer review | Peer cards with reason, citations, Approve / Reject (optional reason) | 03 | Must |
| 09 | Setup & progress feed | Setup form with three example chips; progress feed with stages and agent orb (fixture replay, then SSE) | 02 | Must |
| 10 | API wiring | Switch to the deployed API via `NEXT_PUBLIC_API_URL`; SSE drives the progress feed | backend deployed | Must |
| 11 | Polish for video | Walk the demo script, fix states, spacing and timing | all | Must |

Checkpoints (team): 1:15 every screen renders from the fixture · 2:30 first end-to-end run · 3:30 feature freeze · 4:00 video.

Cut order if behind: progress feed animation → peer rejection reasons → Changes tie-out styling details. Never cut: football field, source drawer, export gate.
