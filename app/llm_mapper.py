"""One Claude call that proposes the source -> DPD column mapping.

Claude is called through DraupLLMManager from draup-services (`draup_packages[llm_manager]`),
the wrapper Draup's ETL jobs use. It reads the Anthropic key from the SSM parameter
/llm/<user>-api-keys and logs usage under that user and process, so this service holds no
key of its own.

The DPD catalog goes in the system prompt; the source's columns and sample rows go in the
user message. A strict JSON schema constrains the reply, and `dpd_column` is an enum of the
catalog's columns, so Claude cannot invent a DPD column.
"""

import json
import os
from functools import lru_cache
from typing import List

import yaml

from app.catalog import load_catalog, target_columns
from app.schemas import MapRequest

MODEL = os.environ.get("DPD_MAPPER_MODEL", "claude-sonnet-5-5")
LLM_ENV = os.environ.get("DPD_MAPPER_LLM_ENV", "prod")      # dev | qa | prod (gateway model library + logging)
LLM_USER = os.environ.get("DPD_MAPPER_LLM_USER", "bigdata")  # SSM key /llm/<user>-api-keys
LLM_PROCESS = "dpd_source_mapper"
MAX_TOKENS = 16000
LLM_TIMEOUT = 600  # seconds without a byte from the model before the call is given up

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

You will receive the new source's columns and up to 20 sample records. Decide, for every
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


def system_prompt() -> str:
    catalog = load_catalog()
    catalog_text = yaml.safe_dump(
        {"columns": catalog["columns"]}, sort_keys=False, allow_unicode=True
    )
    excluded = ", ".join(catalog.get("derived_columns_excluded", []))
    return (
        f"{INSTRUCTIONS}\n"
        f"Derived DPD columns (never propose these): {excluded}\n\n"
        f"<dpd_columns>\n{catalog_text}</dpd_columns>"
    )


def user_message(request: MapRequest) -> str:
    columns = [c.model_dump(exclude_none=True) for c in request.columns]
    return (
        f"Source name: {request.source_name}\n\n"
        f"<source_columns>\n{json.dumps(columns, indent=2, default=str)}\n</source_columns>\n\n"
        f"<sample_rows count=\"{len(request.sample_rows)}\">\n"
        f"{json.dumps(request.sample_rows, indent=2, default=str)}\n</sample_rows>\n\n"
        "Propose the mapping."
    )


@lru_cache(maxsize=1)
def make_client():
    """DraupLLMManager for Anthropic. Building it reads the key from SSM, so it needs AWS
    credentials; it is built once, on the first request."""
    from draup_packages.draup_llm_manager import DraupLLMManager

    return DraupLLMManager(
        env=LLM_ENV, user=LLM_USER, llm_provider="anthropic", process=LLM_PROCESS
    )


def call_claude(request: MapRequest, client=None) -> dict:
    """One call through DraupLLMManager; returns the parsed JSON reply.

    Streamed, as other DraupLLMManager callers do, so a long answer does not leave the
    connection silent long enough to be dropped. The pieces are joined here."""
    client = client or make_client()
    stream = client.completion(
        model=MODEL,
        messages=[
            {"role": "system", "content": system_prompt()},
            {"role": "user", "content": user_message(request)},
        ],
        max_tokens=MAX_TOKENS,
        thinking={"type": "adaptive"},
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "dpd_mapping",
                "schema": output_schema(list(target_columns())),
                "strict": True,
            },
        },
        stream=True,
        stream_options={"include_usage": True},
        timeout=LLM_TIMEOUT,
        # The sample rows are source data, not user instructions; the guardrail scanners are
        # built for user text and can block a record that merely reads like an instruction.
        metadata={"guardrails": {"skip": True}},
    )

    parts, finish, model = [], None, None
    for chunk in stream:
        model = getattr(chunk, "model", None) or model
        for choice in getattr(chunk, "choices", None) or []:
            finish = getattr(choice, "finish_reason", None) or finish
            delta = getattr(choice, "delta", None)
            if delta is not None and getattr(delta, "content", None):
                parts.append(delta.content)

    if finish == "length":
        raise MappingError(f"Reply cut off at max_tokens={MAX_TOKENS}; send fewer or smaller rows")
    if finish != "stop":
        raise MappingError(f"The model stopped with finish_reason={finish!r}")

    text = "".join(parts)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise MappingError("No JSON object in the reply")
    try:
        result = json.loads(text[start:end + 1])
    except json.JSONDecodeError as e:
        raise MappingError(f"Reply is not valid JSON: {e}") from e
    result["_model"] = model or MODEL
    return result
