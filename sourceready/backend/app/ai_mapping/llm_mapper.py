"""One Claude call that proposes the source -> DPD column mapping.

The API key is read from the SSM parameter /llm/bigdata-api-keys (the key Draup's LLM wrapper
uses), with the AWS credentials in .env. It is a Claude Platform on AWS key, so Claude is called
with the SDK's AnthropicAWS client in the bigdata workspace, as the wrapper does. No gateway
tunnel is needed.

The prompt text lives only in prompts/system.md and prompts/user.md; edit it there. Both are
read on every call, so a change applies to the next mapping without a restart. The DPD catalog
is appended to the system prompt; the source's columns and sample rows fill the user prompt's
{{placeholders}}. Structured outputs constrain the reply to a JSON schema, and `dpd_column` is
an enum of the catalog's columns, so Claude cannot invent a DPD column.
"""

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import List

import anthropic
import boto3
import yaml

from .catalog import choosable_columns, extra_columns, load_catalog
from .schemas import NEW_COLUMN_TYPES, MapRequest

MODEL = "claude-sonnet-5-5"
FALLBACK_MODEL = "claude-sonnet-5"       # used only if Claude declines on policy grounds
SSM_PARAMETER = "/llm/bigdata-api-keys"  # JSON: {env: {provider: key}}
SSM_ENV = "prod"
AWS_REGION = "us-east-2"
# The bigdata workspace on Claude Platform on AWS (draup_llm_manager ANTHROPIC_AWS_WORKSPACE_IDS).
WORKSPACE_ID = "wrkspc_01VAgd8D4v7dxjVPgmZmr9pr"
MAX_TOKENS = 16000
TIMEOUT = 120  # seconds before the call is given up and the rules are used
PROMPTS = Path(__file__).parent / "prompts"

TRANSFORMS = [
    "direct", "nested_path", "array_of_struct", "struct", "split_string",
    "wrap_in_array", "combine_fields", "parse_date", "other",
]


class MappingError(RuntimeError):
    """Claude did not return a usable mapping."""


def output_schema(dpd_columns: List[str]) -> dict:
    sub_field = {
        "type": "object",
        "additionalProperties": False,
        "required": ["dpd_field", "source_field"],
        "properties": {
            "dpd_field": {"type": "string"},
            "source_field": {"type": "string"},
        },
    }
    mapping = {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "dpd_column", "source_fields", "transform", "sub_fields",
            "notes", "confidence", "reason",
        ],
        "properties": {
            "dpd_column": {"type": "string", "enum": dpd_columns},
            "source_fields": {"type": "array", "items": {"type": "string"}},
            "transform": {"type": "string", "enum": TRANSFORMS},
            "sub_fields": {"type": "array", "items": sub_field},
            "notes": {"type": "string"},
            "confidence": {"type": "number"},
            "reason": {"type": "string"},
        },
    }
    unmapped = {
        "type": "object",
        "additionalProperties": False,
        "required": ["source_field", "reason"],
        "properties": {
            "source_field": {"type": "string"},
            "reason": {"type": "string"},
        },
    }
    # A source field no existing DPD column holds: the DPD column to add for it.
    new_column = {
        "type": "object",
        "additionalProperties": False,
        "required": ["source_field", "name", "parent", "type", "description", "reason", "confidence"],
        "properties": {
            "source_field": {"type": "string"},
            "name": {"type": "string"},
            "parent": {"type": "string"},
            "type": {"type": "string", "enum": NEW_COLUMN_TYPES},
            "description": {"type": "string"},
            "reason": {"type": "string"},
            "confidence": {"type": "number"},
        },
    }
    # Up to 3 places each source field could go, for JEV to choose between (see ladder.py).
    candidates = {
        "type": "object",
        "additionalProperties": False,
        "required": ["source_field", "targets"],
        "properties": {
            "source_field": {"type": "string"},
            "targets": {"type": "array", "items": {"type": "string"}},
        },
    }
    # The summary comes first, so Claude says what the file is before mapping it.
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["source_summary", "looks_like_profiles", "mappings", "new_columns", "unmapped_source_fields",
                     "candidates"],
        "properties": {
            "source_summary": {"type": "string"},
            "looks_like_profiles": {"type": "boolean"},
            "mappings": {"type": "array", "items": mapping},
            "new_columns": {"type": "array", "items": new_column},
            "unmapped_source_fields": {"type": "array", "items": unmapped},
            "candidates": {"type": "array", "items": candidates},
        },
    }


def _prompt(name: str, **values: str) -> str:
    """prompts/<name>.md with each {{key}} replaced. Read on every call, so edits apply at once."""
    text = (PROMPTS / f"{name}.md").read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def system_prompt() -> str:
    catalog = load_catalog()
    catalog_text = yaml.safe_dump(
        {"columns": catalog["columns"]}, sort_keys=False, allow_unicode=True
    )
    excluded = ", ".join(catalog.get("derived_columns_excluded", []))
    extra = yaml.safe_dump(extra_columns(), sort_keys=False, allow_unicode=True) if extra_columns() else ""
    return (
        f"{_prompt('system')}\n"
        f"Derived DPD columns (never propose these): {excluded}\n\n"
        f"<dpd_columns>\n{catalog_text}</dpd_columns>"
        + (f"\n\n<extra_columns>\n{extra}</extra_columns>" if extra else "")
    )


