# PIPO

PIPO estimates what a company is worth at IPO from recent-IPO peers, and shows what changed between its S-1 and each S-1/A. Every number traces to a quoted passage in the filing. A person approves peers and flagged figures. Nothing exports until that review queue is empty.

Built for equity-capital-markets and IPO advisory teams who have to defend a price range. A wrong range, or a change buried in an amendment, is a number nobody can stand behind.

**Live demo:** https://nycpipo.vercel.app/

The public site walks through a prepared company, so a judge can click the full path without API keys.

![Northwind Ledger price range beside the filed range](docs/readme/valuation.jpg)

*The peer-implied range sits beside the ranges in the S-1 and S-1/A. The real IPO price stays hidden until the review queue is clear.*

![PIPO start screen](docs/readme/setup.jpg)

*Start a backtest from the public site. No API key required.*

## Team

- **Joey** built the interface.
- **Roshan** built filing ingest, peer discovery, and valuation.
- **Koushik** built extraction, the amendment diff, and the shared filing contracts.
- **Hide** built the API, the run orchestrator, the review queue, and the export gate.

## 📊 What you get

- A peer-implied price range, shown next to the range printed in the filing.
- A backtest against the real IPO price when the company has already listed. Before pricing, the range stands on its own.
- Every figure opens the filing passage it came from, with the quote highlighted.
- Changes between the S-1 and each S-1/A, including tie-out failures, in one table.
- Export locked until the review queue is empty. Each resolution records who decided, what they decided, and when.

## 🔒 Why a number is allowed to ship

- The model never does the arithmetic. Valuation math is Python.
- A metric is verified only when its quote is in the source passage and the number parses from that quote.
- Anything unverified or ambiguous goes to the review queue with a plain reason.
- A peer must have listed before the company’s first S-1.
- A failed live step stops the run. It does not quietly substitute another result.

## ▶️ Try the demo

On the live site, or locally with no keys:

1. Start a company in backtest mode. The prepared companies are Northwind Ledger, Inc. and Figma, Inc.
2. Read each proposed peer, then approve or reject it.
3. Open the price range. Click a number to see the highlighted source.
4. Open Changes and read a flagged amendment or a tie-out failure.
5. Choose Export. It stays blocked and shows how many review items are still open.
6. Clear the queue. Export opens, and in a backtest the real IPO price lands on the range.

## 🛠️ Run it yourself

The interface and the API can run separately. The interface, with no API configured, serves the same prepared company as the public demo.

### Interface

From `frontend/`:

```bash
npm install
npm run dev
```

Open http://localhost:3000.

### API

From the repository root, with Python 3.11 or newer:

```bash
pip install -r requirements.txt
cp .env.example .env
uvicorn backend.core.app:app --reload --port 8000
```

http://127.0.0.1:8000/health returns `{"ok": true}`.

`USE_FIXTURES=1` is the default. Ingest, peers, valuation, extraction, and the amendment diff then come from `shared/fixtures/run_demo.json`, through the real API routes. Leave the key fields in `.env` empty for this path.

To point the interface at that API, create `frontend/.env.local`:

```bash
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```

Restart `npm run dev` after changing it.

### A live filing

Set `USE_FIXTURES=0` and provide:

| Variable | Role |
| --- | --- |
| `GEMINI_API_KEY` | Reads filings and proposes metrics and peers. It does not calculate the valuation. |
| `SEC_USER_AGENT` | Contact string sent with EDGAR requests. |
| `MONGODB_URI` | MongoDB Atlas URL (`mongodb://` or `mongodb+srv://`). Runs, filings, passages, metrics, peers, valuations, diffs, review items, and the audit log are stored there. Any other value uses an in-memory store. |
| `COGNEE_API_KEY` and `COGNEE_SERVICE_URL` | Both are required. Stores analyst decisions, such as a rejected peer and the reason, and can pre-flag a similar peer on a later run. |
| `YOUCOM_API_KEY` | Optional web citations for peers. Discovery still runs on EDGAR filings without it. |
| `ARCHIL_API_KEY` and `ARCHIL_REGION` | Optional. With `VALUATION_SANDBOX=archil`, the same valuation program runs in an Archil microVM. The default is a local Python process. |

Copy keys into `.env` only. Do not commit that file.

Create a run:

```bash
curl -s -X POST http://127.0.0.1:8000/runs \
  -H 'content-type: application/json' \
  -d '{"company":"FIG","mode":"backtest"}'
```

`GET /runs/{run_id}` returns the full run once it is ready. `POST /runs/{run_id}/export` returns 409, with the open count, while any review item is open.

## 🔀 How a run moves

Each stage is emitted on `GET /runs/{run_id}/events` for the progress screen.

1. **ingesting.** Read the S-1, each S-1/A, and the prospectus.
2. **peers_proposed.** Propose peers that listed before the S-1.
3. **extracting.** Pull numbers and check each quote against its passage.
4. **valued.** Compute the range in code from verified inputs.
5. **diffed.** Compare the S-1 with each amendment.
6. **review.** Queue every unverified metric, flagged diff, and unapproved peer.
7. **export_ready**, then **exported**, only after the queue is clear.

A person approves or rejects a peer at `POST /peers/{peer_id}/decision`, and resolves a review item at `POST /queue/{item_id}/resolve`. `GET /passages/{passage_id}` is what the source drawer opens.

## Partners

**MongoDB Atlas** is the system of record. It stores runs, filings, passages, metrics, peers, valuations, changes, review items, and the audit log, so every number links back to the exact passage it came from.

**You.com** searches the web during peer discovery. Those citations sit next to each peer's SEC filing, so an analyst can see why that company is a fair comparison.

**Cognee** is the analyst's memory. When someone rejects a peer, the reason is saved. The next run recalls it and flags that peer before anyone spends time on it.

**Archil** runs the valuation math in an isolated microVM when `VALUATION_SANDBOX=archil`. The same program runs either way, so the arithmetic stays in code and out of the model.

## Technical specifications

| Piece | Choice |
| --- | --- |
| Interface | Next.js, in `frontend/`. On Vercel, the project root is `frontend`. |
| API | FastAPI, served by uvicorn from `backend.core.app:app`. |
| Contracts | `shared/schemas.py` and `shared/schemas.ts`. Field names are camelCase and match across both. |
| Data | MongoDB when `MONGODB_URI` is a real MongoDB URL. Otherwise memory. |
| Model | Gemini proposes text. Python checks quotes and does every calculation. |
| Memory | Cognee, only when both the API key and the service URL are set. |
| Valuation sandbox | Local Python by default. `VALUATION_SANDBOX=archil` runs the same program in an Archil microVM. |

## Repository map

| Path | What it owns |
| --- | --- |
| `frontend/` | The analyst workspace: setup, progress, peers, valuation, changes, review, and the source drawer. |
| `backend/core/` | The API, run stages, review queue, export gate, MongoDB store, and Cognee memory. |
| `backend/ingest/` | SEC filings. |
| `backend/peers/` | Peer discovery. |
| `backend/valuation/` | Valuation math. |
| `backend/agents/` | Metric extraction and the S-1 versus S-1/A diff. |
| `shared/` | Schemas and the prepared demo fixture. |

## 🗽 Hackathon

Agentic Finance Hack, New York, December 5, 2026. Prompt: build finance agents that can act safely and earn trust.
