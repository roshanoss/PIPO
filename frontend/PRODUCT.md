# Product

> Derived from `context/project-overview.md` and `context/ui-context.md`; those files win on any conflict. Visual rules live in `context/ui-context.md` (acts as DESIGN.md).

## Register

product

## Users

Hackathon judges at Agentic Finance Hack watching a 90-second demo on a shared laptop screen, standing in for equity-capital-markets analysts. They want to see, fast, whether an agent's IPO valuation can be trusted: where each number came from, what changed between filings, and that nothing exports until a human has reviewed it.

## Product Purpose

PIPO estimates a company's IPO value from recent-IPO peers and shows what changed between its S-1 and every S-1/A, with every number traced to a highlighted source passage. A human approves peers and flagged numbers; export is locked until the review queue is empty. Success: the demo script runs end to end and a judge believes the numbers.

## Brand Personality

Precise, calm, cinematic. A dark finance console where numbers stay crisp and still, and motion carries the drama only at meaningful moments (agent working, source revealed, queue cleared, real IPO price dropping in). Confidence comes from traceability, not decoration.

## Anti-references

- Neon crypto dashboards: multiple glowing hues, glow on body text, gradients behind tables.
- Generic SaaS admin templates and default shadcn look.
- 3D, light theme, mobile layouts (out of scope).
- Animation that delays reading a number.

## Design Principles

1. Every number is evidence: clickable, sourced, never decorative.
2. Show trust state explicitly: verified, needs review, tie-out failure, each with text, not color alone.
3. One accent, used for meaning; glow only for agent activity and the reveal.
4. Quiet surfaces, loud moments: restraint everywhere except the five demo beats.
5. Built for a 1280px screen share: legible at a glance from across a room.

## Accessibility & Inclusion

WCAG AA contrast for text. Status never by color alone. Respect `prefers-reduced-motion` (instant state changes). Sound only after a user click.
