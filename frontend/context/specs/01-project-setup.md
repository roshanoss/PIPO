# Unit 01: Setup & Tokens

## Goal

Create the Next.js app inside `frontend/` of the team repo `pipo/` with Tailwind v4, shadcn/ui initialised, all semantic tokens from `ui-context.md` available as Tailwind utilities, and the three fonts loaded. The home page shows the dark page background, the main container, a serif "PIPO" title, and a token swatch grid used to verify colors and type.

## Design

- Page: `bg-page` (`--bg-base`), full viewport, 32px padding.
- Main container: `bg-surface`, 1px `border-line`, `rounded-2xl`, the soft container shadow from `ui-context.md`, 32px inner padding, fills the viewport minus page padding.
- Inside the container, top-left: "PIPO" in `--font-display` at 40/48, `text-ink`; below it a 15/22 caption in `text-ink-muted`: "IPO workflow agent — design tokens".
- Below the title: a swatch grid (4 columns) with one card per color token. Each card: 48px color block (`rounded-lg`), token name in `--font-mono` 12px, hex value in 12px `text-ink-muted`. Cards use `bg-elevated`, 1px `border-line`, `rounded-xl`.
- Below the swatches: a type specimen showing each step of the type scale in `ui-context.md`, plus one tabular-number row (`$1,234,567.89`, `18.4%`, `4.2x`) right-aligned.
- This page is temporary; unit 09 replaces it with the start page.

## Implementation

### Scaffold without overwriting existing files

`frontend/` already contains Joey's `AGENTS.md` and `context/`, and Next.js also generates an `AGENTS.md`, so do not scaffold into `frontend/` directly.

1. From the repo root, run `npx create-next-app@latest frontend-scaffold` with: TypeScript yes, ESLint yes, Tailwind yes, `src/` directory no, App Router yes, import alias `@/*`.
2. Copy everything from `frontend-scaffold/` into `frontend/` **except** `AGENTS.md` and any file that already exists in `frontend/`.
3. If the generated `AGENTS.md` has Next.js-specific guidance, append it to `frontend/AGENTS.md` under `## Framework Notes (from create-next-app)`.
4. Do not commit `frontend-scaffold/`; Joey deletes it.

### shadcn/ui

1. Run `npx shadcn@latest init` (style: new-york, base color: neutral, CSS variables: yes).
2. Do not add any components yet.
3. shadcn writes its own variables into `app/globals.css`. Keep its variable names (`--background`, `--foreground`, `--primary`, `--border`, `--ring`, etc.) but point every one of them at our tokens (table below), so future shadcn components inherit PIPO's palette automatically.

### Tokens in `app/globals.css`

1. Under `:root`, define every CSS variable from the Colors table in `ui-context.md` with its value, plus `--shadow-container` = `0 1px 2px rgba(28,27,25,0.04), 0 8px 24px rgba(28,27,25,0.04)`.
2. Map shadcn variables to ours:

| shadcn variable | PIPO token |
| --- | --- |
| `--background` | `var(--bg-base)` |
| `--foreground` | `var(--text-primary)` |
| `--card` / `--popover` | `var(--bg-elevated)` |
| `--card-foreground` / `--popover-foreground` | `var(--text-primary)` |
| `--primary` | `var(--accent-primary)` |
| `--primary-foreground` | `var(--accent-on-primary)` |
| `--secondary` / `--muted` / `--accent` | `var(--bg-muted)` |
| `--secondary-foreground` / `--accent-foreground` | `var(--text-primary)` |
| `--muted-foreground` | `var(--text-muted)` |
| `--destructive` | `var(--state-error)` |
| `--border` / `--input` | `var(--border-default)` |
| `--ring` | `var(--border-focus)` |
| `--radius` | `0.75rem` |

3. Dark only: put our tokens under `:root` and remove any separate `.dark` block shadcn generated.
4. In `@theme inline`, expose our tokens as Tailwind colors with these utility names:

| Tailwind color | Token |
| --- | --- |
| `page` | `--bg-base` |
| `surface` | `--bg-surface` |
| `elevated` | `--bg-elevated` |
| `subtle` | `--bg-muted` |
| `hover` | `--bg-hover` |
| `selected` | `--bg-selected` |
| `ink` | `--text-primary` |
| `ink-secondary` | `--text-secondary` |
| `ink-muted` | `--text-muted` |
| `ink-faint` | `--text-faint` |
| `brand` | `--accent-primary` |
| `on-brand` | `--accent-on-primary` |
| `link-underline` | `--accent-link-underline` |
| `line` | `--border-default` |
| `line-subtle` | `--border-subtle` |
| `focus` | `--border-focus` |
| `error`, `error-bg`, `success`, `success-bg`, `warning`, `warning-bg`, `info`, `info-bg` | matching `--state-*` tokens |
| `positive`, `negative` | `--data-positive`, `--data-negative` |
| `chart-1` … `chart-4`, `chart-grid` | matching `--chart-*` tokens |

Also expose `--shadow-container` as `shadow-container`, a `shadow-glow` utility (`0 0 24px var(--accent-glow)`), and the three font variables as `font-display`, `font-sans`, `font-mono`.

### Fonts in `app/layout.tsx`

- Load Inter, Newsreader and JetBrains Mono with `next/font/google`, each with a `variable` (`--font-sans`, `--font-display`, `--font-mono`).
- Apply all three variables on `<html>`; `<body>` uses `font-sans`, `bg-page`, `text-ink`, antialiased.
- Set metadata title to "PIPO".

### Home page `app/page.tsx`

- Server component. Renders the container, title, caption, swatch grid and type specimen described in Design.
- Swatch data is a typed array in the same file (token name + utility class + hex) so each swatch renders through Tailwind classes, not inline styles.

## Dependencies

- next, react, react-dom, typescript, tailwindcss, @tailwindcss/postcss, eslint (installed by create-next-app)
- shadcn CLI init dependencies (class-variance-authority, clsx, tailwind-merge, lucide-react, tw-animate-css — whatever `shadcn init` installs)
- No other packages in this unit.

## Verify when done

- [ ] `frontend/AGENTS.md` and `frontend/context/` are unchanged except for the optional appended Framework Notes section
- [ ] Nothing outside `frontend/` was changed
- [ ] `npm run dev` shows the dark page background, the rounded main surface, and the serif "PIPO" title
- [ ] Every color token in `ui-context.md` appears in the swatch grid and the rendered color matches its hex value
- [ ] Inter, Newsreader and JetBrains Mono render where specified (check in browser dev tools)
- [ ] Numbers in the type specimen use tabular figures and line up when right-aligned
- [ ] No raw hex values or Tailwind palette colors in components (hex values only in `globals.css` and the swatch data)
- [ ] No light-mode or `.dark` toggle styles remain
- [ ] No TypeScript errors
- [ ] No console errors
- [ ] Desktop layout works at 1280px and wider
- [ ] npm run build passes
