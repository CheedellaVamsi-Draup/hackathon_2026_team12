# DPD source mapper (Hackathon 2026, team 12)

Upload a new profile source as a **CSV**. The API reads the header and the first 20 rows and
proposes which DPD columns each source column fills, and how. Today an engineer writes that
mapping by hand for every source (`CmsSchemaCorrection.mapper_dict()` and the other mapping
classes in `Draup/draup_etl`).

- [1. Run the backend](#1-run-the-backend)
- [2. For frontend developers: the API](#2-for-frontend-developers-the-api)
- [3. Command line (no server)](#3-command-line-no-server)
- [4. How it works](#4-how-it-works)

---

## 1. Run the backend

You need Python 3.12 and [uv](https://docs.astral.sh/uv/) (`brew install uv`).

```bash
git clone https://github.com/CheedellaVamsi-Draup/hackathon_2026_team12.git
cd hackathon_2026_team12

uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt

cp .env.example .env        # then fill in the AWS credentials (below)
```

**`.env`** (git-ignored, never commit it) holds temporary AWS credentials that can read SSM.
The Claude API key itself is read from SSM, so nobody needs their own key.

```
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
AWS_SESSION_TOKEN=...
AWS_DEFAULT_REGION=us-east-2
```

Get them from the Jenkins job **Devops > AWS-TemporaryAccess > SSMAccess**. They expire: when
every call starts failing with a 500 that mentions credentials or an expired token, get new
ones and restart the server.

**Start the server:**

```bash
.venv/bin/uvicorn app.main:app --port 8000                  # only this machine
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000   # reachable from other machines on the network
```

Check it: `curl -s localhost:8000/health` should return
`{"status":"ok","dpd_columns":50,"model":"claude-sonnet-5-5"}`.

Interactive API docs (try every endpoint from the browser): **http://localhost:8000/docs**

If port 8000 is taken (`address already in use`), stop the other server or use `--port 8001`.

---

## 2. For frontend developers: the API

Base URL: `http://localhost:8000` (or `http://<backend machine IP>:8000` when the server runs
with `--host 0.0.0.0`). CORS is open to any origin by default, so a dev server on another port
(`localhost:3000`, `localhost:5173`, ...) can call it directly. To restrict it, set
`CORS_ALLOW_ORIGINS=http://localhost:3000,http://localhost:5173` in the backend's `.env`.

### Endpoints

| Method | Path | Body | Returns |
|---|---|---|---|
| `POST` | `/map/csv` | `multipart/form-data`: `file` (the CSV, required), `source_name` (text, optional; defaults to the file name) | the mapping |
| `POST` | `/map` | JSON: `{"source_name": "...", "sample_rows": [{...}, ...]}` (1 to 20 rows) | the mapping |
| `GET` | `/dpd-columns` | none | the 50 DPD target columns: type, group, description, struct fields |
| `GET` | `/health` | none | `{"status": "ok", "dpd_columns": 50, "model": "claude-sonnet-5-5"}` |

**A mapping call takes about 15-20 seconds** (one Claude call). Show a loading state, and
don't set a client timeout below 60 seconds.

### Upload a CSV from the browser

```js
async function mapCsv(file, sourceName) {
  const form = new FormData();
  form.append("file", file);                         // a File from <input type="file" accept=".csv">
  if (sourceName) form.append("source_name", sourceName);

  const res = await fetch("http://localhost:8000/map/csv", { method: "POST", body: form });
  // Don't set Content-Type yourself: the browser adds the multipart boundary.
  const body = await res.json();
  if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail));
  return body;                                       // MapResponse, below
}
```

### The same with curl

```bash
curl -s -X POST localhost:8000/map/csv \
  -F file=@examples/acme_people.csv \
  -F source_name=acme_people
```

Add `| python3 -m json.tool` to any curl here to pretty-print the JSON in the terminal; it only
formats the output and changes nothing in the request or response.

### Response (`MapResponse`)

```ts
type MapResponse = {
  source_name: string;
  model: string;                        // "claude-sonnet-5-5", or "fallback-rules"
  method: "ai" | "ai+rules" | "rules"; // see "Fallback rules" below; show it on screen
  method_note: string;                  // why the rules were used, when they were
  mappings: ColumnMapping[];            // one per DPD column the source fills
  unmapped_source_fields: { source_field: string; reason: string }[];
  unfilled_dpd_columns: string[];       // DPD columns nothing in the source fills
  needs_review: string[];               // dpd_column values a person should check (confidence < 0.7)
  dropped: string[];                    // invalid proposals the API removed, with why
  mapper_dict: string;                  // Python draft for etl-framework (show in a code block)
  data_checks: {                        // checks on the whole file (up to 50,000 rows), every method
    rows_checked: number;
    warnings: string[];                 // e.g. "5% of the names look like businesses..."
    missing_core: string[];             // of Name, Current job title, Current company, Location
    unique_key: string[];               // column(s) unique in every row: candidate key
  } | null;
};

type ColumnMapping = {
  dpd_column: string;                   // a DPD column name from GET /dpd-columns
  source_fields: string[];              // CSV column(s) it comes from; dotted path for nested values
  transform: "direct" | "nested_path" | "array_of_struct" | "struct" | "split_string"
           | "wrap_in_array" | "combine_fields" | "parse_date" | "other";
  sub_fields: { dpd_field: string; source_field: string }[];  // for array_of_struct / struct
  notes: string;                        // how to transform, e.g. "split on ', '"
  confidence: number;                   // 0 to 1
  reason: string;                       // one sentence on why
  method: "ai" | "rules";               // who proposed this row: tag "rules" rows in the table
};
```

A real response for `examples/acme_people.csv`, shortened:

```json
{
  "source_name": "acme_people",
  "model": "claude-sonnet-5-5",
  "mappings": [
    {"dpd_column": "fullName", "source_fields": ["full_name"], "transform": "direct",
     "sub_fields": [], "notes": "", "confidence": 0.98, "reason": "full_name holds person names."},
    {"dpd_column": "skills", "source_fields": ["skills_csv"], "transform": "split_string",
     "sub_fields": [], "notes": "Split on comma and trim whitespace.", "confidence": 0.97,
     "reason": "Comma-separated skills string."},
    {"dpd_column": "currentPositions", "source_fields": ["jobs"], "transform": "array_of_struct",
     "sub_fields": [
       {"dpd_field": "companyName", "source_field": "employer"},
       {"dpd_field": "title", "source_field": "role"},
       {"dpd_field": "i18nStartDate", "source_field": "from"},
       {"dpd_field": "i18nEndDate", "source_field": "to"}
     ],
     "notes": "One list of all jobs; pipeline splits current vs past by null end date.",
     "confidence": 0.93, "reason": "jobs lists employer/role with from/to, to null for current roles."}
  ],
  "unmapped_source_fields": [
    {"source_field": "person_id", "reason": "Internal source id; not a LinkedIn URN or other DPD key."},
    {"source_field": "internal_score", "reason": "Internal vendor score with no DPD column."}
  ],
  "unfilled_dpd_columns": ["cb_url", "doximity_url", "google_scholar_link", "..."],
  "needs_review": ["raw_headline", "raw_summary"],
  "dropped": [],
  "mapper_dict": "mapper_dict = {\n    \"publicLink\": \"linkedin_profile\",\n    ...\n}"
}
```

Suggested UI: a table of `mappings` (DPD column, source field(s), transform, confidence), with
`sub_fields` expandable under each row and rows in `needs_review` highlighted. Then lists of
`unmapped_source_fields` and `unfilled_dpd_columns`, and `mapper_dict` in a copyable code block.
`GET /dpd-columns` gives the description of each DPD column for tooltips.

### Errors

Every error is JSON with a `detail` field.

| Status | When | `detail` |
|---|---|---|
| 422 | Bad input: empty CSV, no header, no file, more than 20 rows on `/map` | a string, or FastAPI's list of field errors |
| 429 | Claude rate limit | a string; retry after a short wait |
| 500 | AWS credentials missing or expired, or the API key rejected | a string mentioning credentials |
| 502 | Claude's reply was unusable (cut off, declined, not JSON) or the Claude API failed | a string |
| 503 | The Claude API could not be reached | a string |

### CSV format the API accepts

- The first row is the header (column names).
- The first 20 data rows are used; the rest are ignored.
- A blank cell means no value.
- A cell holding JSON is read as a nested list or object, so a field such as job history can be
  one column: `"[{""employer"": ""Acme"", ""role"": ""CTO"", ""from"": ""2020-01"", ""to"": null}]"`.
- UTF-8, with or without the Excel BOM.

`examples/acme_people.csv` is a complete 20-row example (synthetic people, no real data).

---

## 3. Command line (no server)

```bash
.venv/bin/python map_csv.py examples/acme_people.csv
.venv/bin/python map_csv.py my_source.csv --source-name zoominfo --out out/zoominfo.json
```

Prints the mapping as a table and writes the full JSON response to `out/<csv name>_mapping.json`.

Tests (fake model, no AWS, no cost): `.venv/bin/python -m pytest -q`

### Accuracy against the existing vendors

`eval/` scores the mapper against the mappings engineers wrote by hand in `Draup/draup_etl`,
on real rows of each vendor's raw input.

```bash
.venv/bin/python eval/run_eval.py --input schema --seen-as hide   # all 7 vendors, names and types only
.venv/bin/python eval/fetch_samples.py      # real sample rows from S3 -> eval/inputs/ (git-ignored)
.venv/bin/python eval/run_eval.py --input rows                    # CMS and CoreSignal on real rows
.venv/bin/python eval/run_eval.py cms --runs 1 --seen-as hide
.venv/bin/python eval/run_eval.py --rescore eval/results/<time>   # score saved answers again, no Claude calls
```

Two kinds of input:
- `schema` (`eval/schemas/<vendor>.json`): each vendor's column names, types and the fields inside
  its list and object columns, taken from the vendor's code (and, for CMS and CoreSignal, from the
  structure of their real files). No data. All 7 vendors: CMS, CoreSignal, B2B, Crunchbase,
  Doximity, Google Scholar, Healthgrades.
- `rows` (`eval/inputs/<vendor>.csv`): real sample rows, so Claude also sees values and the
  fallback rules can run. CMS and CoreSignal only (the others are read from Mongo).

The API accepts the same thing: `POST /map` with `columns` (each with `name`, `type`, and
`fields` for nested ones) and no `sample_rows` maps from names and types alone.

- `eval/answer_keys/<vendor>.json`: the hand mapping, written from the vendor's code, with the
  line it comes from.
- Scored as (DPD column, source column) pairs (precision, recall, F1) and as fields inside
  structs, for Claude alone, Claude + rules (what the API returns) and the rules alone.
- `seen_as` examples in the catalog were written from these same mappings, so `hide` removes
  the vendor's own names from the prompt (the honest number); `keep` leaves them in.
- `eval/inputs/` holds real records (names, LinkedIn data): it is git-ignored, never commit it.

Real rows are available here for CMS (the national file) and CoreSignal (raw member records).
Doximity, Healthgrades and Google Scholar are read from Mongo harvests, Crunchbase's S3 copies are
archived, and B2B's dump path is set in the Airflow DAG: to score them on rows too, put a CSV of
their raw records at `eval/inputs/<vendor>.csv`.

---

## 4. How it works

One call to Claude Sonnet 5.5 (`claude-sonnet-5-5`):
- The API key comes from the SSM parameter `/llm/bigdata-api-keys` (the key Draup's LLM wrapper
  uses), read with the AWS credentials in `.env`. It is a Claude Platform on AWS key, so the call
  goes through the SDK's `AnthropicAWS` client in the `bigdata` workspace.
- The DPD column catalog (`config/dpd_columns.yaml`) goes in the system prompt, and the CSV's
  columns and sample rows go in the user message. Structured outputs force the reply into a
  fixed JSON shape, and `dpd_column` must be one of the catalog's columns.
- The API then checks every proposal against the catalog and the sample data, and removes (and
  lists in `dropped`) any that name a column or field that doesn't exist.

Only columns a source fills **directly** are targets. Columns the pipeline derives later
(location/company/skill synon, job role, model outputs, `executive_category`, `profile_id`,
`source_info`, ...) are listed under `derived_columns_excluded` and are never proposed.

### Fallback rules

`app/fallback/` holds rules that map columns with no AI, from each column's name and the kind
of values in it (from `fallback-rules/`, with their targets renamed to DPD column names). They
run on every request, on the whole uploaded CSV, and are used in two cases:

| Case | What happens | `method` |
|---|---|---|
| Claude can't be used: AWS credentials missing or expired, API error, unusable reply | The rules map every column | `rules` |
| Claude maps a DPD column with confidence below 0.7, and the rules map the same DPD column with a higher confidence | The rules' mapping replaces Claude's for that column, and the row's `method` is `rules` | `ai+rules` |
| Otherwise | Claude's mappings are kept | `ai` |

Bad input (empty file, no header) still returns 422 and never reaches either.

The rules also produce `data_checks` in every case: rows with too many or too few values, names
that look like businesses, a candidate unique key, and missing core columns.

The rules' limits: they know 17 targets (Claude knows all 50 DPD columns), read flat values only
(a column of JSON lists such as job history is left to Claude or a person), and read column
names in English. Their targets, name patterns and skip list are in
`app/fallback/targets/profile.json`; `LOW_SCORE` in `app/mapper.py` sets the 0.7 threshold.

The model, SSM parameter and workspace are constants at the top of `app/llm_mapper.py`.

```
map_csv.py                command line: CSV in, mapping out
config/dpd_columns.yaml   DPD target columns: type, meaning, struct fields, names earlier sources used
app/main.py               FastAPI: /map/csv, /map, /dpd-columns, /health (+ CORS)
app/llm_mapper.py         the single Claude call (key from SSM, prompt, JSON schema)
app/csv_input.py          reads a CSV into a request
app/mapper.py             checks the proposal, merges in the fallback rules, lists unmapped / unfilled
app/fallback/             the fallback rules (engine, profiler, targets) and the converter to our format
app/schemas.py            request / response models
app/catalog.py            loads the YAML
app/__init__.py           loads .env
examples/                 a synthetic 20-row source as CSV and as JSON
tests/test_api.py         tests with a fake model
```