def user_message(request: MapRequest) -> str:
    columns = [c.model_dump(exclude_none=True) for c in request.columns]
    return _prompt(
        "user",
        source_name=request.source_name,
        source_columns=json.dumps(columns, indent=2, default=str),
        row_count=str(len(request.sample_rows)),
        sample_rows=json.dumps(request.sample_rows, indent=2, default=str),
    )


@lru_cache(maxsize=1)
def _api_keys() -> str:
    """The SSM parameter's value. Needs the AWS credentials in .env; read once per process."""
    ssm = boto3.client("ssm", region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-2"))
    return ssm.get_parameter(Name=SSM_PARAMETER, WithDecryption=True)["Parameter"]["Value"]


def api_key(provider: str) -> str:
    """A provider's key from SSM: anthropic for Claude, typesafe for JEV."""
    try:
        return json.loads(_api_keys())[SSM_ENV][provider]
    except (KeyError, TypeError, json.JSONDecodeError) as e:
        raise MappingError(f"No {provider} key under '{SSM_ENV}' in {SSM_PARAMETER}") from e


def anthropic_key() -> str:
    return api_key("anthropic")


@lru_cache(maxsize=1)
def make_client() -> anthropic.AnthropicAWS:
    return anthropic.AnthropicAWS(
        api_key=anthropic_key(),
        aws_region=AWS_REGION,
        workspace_id=WORKSPACE_ID,
        timeout=TIMEOUT,
        max_retries=1,
        # Server-side fallbacks are not offered on Claude Platform on AWS; this retries a
        # policy refusal on FALLBACK_MODEL from the client instead.
        middleware=[anthropic.BetaRefusalFallbackMiddleware([{"model": FALLBACK_MODEL}])],
    )


def call_claude(request: MapRequest, client=None) -> dict:
    """One Messages API call; returns the parsed JSON reply."""
    client = client or make_client()
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        output_config={
            "format": {"type": "json_schema", "schema": output_schema(list(choosable_columns()))},
        },
        system=[{
            "type": "text",
            "text": system_prompt(),
            "cache_control": {"type": "ephemeral"},  # the catalog is the same on every call
        }],
        messages=[{"role": "user", "content": user_message(request)}],
    )

    if response.stop_reason == "refusal":
        details = response.stop_details
        raise MappingError(
            f"Claude declined the request ({getattr(details, 'category', None)}): "
            f"{getattr(details, 'explanation', '')}"
        )
    if response.stop_reason == "max_tokens":
        raise MappingError(f"Reply cut off at max_tokens={MAX_TOKENS}; send fewer or smaller rows")

    text = next((b.text for b in response.content if b.type == "text"), None)
    if text is None:
        raise MappingError(f"No text in the reply (stop_reason={response.stop_reason})")
    try:
        result = json.loads(text)
    except json.JSONDecodeError as e:
        raise MappingError(f"Reply is not valid JSON: {e}") from e
    result["_model"] = response.model
    return result


def name_new_columns(columns: list[dict], source_summary: str = "", client=None) -> dict:
    """Names a new DPD column for each source column JEV found no place for, when Claude's first
    answer had not proposed one. `columns`: [{"source_field", "examples"}]. Returns
    {source_field: {"name", "parent", "type", "description"}}; the caller checks each one."""
    client = client or make_client()
    groups = {c: list(f) for c, spec in load_catalog()["columns"].items() if (f := spec.get("fields"))}
    item = {
        "type": "object",
        "additionalProperties": False,
        "required": ["source_field", "name", "parent", "type", "description"],
        "properties": {
            "source_field": {"type": "string"},
            "name": {"type": "string"},
            "parent": {"type": "string"},
            "type": {"type": "string", "enum": NEW_COLUMN_TYPES},
            "description": {"type": "string"},
        },
    }
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=2000,
        output_config={"format": {"type": "json_schema", "schema": {
            "type": "object", "additionalProperties": False, "required": ["columns"],
            "properties": {"columns": {"type": "array", "items": item}}}}},
        system=_prompt("name_columns", groups=yaml.safe_dump(groups, sort_keys=False)),
        messages=[{"role": "user", "content": json.dumps(
            {"file": source_summary, "columns": columns}, indent=2, default=str)}],
    )
    text = next((b.text for b in response.content if b.type == "text"), None)
    if response.stop_reason != "end_turn" or text is None:
        raise MappingError(f"No column names (stop_reason={response.stop_reason})")
    return {c["source_field"]: {k: c[k] for k in ("name", "parent", "type", "description")}
            for c in json.loads(text)["columns"]}
