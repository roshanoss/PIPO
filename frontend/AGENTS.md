## Application Building Context (frontend/)

This file lives in `frontend/` of the team repo `pipo/`. First read the team's root `AGENTS.md` if it exists (it may not be on main yet), then read these files in order before implementing or making any architectural decision:

1. `context/project-overview.md` — product definition, goals, features, and scope
2. `context/architecture.md` — system structure, boundaries, storage model, and invariants
3. `context/backend-status.md` — what the backend has shipped; read-only watch list
4. `context/ui-context.md` — theme, colors, typography, and component conventions
5. `context/code-standards.md` — implementation rules and conventions
6. `context/ai-workflow-rules.md` — development workflow, scoping rules, and delivery approach
7. `context/progress-tracker.md` — current phase, completed work, open questions, and next steps

The data contract is `../shared/schemas.ts` and the fixture is `../shared/fixtures/run_demo.json`. You may read `shared/` and `backend/` to understand shapes and behavior, but never edit them; if the contract needs to change, tell the team. After every `git pull`, update `context/backend-status.md`.

Work only inside `frontend/`. Update `context/progress-tracker.md` after each meaningful implementation change. If implementation changes the architecture, scope, or standards documented in the context files, update the relevant file before continuing.

## Framework Notes (from create-next-app)

The blocks below are written by `next dev` and re-added if removed; keep them.

<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

<!-- BEGIN:nextjs-agent-upgrade -->

## Next.js upgrade reminders

Upgrade reminders emitted by this project's installed Next.js CLI during `next dev` or `next build` are part of the `experimental.agentUpgrade` workflow. Follow these reminders' instructions while respecting user instructions declining upgrades.

<!-- END:nextjs-agent-upgrade -->
