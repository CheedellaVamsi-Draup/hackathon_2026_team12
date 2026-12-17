# SourceReady (Team 12)

SourceReady helps product managers decide whether a new data source is worth adding, before
anyone builds it. You give it a source's file, and it says where each column goes, why, and
what to watch out for.

## What you need

- Python 3.12 (`python3.12 --version`)
- Node 22.12 or newer (`node --version`)
- Google Chrome, so the harvestability check can open pages built by scripts (optional)
- macOS or Linux, with `make`. On Windows, use WSL.

You don't need an API key, a database or Draup's VPN. Without them, column mapping uses our rules
instead of AI, and the screen says so.

## Run it

1. Install everything, once:

   ```bash
   make setup
   ```

2. Start the backend, and leave it running:

   ```bash
   make backend
   ```

3. In a second terminal, start the dashboard:

   ```bash
   make frontend
   ```

4. Open http://localhost:5173.

## Check if a source can be collected

This is step 1 and the home page.

1. Open a saved example, or paste a link to a file or a page that lists people and click
   **Check source**. Checking a link needs the internet; the saved examples don't.
2. Read the result: Easy, Medium, Blocked or Could not check, with the reason and six checks.
3. Click **Continue to column mapping**. If the source needs approval, tick the box first.

The API is described in [docs/harvestability-api.md](docs/harvestability-api.md).

## Try the column mapping

1. Open step 2, **Column mapping**, and click **Try the Texas example**. It is a licence file with 23 columns and invented people.
2. Check each column: **Approve**, **Not needed** or **Change**. The unclear ones come first.
3. Click **Approve mapping**. The app saves it and writes the ticket text for you to copy.

The line at the top says whether AI or our rules did the mapping. You can also upload your own CSV. Approved mappings are saved in `backend/data/approved/` on
your computer.

### Turn on the AI mapping (optional)

One Claude call reads the column names and up to 10 rows, and suggests where each column goes. The AI
key is read from Draup's AWS account, so you only need temporary AWS access.

1. Copy the settings file:

   ```bash
   cp backend/.env.example backend/.env
   ```

2. Run the Jenkins job **SSMAccess**. It emails temporary AWS keys. Copy the email, then run `make aws-keys` (Mac),
   or paste them into `backend/.env` yourself.
   Never commit this file.
3. Restart `make backend`.

If the AI can't be reached, the app uses our rules and shows why. Emails, phone numbers and house
numbers are hidden before anything is sent to the AI, but names are not. Use invented people for demos.

To use the API without the dashboard (docs at http://localhost:8000/docs):

```bash
curl -s --data-binary @your_file.csv http://localhost:8000/api/mapping | python3 -m json.tool
```

To check the mapping against the one we made by hand, and harvestability on made-up sites:

```bash
make check
```

To check it, run `make test-ai`. It lists anything missing, then makes one real AI call on invented data.

## If something goes wrong

| Problem | Fix |
|---|---|
| `python3.12: command not found` | Install Python 3.12, then run `make setup` again |
| `address already in use` | Close whatever is using port 8000 or 5173, then start again |
| The dashboard opens but shows an error | Check that `make backend` is still running |

## What works today

| Part | Status |
|---|---|
| Column mapping for profiles: screen, API and ticket text | Works with our rules |
| Column mapping with AI | Connected, not yet tested with a live AI call |
| Harvestability for profiles: screen and API | Works |
| Value addition, recommendation | Not built yet |

## How the pieces fit

```
backend/app/schemas.py      the API contract (Pydantic models)
backend/app/main.py         the routes, all under /api
backend/app/ai_mapping/     the AI column mapping; adapter.py connects it to the screen
backend/app/mapping/        the rules used when AI isn't available, and the file checks
backend/app/harvest/        the harvestability check
backend/app/mock_data/      JSON the routes return until the real source is wired in
frontend/src/lib/types.ts   the same contract in TypeScript
frontend/src/lib/api.ts     one typed function per endpoint
frontend/src/pages/         one file per screen
frontend/src/components/    Draup platform look-alikes: Navbar, Panel, KeyMetrics, Tag, ...
frontend/src/index.css      ADS colours, type scale, radii and shadows (Tailwind theme tokens)
```

## Adding a feature

1. Add the response model to `backend/app/schemas.py` and the matching type to
   `frontend/src/lib/types.ts`.
2. Add a route in `backend/app/main.py` that returns mock JSON from `mock_data/`.
3. Add a function to `frontend/src/lib/api.ts` and build the page against it.
4. Replace the mock with the real source (Trino, an LLM call, ...) without changing the
   response model.

Steps 2 and 3 can happen in parallel once step 1 is agreed, so the frontend never waits
on the backend.

## Looking like Draup

`frontend/src/index.css` carries the ADS (Aesir Design System) tokens, copied from the ADS
Storybook at http://storybook.draup.technology: the colour palette, the named text, surface
and border colours, the Inter type scale (body text is 14px), radii and shadows. Use those
classes (`text-action`, `bg-surface`, `border-line`, `text-h1`, ...) rather than Tailwind's
default colours, and the demo will match the app.

The page shell copies the platform too: the top navbar (logo, tabs, "Search Draup" with
⌘K, AI and help icons, avatar), the lavender-header tables and the headline-number cards,
measured from the ADS Storybook. They live in `frontend/src/components/`. For a component
that isn't there yet, open it in the Storybook and copy its look.

The logo is `frontend/public/draup-logo.svg`, copied from the ADS Storybook. If the file goes
missing, the navbar falls back to a text wordmark.
