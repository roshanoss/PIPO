# Unit 11: Polish for video (motion pass)

Backend wiring (unit 10) is blocked on `GET /runs/{id}`, so the motion moments from `ui-context.md` come first. Feature freeze 3:30 PM ET.

## Goal

The demo gets the motion `ui-context.md` promises, without delaying any number:

1. Football field bars grow outward on first render (implied bar from its median, filed bars from their centre), rows staggered 60ms.
2. Reveal: the actual IPO price line drops in from above; a bell swings next to the result line and a short chime plays.
3. Export unlock: a border beam circles the Export button when the queue reaches zero (until exported).

## Design

- Bar grow: `scaleX` 0 → 1, 600ms ease-out-expo (`cubic-bezier(0.16, 1, 0.3, 1)`), `transform-box: fill-box`, origin at the median (implied) or centre (filed); markers fade in. Labels stay visible the whole time (numbers never wait).
- Actual line: label and line enter from `y: -16`, opacity 0 → 1, 500ms ease-out-expo; the dashed line grows down (`scaleY` from the top).
- Bell: lucide `Bell` (`text-chart-actual`, 16px) as a button before "Actual IPO price", swings once on reveal (rotate 0 → 14 → −10 → 6 → −3 → 0, 900ms, origin top). Clicking it replays the swing and the chime. `aria-label="Play reveal chime"`.
- Chime: Web Audio, two short sine notes (E6 then B6, ~0.6s decay, low gain). It plays automatically on the reveal only if the page has had a user gesture (`navigator.userActivation.hasBeenActive`), once per run per page session; otherwise only on bell click.
- Beam: a 1.5px conic-gradient ring in `brand` circling the primary Export button (2.4s per turn) plus `shadow-glow`. Gone while locked and after export.
- `prefers-reduced-motion: reduce`: no grow, drop, swing or spin; the beam becomes a static ring; the chime still plays (sound, not motion).

## Implementation

- `app/globals.css`: `@keyframes bar-grow`, `.bar-grow`, `@property --beam-angle`, `.beam`, reduced-motion overrides.
- `football-field.tsx`: `Bar` gets `origin` and `delay`; actual overlay uses framer-motion (`useReducedMotion`).
- `lib/chime.ts`: `playChime()` (Web Audio, no assets).
- `valuation-panel.tsx`: `RevealResult` bell button; auto-chime once per run.
- `export-bar.tsx`: wrap the primary button in `.beam` when the queue is clear and not exported.

## Dependencies

- None new (framer-motion already installed).

## Verify when done

- [x] Valuation load: bars grow, labels readable immediately
- [x] Resolve both items, Export button shows the circling beam; after export the beam is gone
- [x] "See the reveal": the line drops in, the bell swings, the chime plays; bell click replays
- [x] Reduced motion: no movement, static ring
- [x] No TypeScript errors, no console errors, `npm run build` passes

## Part 2: 3D view and beUI (Joey asked, 2026-12-05)

- Valuation gets a `2D / 3D` toggle (2D default). `football-field-3d.tsx` (react-three-fiber + drei, loaded with `next/dynamic`, `ssr: false`): glowing bars per range that grow from the median or centre, a white median slab, price ticks on the floor, an actual-price light pillar that drops in on the reveal, slow auto-orbit and drag to orbit. Numbers in 3D are labels only; the caption says sources open in the 2D view.
- beUI (shadcn registry `@beui/*`, copied into `components/motion/`): `confetti` bursts in the chart colours when the reveal appears and on bell click; `text-shimmer` on the active stage label in Progress. beUI's install also rewrote `--success` / `--warning` and added a light `.dark` block in `globals.css`; reverted (PIPO tokens win). Its notification bell (a counter) was not used.
- Production correction (2026-12-05): drei `Html` labels also caused React `removeChild` errors when either 3D canvas unmounted in the optimized build. Both 3D views now use in-canvas drei `Text`, eliminating the extra React DOM roots and the errors. React Three Fiber still emits an upstream `THREE.Clock` deprecation warning; behavior is unaffected.

## Part 3: Agent football field (Joey: "football field, agents playing")

- Progress tab opens with a 3D American football field (`components/run/progress/agent-field-3d.tsx`, lazy-loaded, client only). Each pipeline agent is a player on its own yard line: Reader (ingesting), Scout (peers), Extractor, Valuer, Differ, Analyst (review). On load the ball replays the drive from kickoff, passed in arcs one stage per ~1s, up to `run.stage`; each player lights up and gets a check as the ball reaches it, the current one bounces with a glow ring. At `export_ready` / `exported` the ball reaches the end zone: "Touchdown · export ready" banner and confetti (once per run per page session). Illustrative only: driven by `run.stage`, no numbers.
