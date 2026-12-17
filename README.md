# DPD source mapper (Hackathon 2026, team 12)

Give it a new profile source's columns and up to 20 sample records. It proposes which
DPD columns each source field fills, and how. Today an engineer writes that mapping by
hand for every source (`CmsSchemaCorrection.mapper_dict()` and the other mapping classes in
`Draup/draup_etl`).

**v1 method:** one call to Claude (`claude-sonnet-5-5`) through **DraupLLMManager** from
`Draup/draup-services` (`draup_packages[llm_manager]`), the wrapper Draup's ETL jobs use. It
reads the Anthropic key from the SSM parameter `/llm/<user>-api-keys` and logs usage under
that user and the process `dpd_source_mapper`, so this service holds no API key of its own.
The DPD column catalog goes in the system prompt, and the source's columns and sample rows
go in the user message. Structured outputs force the reply
into a fixed JSON shape, and `dpd_column` is an enum of the catalog, so Claude can't invent
a DPD column. The service then checks every proposal against the catalog and the sample data
before returning it.

Only columns a source fills **directly** are targets. Columns the pipeline derives later
(synon location, job role, company synon, model outputs, `executive_category`, `profile_id`,
`source_info`, ...) are listed in `derived_columns_excluded` and are never proposed.

## Layout

```
config/dpd_columns.yaml   DPD target columns: type, meaning, struct fields, names earlier sources used
app/main.py               FastAPI: POST /map, GET /dpd-columns, GET /health
app/schemas.py            request / response models
app/llm_mapper.py         the single Claude call through DraupLLMManager (prompt + JSON schema)
app/__init__.py           loads .env
.env.example              template for .env (AWS credentials for SSM, tunnel ports, model settings)
app/mapper.py             checks the proposal, lists unmapped / unfilled, drafts mapper_dict
app/catalog.py            loads the YAML
examples/                 a synthetic 20-row request
tests/test_api.py         API tests with a fake model (no credentials, no cost)
```

## Setup

```bash
# 1. Install. draup_packages comes from Draup/draup-services over GitHub SSH (see requirements.txt
#    for installing from a local checkout instead).
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m pytest -q          # tests use a fake model: no AWS, no LLM calls

# 2. Credentials: copy the template and fill it in. .env is git-ignored.
cp .env.example .env
```

`.env` holds:

| Variable | What |
|---|---|
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN` | Temporary AWS credentials that can read SSM (Jenkins: Devops > AWS-TemporaryAccess > SSMAccess). They expire, so refresh them when calls start failing. |
| `AWS_DEFAULT_REGION`, `AWS_REGION` | `us-east-2` |
| `IS_LOCAL_TUNNEL`, `REDIS_CACHE_PORT`, `DB_PORT` | DraupLLMManager loads its model list from the gateway Redis or DB. Run the SSH tunnel from the `draup_llm_manager` README in draup-services, and set the local ports here. |
| `DPD_MAPPER_MODEL` | default `claude-sonnet-5-5` |
| `DPD_MAPPER_LLM_ENV` | `dev` / `qa` / `prod`: which gateway model library and logs (default `prod`) |
| `DPD_MAPPER_LLM_USER` | the SSM key `/llm/<user>-api-keys` and the user usage is logged under (default `bigdata`) |

`app/__init__.py` loads `.env` on startup. Variables already set in your shell take precedence.

## Run

```bash
.venv/bin/uvicorn app.main:app --reload --port 8000
curl -s localhost:8000/health
curl -s -X POST localhost:8000/map \
  -H 'content-type: application/json' \
  -d @examples/acme_people_request.json | python3 -m json.tool
```

## Input: `POST /map`

```json
{
  "source_name": "acme_people_api",
  "sample_rows": [
    {"full_name": "Priya Raman", "linkedin_profile": "https://www.linkedin.com/in/...",
     "skills_csv": "Python, Spark", "jobs": [{"employer": "Northwind", "role": "VP Engineering", "from": "2022-04", "to": null}]}
  ],
  "columns": [{"name": "full_name", "type": "string", "description": "optional"}]
}
```

`sample_rows` takes 1 to 20 records. `columns` is optional; if you leave it out, the service
reads the column names from the rows.

## Output

```json
{
  "source_name": "acme_people_api",
  "model": "claude-sonnet-5-5",
  "mappings": [
    {"dpd_column": "fullName", "source_fields": ["full_name"], "transform": "direct",
     "sub_fields": [], "notes": "", "confidence": 0.98, "reason": "..."},
    {"dpd_column": "skills", "source_fields": ["skills_csv"], "transform": "split_string",
     "sub_fields": [], "notes": "split on ', '", "confidence": 0.9, "reason": "..."},
    {"dpd_column": "currentPositions", "source_fields": ["jobs"], "transform": "array_of_struct",
     "sub_fields": [{"dpd_field": "companyName", "source_field": "employer"},
                    {"dpd_field": "title", "source_field": "role"}],
     "notes": "", "confidence": 0.85, "reason": "..."}
  ],
  "unmapped_source_fields": [{"source_field": "internal_score", "reason": "..."}],
  "unfilled_dpd_columns": ["cb_url", "npi", "..."],
  "needs_review": ["gender"],
  "dropped": ["summary: source field(s) not in the data: ['no_such_column']"],
  "mapper_dict": "mapper_dict = {\n    \"fullName\": \"full_name\",\n    # TODO skills: split_string ...\n}"
}
```

- `transform`: one of `direct`, `nested_path`, `array_of_struct`, `struct`, `split_string`,
  `wrap_in_array`, `combine_fields`, `parse_date`, `other`.
- `sub_fields`: how each field inside a list or object maps to the DPD struct's fields.
- `needs_review`: columns with confidence below 0.7, or with transform `other`.
- `dropped`: proposals the service removed because they named a DPD column or struct field
  that doesn't exist, or a source field that isn't in the data.
- `mapper_dict`: a draft for etl-framework's `SchemaCorrector`. Direct and nested-path
  mappings are filled in; every other transform is a TODO line for the engineer.
