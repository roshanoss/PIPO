# PIPO: project context for coding agents

PIPO values a company at IPO and diffs its S-1 against each S-1/A.
Every number must trace to a quoted source passage. Hackathon deadline: 4:30 PM ET today.

Rules:
- The LLM never does arithmetic. Valuation math is plain Python.
- A metric is verified only if its quote exists in the source passage and the number parses from the quote.
- Unverified or ambiguous items go to the review queue with a plain reason.
- Peers must have IPO'd before the target's first S-1 date.
- Do not change anything in shared/ without telling the whole team. Schemas are contracts.
- Work only in your own folder. Small commits straight to main. Pull before you push.
- Never commit secrets. Read keys from environment variables.
- Build the simplest thing that works end to end, then improve it.
- The model provider is Gemini (`GEMINI_API_KEY`). This project does not use an Anthropic key.

Layout: frontend/ (Joey), backend/core (Hide), backend/ingest + peers + valuation (Roshan),
backend/agents (Koushik), shared/ (schemas and fixtures).

`USE_FIXTURES=1` (the default) serves `shared/fixtures/run_demo.json` for ingest, peers, and
valuation until those modules exist. Extraction and diff on `main` are called only when
`USE_FIXTURES=0`.
