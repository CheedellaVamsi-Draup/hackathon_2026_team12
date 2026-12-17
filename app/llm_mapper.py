"""One Claude call that proposes the source -> DPD column mapping.

The API key is read from the SSM parameter /llm/bigdata-api-keys (the key Draup's LLM wrapper
uses), with the AWS credentials in .env. It is a Claude Platform on AWS key, so Claude is called
with the SDK's AnthropicAWS client in the bigdata workspace, as the wrapper does. No gateway
tunnel is needed.

The DPD catalog goes in the system prompt; the source's columns and sample rows go in the
user message. Structured outputs constrain the reply to a JSON schema, and `dpd_column` is an
enum of the catalog's columns, so Claude cannot invent a DPD column.
"""

import copy
import json
import os
from functools import lru_cache
from typing import Any, List, Optional, Set

import anthropic
import boto3
import yaml

from app.catalog import load_catalog, target_columns
from app.schemas import MapRequest

MODEL = "claude-sonnet-5-5"
FALLBACK_MODEL = "claude-sonnet-5"       # used only if Claude declines on policy grounds
SSM_PARAMETER = "/llm/bigdata-api-keys"  # JSON: {env: {provider: key}}
SSM_ENV = "prod"
AWS_REGION = "us-east-2"
# The bigdata workspace on Claude Platform on AWS (draup_llm_manager ANTHROPIC_AWS_WORKSPACE_IDS).
WORKSPACE_ID = "wrkspc_01VAgd8D4v7dxjVPgmZmr9pr"
MAX_TOKENS = 16000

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
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["mappings", "unmapped_source_fields"],
        "properties": {
            "mappings": {"type": "array", "items": mapping},
            "unmapped_source_fields": {"type": "array", "items": unmapped},
        },
    }


INSTRUCTIONS = """You map a new people-profile data source onto Draup's DPD profile table.

DPD is the unified table every profile source lands in. Today an engineer writes each
source's mapping by hand; you propose it instead. Below is the list of DPD columns a source
may fill directly, with what each holds and the source field names earlier sources used for
it (`seen_as`, examples only). Columns the pipeline derives later are excluded and must not
be proposed.

You will receive the new source's columns (names, and sometimes types and the fields inside
list or object columns) and usually up to 20 sample records. Decide, for every
DPD column the source can fill, which source field(s) fill it and how.

Rules
- Only propose a DPD column when the sample values support it. Read the values, not just
  the names: a field called `title` holding "Cardiology" is a specialty, a field holding
  linkedin.com/in URLs is publicLink whatever it is called.
- One source field may fill more than one DPD column (e.g. one list of all jobs fills both
  currentPositions and pastPositions; the pipeline splits them by end date).
- source_fields: the source field names exactly as they appear in the records. Use a dotted
  path for a value inside an object (profile.full_name).
- transform: how the value becomes the DPD value.
    direct          copy as is
    nested_path     read a nested value (source_fields holds the dotted path)
    array_of_struct a list of objects; fill sub_fields with one entry per DPD struct field,
                    source_field relative to one list item (company, date.start)
    struct          one object; sub_fields as above
    split_string    a delimited string becomes a list (say the delimiter in notes)
    wrap_in_array   one value becomes a one-element list
    combine_fields  several source fields make one value (say how in notes)
    parse_date      a date/time needing parsing or reformatting (give the format in notes)
    other           anything else (describe it in notes)
- sub_fields: only for array_of_struct and struct, using the DPD struct field names listed
  under that column's `fields`. Empty list otherwise.
- confidence: 0 to 1. Below 0.7 means a person should check it.
- reason: one short sentence citing what in the data supports the mapping.
- unmapped_source_fields: every source field you did not use, with a short reason
  (internal id, no DPD column for it, derived later by the pipeline, ...).
"""


