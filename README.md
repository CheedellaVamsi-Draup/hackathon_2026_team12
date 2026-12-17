# DPD source mapper (Hackathon 2026, team 12)

Give it a new profile source as a **CSV** (header + rows). It reads the first 20 rows and proposes
which DPD columns each source column fills, and how. Today an engineer writes that mapping by
hand for every source (`CmsSchemaCorrection.mapper_dict()` and the other mapping classes in
`Draup/draup_etl`).

**v1 method:** one call to Claude Sonnet 5.5 (`claude-sonnet-5-5`).
- The API key comes from the SSM parameter `/llm/bigdata-api-keys` (the key Draup's LLM
  wrapper uses), read with the AWS credentials in `.env`.
- It is a Claude Platform on AWS key, so the call goes through the SDK's `AnthropicAWS` client
  in the `bigdata` workspace. No gateway tunnel is needed.
- The DPD column catalog goes in the system prompt, and the CSV's columns and sample rows go
  in the user message. Structured outputs force the reply into a fixed JSON shape, and
  `dpd_column` is an enum of the catalog, so Claude can't invent a DPD column.
- The service then checks every proposal against the catalog and the sample data before
  returning it.

Only columns a source fills **directly** are targets. Columns the pipeline derives later
(synon location, job role, company synon, model outputs, `executive_category`, `profile_id`,
`source_info`, ...) are listed in `derived_columns_excluded` and are never proposed.

## Setup

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m pytest -q          # tests use a fake model: no AWS, no LLM calls

cp .env.example .env                   # then fill in the AWS credentials
```

`.env` (git-ignored) holds only temporary AWS credentials that can read SSM:
`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`, `AWS_DEFAULT_REGION=us-east-2`.
Get them from the Jenkins job Devops > AWS-TemporaryAccess > SSMAccess. They expire, so
refresh them when calls start failing.

The model, the SSM parameter and the workspace are constants at the top of `app/llm_mapper.py`.

## Run: CSV in, mapping out

```bash
.venv/bin/python map_csv.py examples/acme_people.csv
.venv/bin/python map_csv.py my_source.csv --source-name zoominfo --out out/zoominfo.json
```

It prints the mapping as a table and writes the full JSON response to
`out/<csv name>_mapping.json`.

CSV rules:
- The header row gives the column names. The first 20 data rows are sent (`--rows` to send fewer).
- A blank cell is treated as no value.
- A cell holding JSON (`[{"employer": "Acme", ...}]`) is read as that list or object, so nested
  fields such as job history can be exported into one column.

### Or as an API

```bash
.venv/bin/uvicorn app.main:app --port 8000

curl -s -X POST localhost:8000/map/csv -F file=@examples/acme_people.csv | python3 -m json.tool
curl -s -X POST localhost:8000/map -H 'content-type: application/json' \
  -d @examples/acme_people_request.json | python3 -m json.tool      # same thing as JSON
```

| Endpoint | Input |
|---|---|
| `POST /map/csv` | multipart upload: `file` (the CSV), optional `source_name` (defaults to the file name) |
| `POST /map` | JSON: `{"source_name": "...", "sample_rows": [ {...}, ... ]}` (1-20 rows) |
| `GET /dpd-columns` | the DPD column catalog |
| `GET /health` | status |

## Output

```json
{
  "source_name": "acme_people",
  "model": "claude-sonnet-5-5",
  "mappings": [
    {"dpd_column": "fullName", "source_fields": ["full_name"], "transform": "direct",
     "sub_fields": [], "notes": "", "confidence": 0.98, "reason": "..."},
    {"dpd_column": "skills", "source_fields": ["skills_csv"], "transform": "split_string",
     "sub_fields": [], "notes": "split on ', '", "confidence": 0.97, "reason": "..."},
    {"dpd_column": "currentPositions", "source_fields": ["jobs"], "transform": "array_of_struct",
     "sub_fields": [{"dpd_field": "companyName", "source_field": "employer"},
                    {"dpd_field": "title", "source_field": "role"}],
     "notes": "", "confidence": 0.93, "reason": "..."}
  ],
  "unmapped_source_fields": [{"source_field": "internal_score", "reason": "..."}],
  "unfilled_dpd_columns": ["cb_url", "npi", "..."],
  "needs_review": [],
  "dropped": [],
  "mapper_dict": "mapper_dict = {\n    \"fullName\": \"full_name\",\n    # TODO skills: split_string ...\n}"
}
```

- `transform`: one of `direct`, `nested_path`, `array_of_struct`, `struct`, `split_string`,
  `wrap_in_array`, `combine_fields`, `parse_date`, `other`.
- `sub_fields`: how each field inside a list or object maps to the DPD struct's fields.
- `needs_review`: columns with confidence below 0.7, or with transform `other`.
- `dropped`: proposals removed because they named a DPD column or struct field that doesn't
  exist, or a source field that isn't in the data.
- `mapper_dict`: a draft for etl-framework's `SchemaCorrector`. Direct and nested-path mappings
  are filled in; every other transform is a TODO line for the engineer.

## Layout

```
map_csv.py                command line: CSV in, mapping out
config/dpd_columns.yaml   DPD target columns: type, meaning, struct fields, names earlier sources used
app/llm_mapper.py         the single Claude call (key from SSM, prompt, JSON schema)
app/csv_input.py          reads a CSV into a request
app/mapper.py             checks the proposal, lists unmapped / unfilled, drafts mapper_dict
app/main.py               FastAPI: /map/csv, /map, /dpd-columns, /health
app/schemas.py            request / response models
app/catalog.py            loads the YAML
app/__init__.py           loads .env
examples/                 a synthetic 20-row source as CSV and as JSON
tests/test_api.py         tests with a fake model (no credentials, no cost)
```
