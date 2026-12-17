# Hackathon 2026 project

FastAPI backend (`backend/`) and React + Vite + Tailwind frontend (`frontend/`). See README.md
for the layout. This is a 24-hour demo: favour something that works and looks good over
completeness.

## Rules

- The API contract lives in `backend/app/schemas.py`. When it changes, update
  `frontend/src/lib/types.ts` in the same edit.
- Every route is under `/api`. The frontend calls relative `/api/...` paths through
  `frontend/src/lib/api.ts`; never hard-code `localhost:8000` in the frontend.
- New endpoints start by returning JSON from `backend/app/mock_data/`, so the frontend can be
  built before the real data source exists.
- Style with Tailwind classes built from the design tokens in `frontend/src/index.css`
  (a light iris/violet palette). Prefer the semantic ones: `text-heading`, `text-body`,
  `text-muted`, `text-action`, `bg-page`, `bg-surface`, `hover:bg-surface-hover`,
  `border-line`, `focus:border-focus`. Then the scales (`primary-*`, `neutral-*`,
  `success-*`, `error-*`, `warning-*`, `information-*`, `secondary-*`). Type sizes are
  `text-display`, `text-h1`..`text-h4`, `text-general` (14px body), `text-small` and
  `text-tiny`; headings use `font-display`. Radii are `rounded-sm`/`md`/`lg`/`xl` (pills are
  `rounded-full`); shadows are `shadow-low`/`mid`/`high`. Don't use Tailwind's default colours
  (`gray-*`, `blue-*`, ...) or hard-coded hex values in components.
- There is no top bar. The app is one guided flow: `components/Flow.tsx` shows the four steps
  (from `lib/steps.ts`) as a rail on the left at `xl` and as a strip above the page below that.
  Each step page starts with `PageHeader` (step number, question, actions) and ends with
  `NextBar` (the button to the next step). Build pages from `components/ui.tsx` (`Panel`,
  `SectionTitle`, `KeyMetrics`, `Tag`, `LoadingState`, `StateMessage`) and the class strings in
  `components/buttons.ts` (`PRIMARY`, `SECONDARY`, `SMALL`, `INPUT`, `chip()`). Tables use a
  `bg-table-head` header with uppercase small labels and `border-divider` lines. Icons come from
  `lucide-react`.
- Every page handles loading, error and empty states, and works at phone width.

## Running and checking

- `make backend` and `make frontend` (or the `backend` and `frontend` entries in
  `.claude/launch.json`). Both reload on save.
- After a UI change, open http://localhost:5173 in the browser pane and look at it before
  saying it works.
- `cd frontend && npm run build` type-checks; `npm run lint` lints.
