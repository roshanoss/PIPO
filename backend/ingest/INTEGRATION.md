# Ingest, peers and valuation: integration contract

This document is the hand-off for wiring the ingest, peer-discovery and valuation
packages into the orchestrator. It does not change any shared file.

## Packages

| Package | Entry points | Responsibility |
| --- | --- | --- |
| `backend/ingest` | `resolve_company`, `list_filings`, `ingest_company`, `ingest_filing`, `get_passage`, `cover_and_summary_passages` | Resolve a company on EDGAR, download S-1/S-1/A/424B4, canonicalise HTML, and cut stable passages. |
| `backend/peers` | `discover_peers` | Find 5-8 recently IPO'd peers that priced before the target's first S-1, with citations. |
| `backend/valuation` | `build_peer_inputs`, `build_target_input`, `value`, `value_with_diagnostics`, `value_from_metrics`, `run_valuation` | Turn verified metrics into a trust-safe valuation, locally or in an isolated sandbox. |

All three packages insert the repository root on `sys.path`, matching the existing
`backend/agents` convention. Nothing outside these three directories is modified.

## Directory layout and ownership

Every file in this workstream is inside one of the three feature packages. Teammates
can continue editing `shared/`, `backend/agents/`, `backend/core/` and `frontend/`
without colliding with this work.

```
backend/ingest/                  SEC ingest feature
  _http.py                       cached, rate-limited SEC client
  edgar.py                       ticker/CIK resolution, submissions, filing list, dates
  normalize.py                   shared whitespace/quote helpers
  passages.py                    HTML -> canonical text -> sections -> chunks -> cache
  __init__.py                    public ingest seam
  verify.py                      V0-V5 verification command
  e2e.py                         live ingest -> peers -> extraction -> valuation runner
  requirements.txt               ingest-only dependencies
  tests/                         HTTP, EDGAR, passage, cache and invariant tests
  tests/fixtures/                deterministic EDGAR/S-1/424B4 fixtures

backend/peers/                   peer-discovery feature
  discover.py                    EFTS universe, as-of/SIC filters, confirmation, ranking
  __init__.py                    public peer seam
  tests/                         offline discovery, ordering, citation and failure tests

backend/valuation/               valuation feature
  math.py                        stdlib-only multiple math and net-cash bridge
  inputs.py                      verified-only Metric -> numeric inputs
  run.py                         Pydantic wrapper, diagnostics and CLI
  sandbox.py                     local subprocess and Archil execution paths
  __init__.py                    public valuation seam
  requirements.txt               valuation-only dependencies
  tests/                         golden math, inputs, wrapper, sandbox, fixture drift
  tests/fixtures/                golden payload and fixture checksum pin
```

The shared integration contract is this file. Tests, fixtures and package-specific
requirements sit beside the feature they exercise. The root `requirements.txt` also
lists the runtime packages the deployment image needs (`beautifulsoup4`, `lxml`,
`archil` and `google-genai`); the verification command allows that one file in
addition to the three feature directories.

## Ingest flow

1. `resolve_company("FIG")` accepts a ticker, a company name, or a CIK. The ticker
   index is cached on disk; a name match is exact-first and then fuzzy above a
   conservative threshold. Two companies with the same title raise
   `AmbiguousCompany` rather than silently choosing one.
2. `list_filings(cik, forms=("S-1", "S-1/A", "424B4"), before=None)` merges the
   current EDGAR submissions block with every older page listed in
   `filings.files`, then sorts by filing date ascending.
3. `ingest_company(company, as_of=None, *, persist=None, on_event=None,
   refresh=False, root=None)` returns:

       IngestResult(
         ok=True,
         company={name, cik, ticker, sic, sicDescription, first_s1_date, ...},
         filings=[Filing, ...],
         passages=[Passage, ...],
         warnings=[...],
       )

   On an EDGAR failure it returns `ok=False` with a plain `reason` instead of
   raising. `persist(kind, records)` is called with `("filings", [...])` and
   `("passages", [...])`; the package never opens a database. `on_event(stage,
   message)` feeds a progress stream.
4. `ingest_filing(filing)` downloads one document (for a peer's 424B4, for
   example) and caches the canonical text plus the passage manifest.
5. `get_passage(id, root=None)` reconstructs a passage from the disk manifest, so
   `GET /passages/:id` survives a process restart.

### Passage invariants

* `Passage.text == canonical[charStart:charEnd]` exactly.
* `Filing.id == accession`, and `Passage.id == "<accession>-p0001"` with a
  deterministic sequence.
* Scripts, styles, comment nodes, `ix:hidden` and similar non-visible content are
  removed before canonicalisation.
