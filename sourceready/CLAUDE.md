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
- Style with Tailwind classes built from the ADS (Draup design system) tokens in
  `frontend/src/index.css`. Prefer the semantic ones: `text-heading`, `text-body`,
  `text-muted`, `text-action`, `bg-page`, `bg-surface`, `hover:bg-surface-hover`,
  `border-line`, `focus:border-focus`. Then the ADS scales (`primary-*`, `neutral-*`,
  `success-*`, `error-*`, `warning-*`, `information-*`, `secondary-*`). Type sizes are
  `text-h1`..`text-h4`, `text-general` (14px body), `text-small` and `text-tiny`; radii are
  `rounded-sm`/`md`/`lg`; shadows are `shadow-low`/`mid`/`high`. Don't use Tailwind's
  default colours (`gray-*`, `blue-*`, ...) or hard-coded hex values in components.
- Pages should look like the Draup platform. Build them from `frontend/src/components/`:
  `Navbar` (top bar; add a tab to `NAV_TABS`), and in `ui.tsx` `Panel` (white bordered
  card), `SectionTitle`, `KeyMetrics` (headline-number row with spot icons), `Tag` and
  `StateMessage`. Tables follow the platform pattern in `pages/CompaniesPage.tsx`: lavender
  `bg-table-head` header, 44px header row, 56px rows, `border-divider` lines. Icons come from
  `lucide-react`. For anything else, copy the component's look from the ADS Storybook.
- Every page handles loading, error and empty states, and works at phone width.

## Running and checking

- `make backend` and `make frontend` (or the `backend` and `frontend` entries in
  `.claude/launch.json`). Both reload on save.
- After a UI change, open http://localhost:5173 in the browser pane and look at it before
  saying it works.
- `cd frontend && npm run build` type-checks; `npm run lint` lints.