def _without_names(columns: dict, names: Set[str]) -> dict:
    """The catalog with these source names removed from every `seen_as` list (top level and
    struct fields). The evaluation uses it to hide a vendor's own field names."""
    out = copy.deepcopy(columns)
    for spec in out.values():
        if spec.get("seen_as"):
            spec["seen_as"] = [n for n in spec["seen_as"] if n not in names]
        for field in (spec.get("fields") or {}).values():
            if isinstance(field, dict) and field.get("seen_as"):
                field["seen_as"] = [n for n in field["seen_as"] if n not in names]
    return out


def system_prompt(exclude_seen_as: Optional[Set[str]] = None) -> str:
    catalog = load_catalog()
    columns = _without_names(catalog["columns"], exclude_seen_as) if exclude_seen_as else catalog["columns"]
    catalog_text = yaml.safe_dump({"columns": columns}, sort_keys=False, allow_unicode=True)
    excluded = ", ".join(catalog.get("derived_columns_excluded", []))
    return (
        f"{INSTRUCTIONS}\n"
        f"Derived DPD columns (never propose these): {excluded}\n\n"
        f"<dpd_columns>\n{catalog_text}</dpd_columns>"
    )


# Sample values are shortened in the prompt only (validation still sees the full rows): real
# records can carry hundreds of list items (activity, similar profiles) and long texts.
PROMPT_LIST_ITEMS = 3
PROMPT_TEXT_CHARS = 300


def _compact(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _compact(v) for k, v in value.items()}
    if isinstance(value, list):
        kept = [_compact(v) for v in value[:PROMPT_LIST_ITEMS]]
        if len(value) > PROMPT_LIST_ITEMS:
            kept.append(f"... {len(value) - PROMPT_LIST_ITEMS} more items")
        return kept
    if isinstance(value, str) and len(value) > PROMPT_TEXT_CHARS:
        return value[:PROMPT_TEXT_CHARS] + "..."
    return value


def user_message(request: MapRequest) -> str:
    columns = [c.model_dump(exclude_none=True) for c in request.columns]
    rows = [_compact(r) for r in request.sample_rows]
    if rows:
        samples = (f"<sample_rows count=\"{len(rows)}\">\n"
                   f"{json.dumps(rows, indent=1, default=str, ensure_ascii=False)}\n</sample_rows>\n\n")
    else:
        samples = ("No sample rows were sent: map from the column names, types and nested fields "
                   "alone, and lower your confidence where a name is ambiguous.\n\n")
    return (
        f"Source name: {request.source_name}\n\n"
        f"<source_columns>\n{json.dumps(columns, indent=2, default=str)}\n</source_columns>\n\n"
        f"{samples}"
        "Propose the mapping."
    )


@lru_cache(maxsize=1)
def anthropic_key() -> str:
    """The Anthropic key from SSM. Needs the AWS credentials in .env; read once per process."""
    ssm = boto3.client("ssm", region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-2"))
    value = ssm.get_parameter(Name=SSM_PARAMETER, WithDecryption=True)["Parameter"]["Value"]
    try:
        return json.loads(value)[SSM_ENV]["anthropic"]
    except (KeyError, TypeError, json.JSONDecodeError) as e:
        raise MappingError(f"No anthropic key under '{SSM_ENV}' in {SSM_PARAMETER}") from e


@lru_cache(maxsize=1)
def make_client() -> anthropic.AnthropicAWS:
    return anthropic.AnthropicAWS(
        api_key=anthropic_key(),
        aws_region=AWS_REGION,
        workspace_id=WORKSPACE_ID,
        # Server-side fallbacks are not offered on Claude Platform on AWS; this retries a
        # policy refusal on FALLBACK_MODEL from the client instead.
        middleware=[anthropic.BetaRefusalFallbackMiddleware([{"model": FALLBACK_MODEL}])],
    )


def call_claude(request: MapRequest, client=None, exclude_seen_as: Optional[Set[str]] = None) -> dict:
    """One Messages API call; returns the parsed JSON reply. `exclude_seen_as`: source names
    to hide from the catalog's examples (the evaluation's leave-one-out)."""
    client = client or make_client()
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        output_config={
            "format": {"type": "json_schema", "schema": output_schema(list(target_columns()))},
        },
        system=[{
            "type": "text",
            "text": system_prompt(exclude_seen_as),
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
