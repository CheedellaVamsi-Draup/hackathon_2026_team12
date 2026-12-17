# Gapzilla (Team 12)

**It eats talent gaps for breakfast.**

**Idea:** find where Draup has too few profiles, find a source that can fill the gap, and decide if it is worth
adding, before anyone builds it. We first submitted the idea as SourceReady.

**Team:** Harshita R Vastrad, Cheedella Vamsi Kishore, Vinod Kumar, Chetan L

## The problem

Draup has few profiles for some jobs and places, such as frontline workers. That affects the talent pool, and also
the estimates built on it. Finding a new source today means many searches by the data and product teams, a wait for
the harvesting team to say if it can be collected, and then mapping its columns by hand.

## What it does

A product manager chooses the gap and approves. Gapzilla does the steps in between, and nobody uploads the same data twice:

1. **Find a source**: pick one of 70 countries and see which job families miss the most people. A team of AI agents
   then searches for sources: four scouts search, an analyst opens each source, a team lead decides, and a harvester
   checks that it can be collected. You can also pick a source we have already researched.
2. **Collection check**: can we collect it, and what is the best way?
3. **Column mapping**: where does each column go in Draup? You approve the suggestions.
4. **Decision**: add it, maybe or skip it, with the reasons, who we would add and what each profile would have. One
   button then creates the Jira ticket, or opens it filled in.

Gapzilla stops at the ticket. Engineers still load the data, and a person still reads the source's terms of use.

## The impact

| Today | With Gapzilla |
|---|---|
| People look for gaps one search at a time | Gaps are ranked by how many people are missing |
| People search the web for sources by hand | Agents search and check sources. One saved run made 43 searches and shortlisted 1 of 54 sources in just over 5 minutes |
| A source waits in a queue to learn if it can be collected | A first answer on the spot, with the best way to collect it |
| Columns are mapped by hand | Columns are suggested, and a person approves them |
| Problems show up after the work has started | Problems show up before anyone builds |

## What you need

- Python 3.12 (`python3.12 --version`)
- Node 22.12 or newer (`node --version`)
- Google Chrome, so the collection check can open pages built by scripts (optional)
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

## Try it without keys or internet

1. Open **Collection check** and click the saved example **Texas licences**.
2. Tick the approval box and click **Continue to column mapping**. The sample has invented people.
3. Click **Approve all suggestions**, decide what is left, and click **Approve mapping**.
4. Click **Continue to the decision**.

To see the agents' work without keys, open **Find a source**, choose **United States of America** and
**HVAC Service & Maintenance**, and open a saved run.

## Try it on a real source

1. Open http://localhost:5173, say who you need, and click **Check this source** on a result. Or paste a link in **Collection check**.
2. Click **Continue**. The app takes a sample from the source itself: the first rows of a file, the data behind a
   page, or, for a website, everything on six people's own pages (up to 40 people when there is only a list). It only opens what the site allows bots to open. For anything
   else, add a CSV once and the next steps use it too.
3. Approve the mapping and continue to the decision.

Approved mappings are saved in `backend/data/approved/` on your computer. The harvestability API is described in
[docs/harvestability-api.md](docs/harvestability-api.md).

### Check a website from Chrome (optional)

The `extension/` folder is a Chrome extension. On any website, click its icon and press **Check this page** to see if we can harvest it.

1. Keep `make backend` and `make frontend` running.
2. Open `chrome://extensions` in Chrome and turn on **Developer mode** (top right).
3. Press **Load unpacked** and choose the `extension` folder.
4. Pin Gapzilla from the puzzle icon, so it is always one click away.

It sends only the link of the page, and only when you press the button. It sees what our harvester would see, not what you see when signed in.

### Turn on the AI (optional)

Claude finds sources, reads pages and suggests where each column goes. The AI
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

### Compare with Draup's real profiles (optional, not used by the dashboard now)

The comparison is not a step in the dashboard, but `POST /api/impact` and `POST /api/value` still work.

This needs access to Draup's Trino through your own `bigdata_ops` settings and SSH key.

1. Ask the big data team for the table name, and set `DRAUP_PROFILES_TABLE` in `backend/.env`.
2. Run this in a third terminal, and leave it running:

   ```bash
   make trino
   ```

   Then count Draup's profiles once, with the connection open. It takes about 4 minutes and is kept on your computer only:

   ```bash
   make summary
   ```

   `/api/impact` uses these counts to show how Draup would grow, in seconds. Run it again about once a month.

3. Restart `make backend`.

Only names and lines of work are sent, to Draup's own Trino, and nothing is written there.

To use the API without the dashboard (docs at http://localhost:8000/docs):

```bash
curl -s --data-binary @your_file.csv http://localhost:8000/api/mapping | python3 -m json.tool
```

To run all the checks on invented data:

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

| Part | Needs |
|---|---|
| Gap numbers for 70 countries | Nothing. They were measured on 17 December 2026 and saved |
| Agent team | AI keys. A new run takes about 5 to 20 minutes. Saved runs need nothing |
| Collection check | Internet. AI keys and Chrome make it better |
| Column mapping | Nothing. AI keys make it better |
| Decision | Nothing. It uses plain rules |
| Jira ticket | The `JIRA_` settings in `backend/.env` |
| Chrome extension | The backend and the dashboard running |

## How the pieces fit

```
backend/app/schemas.py      the API contract (Pydantic models)
backend/app/main.py         the routes, all under /api
backend/app/ai_mapping/     the AI column mapping; adapter.py connects it to the screen
backend/app/mapping/        the rules used when AI isn't available, and the file checks
backend/app/discover/       ranks the gaps and finds sources; agents/ is the agent team
backend/app/gap_data/       the saved gap numbers, one file per country
backend/app/agent_store/    finished agent runs, so they can be opened again
backend/app/page_cache.py   keeps slow answers, so the same question is quick the next time
backend/app/harvest/        the collection check, and the sample it passes on
backend/app/value/          compares a source with Draup's profiles; the dashboard does not use it now
backend/app/mock_data/      JSON the routes return until the real source is wired in
frontend/src/lib/types.ts   the same contract in TypeScript
frontend/src/lib/api.ts     one typed function per endpoint
frontend/src/lib/journey.tsx  the one source that is carried through the steps
frontend/src/pages/         one file per screen
frontend/src/components/    shared pieces: Flow, GapFinder, AgentTeam, Combobox, ui, ...
extension/                  the Chrome extension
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

## How it looks

The app is one guided flow with four steps and no top menu. `frontend/src/components/Flow.tsx` shows the steps.

The colours, text sizes, corners and shadows are in `frontend/src/index.css`: a quiet, neutral palette with one
indigo for actions. Use those classes (`text-heading`, `bg-surface`, `border-line`, `text-h1`, ...) rather than
Tailwind's default colours. Build pages from the pieces in `frontend/src/components/ui.tsx`.