* Chunks are at most 1200 characters with 150 characters of overlap; cuts prefer
  a sentence boundary and never leave a chunk that is only whitespace.
* Section headings (Prospectus Summary, The Offering, Capitalization, MD&A,
  Financial Statements, and so on) are preserved on the passage so extraction can
  tell a summary from the statements.

## Peer discovery

`discover_peers(target, *, limit=8, as_of=None, persist=None, refresh=False)`
returns `{ok, peers, excluded, warnings, filings}`.

* The candidate universe is EDGAR full-text search for form `424B4` in the
  inclusive window `[anchor - 24 months, anchor)`, where `anchor` is the target's
  first S-1 date (or `as_of` when supplied).
* A candidate must price strictly before the anchor, carry a ticker, share the
  target's 4-digit SIC (siblings in the same 3-digit group are kept as a second
  tier), and not be a blank-check company.
* Each shortlisted candidate is confirmed against its submissions record; the
  confirmed SIC, not just the search hit, decides the tier. A mismatch removes
  the candidate.
* `decision="proposed"`; a human approves or rejects peers later. Every peer has
  at least its 424B4 citation as a `Citation`, with optional web citations.
* Ranking is an optional enrichment with a deterministic fallback: same SIC tier
  first, then the most recent IPO, then CIK. The enrichment cannot add or remove
  an as-of-valid candidate; it only orders it.

## Input selection

`build_peer_inputs(peer, metrics)` and `build_target_input(company, metrics)`
accept only `verified` metrics with status `ok` or `approved`.

* IPO price and post-IPO shares prefer period `IPO`.
* Revenue, EBITDA and book equity prefer the latest full fiscal year.
* Cash and debt take the latest balance-sheet date.
* Units are normalized with the shared `unit_scale` table. Unknown units,
  non-positive prices/shares/revenue, negative cash/debt, and missing price or
  shares are plain exclusion reasons, never implicit zeros.
* Cash, debt, revenue, EBITDA and book equity are optional at build time. The
  math layer rejects a peer only if the chosen method actually needs the missing
  field. For example, EV / revenue needs cash and debt; price / book does not.

`build_peer_set` returns `(inputs, excluded)`. `value_from_metrics` combines
those exclusions with the math exclusions in its diagnostics, so an analyst can
see why a proposed peer disappeared.

## Valuation math

`backend/valuation/math.py` is standard-library-only. It is executed as a
subprocess on the local path and uploaded into an Archil microVM on the remote
path; neither path imports Pydantic, HTTP clients, or a model client.

Method selection by SIC:

| SIC | Method |
| --- | --- |
| 7370-7379, 3670-3679 | `ev_revenue` |
| 2000-3999, 5200-5999 | `ev_ebitda` |
| 6000-6499 | `price_book` |
| 6500-6599 (REIT), 2830-2839 (biotech), 6770 (SPAC), unknown | `unsupported` with a reason |

The formula is:

    EV_peer    = ipoPrice * postIpoShares + totalDebt - cash
    multiple   = EV_peer / revenue            (or / EBITDA)
    EV_target  = multiple * targetRevenue     (or targetEBITDA)
    equity     = EV_target + targetCash - targetDebt
    price      = equity / targetPostIpoShares

For price / book, `multiple = marketCap / bookEquity` and
`price = multiple * targetBookEquity / targetShares`. The net-cash bridge is
never skipped for an EV method.

At least three peers must remain usable. The range is low / median / high; money
and price outputs are rounded half-up to two decimals. A negative or zero
implied equity price is `unsupported`, not a negative recommendation.

`value(...)` returns a schema-valid `Valuation`. `value_with_diagnostics(...)`
and `value_from_metrics(...)` return `(Valuation, {"excluded": [...]})`; the
`excluded` diagnostics stay outside the shared Pydantic model because the shared
`Valuation` contract has no such field.

## Sandbox

`run_valuation(payload, mode=None)` selects `local` by default or `archil` when
`VALUATION_SANDBOX=archil` / `mode="archil"`.

* Local: `sys.executable` runs `math.py` in a separate process with the payload
  in a temporary file.
* Archil: a `python:3.13` microVM is created once (`pipo-valuation`), `math.py`
  and the payload are uploaded, and `python3 math.py payload.json` runs there.
  A failed run resets the cached sandbox handle so the next attempt recreates it.

Both paths parse the same JSON result and raise `SandboxError` with a safe
message on a non-zero exit or malformed output.

## Verification

    python -m backend.ingest.verify
    python -m backend.ingest.verify --network
    python -m backend.ingest.verify --network --strict-fixture

| Gate | What it proves |
| --- | --- |
| V0 | Commit identity is the required noreply identity; commits ahead of `origin/main` contain no attribution or tool-name deny-list token. |
| V1 | Shared models reject unknown fields, the fixture validates and every quote traces, passage offsets are consistent, and changed paths stay inside the three packages. |
| V2 | Offline ingest produces four filings, exact passage slices, the $33.00 IPO anchor, a working prefilter, `get_passage` round-trip, and a warm cache that makes no network call. |
| V3 | Live EDGAR ingest of FIG (S-1/S-1/A/424B4) with the real IPO price. Skipped without `--network`. |
| V4 | Five as-of-valid offline peers, the golden 3.5/4.0/4.6 math, no model/network imports in valuation, and the shared fixture's known net-cash drift. |
| V5 | Local subprocess math matches in-process math; Archil runs when the key and region are configured. |

A failed gate exits non-zero. The fixture drift is reported as `KNOWN-DRIFT`
because it is in `shared/` and must not be edited here; `--strict-fixture` turns
it into a failure. The fixture SHA-256 is pinned, so any change to the file
fails V4 until the drift analysis is repeated.

### Shared fixture findings (reported, not edited)

`shared/fixtures/run_demo.json` values its target as
`multiple * revenue / shares` without the net-cash bridge. With its own inputs
(revenue $412.6M, cash $187.5M, debt $40.0M, 152.4M shares; multiples 6.81,
8.4, 10.1), the correct prices are **$19.41 / $23.71 / $28.31**; the fixture says
**$18.44 / $22.74 / $27.34**, about **$0.97 per share low**. The fixture also has
no target `total_debt` metric, so it cannot be recomputed from its own metrics
under the trust-safe rule. Peer multiples in the fixture are market cap /
revenue (the three peer inputs have no cash or debt), not EV / revenue.

## Live end-to-end

    python -m backend.ingest.e2e --company FIG --limit 5

The runner ingests the target, extracts verified target metrics from the 424B4,
discovers peers, extracts peer inputs, and values the company. It prints one JSON
report to stdout and progress to stderr. Exit codes: `0` valued, `1` ran but
could not value reliably, `2` missing key or ingest blocked. It never prints the
key. `GEMINI_API_KEY` must be in the environment or the repo-root `.env`.

### RunBundle hand-off

The runner also exposes the live pipeline to the API/orchestrator without going
through the CLI report:

    from backend.ingest.e2e import build_run_bundle

    bundle = build_run_bundle("FIG", run=existing_run)

For an async caller, use `await build_run_bundle_async("FIG", run=existing_run)`;
it runs the blocking pipeline in a worker thread so the SSE event loop is not
held for the roughly 40-second live run.

Pass the caller's `Run` to keep its id, mode and as-of date. The returned
`RunBundle` contains the target filings and passages, the peer 424B4 filings and
passages cited by `valuation.peerMultiples[].inputs`, verified target metrics,
the full live diff output, and open review items. Filings, passages, metrics,
peers, diffs and reviews are all re-keyed with the run id before return, so a
second live run of the same company cannot overwrite the first in `Store`.
An unsupported valuation is a normal bundle with its reason; missing key, failed
ingest, missing verified target metrics, failed diff extraction, or failed peer
discovery raise `LiveRunError` with a safe message and a shell-compatible `code`
(`1` for no target metrics, `2` for a blocked run).

Optional injection points (`fetcher`, `client`, `searcher`, `ranker`,
`diff_extractor`, `peer_notes`, `root`, `on_event`) make the pipeline usable
from tests or a background job without reaching into its globals. Pass
`peer_notes={peer_id: reason}` to preserve "Previously rejected" analyst
context on peer reviews. `limit` is clamped to `3..8`.

## Environment

| Variable | Needed for | Behavior when absent |
| --- | --- | --- |
| `SEC_USER_AGENT` | Live EDGAR | Falls back to a development User-Agent with a contact address. Set a real company/contact in shared environments. |
| `GEMINI_API_KEY` | Extraction and optional peer ranking | Extraction is skipped by the offline tests; the live E2E exits 2. Peer ranking falls back to deterministic order. |
| `YOU_COM_KEY` (or legacy `YOUCOM_API_KEY`) | Optional web citations for peers | Discovery continues with EDGAR citations only. |
| `ARCHIL_API_KEY`, `ARCHIL_REGION` | Remote sandbox | V5 uses the local subprocess path and reports Archil skipped. |
| `PIPO_CACHE_DIR` | Cache location | Uses `backend/ingest/.cache/edgar`; `backend/ingest/.cache/e2e` for the E2E runner. |
| `VALUATION_SANDBOX` | Sandbox selection | `local`; set to `archil` to use the microVM. |

The cache directories are git-ignored. No credential is written to the repository.
