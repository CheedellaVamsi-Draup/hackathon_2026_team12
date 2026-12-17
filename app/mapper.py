"""Builds the API response: Claude's proposal, checked against the catalog and the sample data,
with the fallback rules used where Claude's score is low or Claude could not be used at all.

    Claude fails (no AWS access, API error, unusable reply)  -> the rules map every column
    Claude maps a DPD column with confidence < LOW_SCORE,
      and the rules map it with a higher confidence          -> the rules' mapping replaces it
    otherwise                                                -> Claude's mapping is kept

The rules' whole-file checks are returned as `data_checks` in every case.
"""

import logging
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from app.catalog import struct_fields, target_columns
from app.fallback.convert import RulesResult, run_rules
from app.schemas import ColumnMapping, DataChecks, MapRequest, MapResponse, UnmappedField

log = logging.getLogger(__name__)

LOW_SCORE = 0.7          # below this a mapping is low-score: the rules may replace it
REVIEW_THRESHOLD = 0.7   # below this a mapping is listed in needs_review
RULES_MODEL = "fallback-rules"

# The core columns a profile needs, and the DPD columns that can supply each.
CORE = {
    "Name": {"fullName"},
    "Current job title": {"title", "currentPositions"},
    "Current company": {"mvp_company_name", "currentPositions"},
    "Location": {"location"},
}


def field_paths(rows: List[Dict[str, Any]]) -> Set[str]:
    """Every dotted path present in the rows. A list of objects contributes its items'
    keys under the list's path (jobs -> jobs.company)."""
    paths: Set[str] = set()

    def walk(value: Any, prefix: str) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                path = f"{prefix}.{key}" if prefix else key
                paths.add(path)
                walk(child, path)
        elif isinstance(value, list):
            for item in value:
                walk(item, prefix)

    for row in rows:
        walk(row, "")
    return paths


def element_keys(rows: List[Dict[str, Any]], path: str) -> Set[str]:
    """Dotted paths inside the items (or object) found at `path`, relative to it."""
    prefix = path + "."
    return {p[len(prefix):] for p in field_paths(rows) if p.startswith(prefix)}


def check_mappings(mappings: List[ColumnMapping], request: MapRequest) -> Tuple[List[ColumnMapping], List[str]]:
    """Keeps the mappings that name a real DPD column and source fields that exist in the
    data; removes struct fields that don't exist. Returns (kept, why each removal)."""
    columns = target_columns()
    declared = request.declared_paths()
    known_paths = field_paths(request.sample_rows) | declared
    kept: List[ColumnMapping] = []
    dropped: List[str] = []
    for m in mappings:
        if m.dpd_column not in columns:
            dropped.append(f"{m.dpd_column}: not a DPD column in the catalog")
            continue
        unknown = [f for f in m.source_fields if f not in known_paths]
        if unknown or not m.source_fields:
            dropped.append(f"{m.dpd_column}: source field(s) not in the data: {unknown or '[]'}")
            continue
        allowed = struct_fields(m.dpd_column)
        if m.sub_fields:
            inner: Set[str] = set()
            for f in m.source_fields:
                inner |= element_keys(request.sample_rows, f)
                inner |= {p[len(f) + 1:] for p in declared if p.startswith(f + ".")}
            subs = []
            for sf in m.sub_fields:
                if allowed and sf.dpd_field not in allowed:
                    dropped.append(f"{m.dpd_column}.{sf.dpd_field}: not a field of {m.dpd_column}")
                elif inner and sf.source_field not in inner:
                    dropped.append(
                        f"{m.dpd_column}.{sf.dpd_field}: '{sf.source_field}' not found inside {m.source_fields}"
                    )
                else:
                    subs.append(sf)
            m.sub_fields = subs
        kept.append(m)
    return kept, dropped


def merge_low_scores(ai: List[ColumnMapping], rules: Optional[RulesResult]) -> Tuple[List[ColumnMapping], List[str]]:
    """Replaces each low-score Claude mapping with the rules' mapping of the same DPD column
    when the rules are more confident. Returns (mappings, the DPD columns replaced)."""
    if rules is None:
        return ai, []
    by_column = rules.by_dpd_column()
    merged, replaced = [], []
    for m in ai:
        r = by_column.get(m.dpd_column)
        if m.confidence < LOW_SCORE and r is not None and r.confidence > m.confidence:
            r = r.model_copy(deep=True)
            r.notes = (f"Replaced Claude's mapping from {m.source_fields} (confidence {m.confidence:.2f}). "
                       + r.notes).strip()
            merged.append(r)
            replaced.append(m.dpd_column)
        else:
            merged.append(m)
    return merged, replaced


def assemble(request: MapRequest, mappings: List[ColumnMapping], reasons: Dict[str, str],
             dropped: List[str], model: str, method: str, method_note: str,
             data_checks: Optional[DataChecks]) -> MapResponse:
    used = {f.split(".")[0] for m in mappings for f in m.source_fields}
    unmapped = [
        UnmappedField(source_field=c.name, reason=reasons.get(c.name, "not used by any mapping"))
        for c in request.columns if c.name not in used
    ]
    filled = {m.dpd_column for m in mappings}
    if data_checks is not None:  # judged on the final mapping, not the rules' own view
        data_checks = data_checks.model_copy(
            update={"missing_core": [label for label, cols in CORE.items() if not cols & filled]}
        )
    needs_review = sorted({m.dpd_column for m in mappings
                           if m.confidence < REVIEW_THRESHOLD or m.transform == "other"})
    return MapResponse(
        source_name=request.source_name,
        model=model,
        method=method,
        method_note=method_note,
        mappings=mappings,
        unmapped_source_fields=unmapped,
        unfilled_dpd_columns=[c for c in target_columns() if c not in filled],
        needs_review=needs_review,
        dropped=dropped,
        mapper_dict=mapper_dict(mappings),
        data_checks=data_checks,
    )


def map_source(request: MapRequest, llm: Callable[[MapRequest], dict],
               csv_text: Optional[str] = None) -> MapResponse:
    """`csv_text`: the whole uploaded CSV, so the rules check every row (up to 50,000), not
    just the samples Claude sees."""
    rules = run_rules(request, csv_text)
    checks = rules.data_checks if rules else None

    try:
        proposal = llm(request)
    except Exception as e:
        if rules is None:
            raise
        log.warning("Claude failed, using the fallback rules: %s: %s", type(e).__name__, e)
        mappings, dropped = check_mappings(rules.mappings, request)
        return assemble(
            request, mappings, rules.skip_reasons, dropped, RULES_MODEL, "rules",
            f"Claude could not be used ({type(e).__name__}: {str(e)[:200]}), so the fallback rules "
            "mapped the columns. They know fewer DPD columns and no nested fields.",
            checks,
        )

    raw = [ColumnMapping(**m) for m in proposal.get("mappings", [])]
    ai, dropped = check_mappings(raw, request)
    mappings, replaced = merge_low_scores(ai, rules)

    reasons = dict(rules.skip_reasons) if rules else {}
    reasons.update({u["source_field"]: u["reason"] for u in proposal.get("unmapped_source_fields", [])
                    if u.get("source_field")})
    if replaced:
        method, note = "ai+rules", (
            f"Claude scored {', '.join(replaced)} below {LOW_SCORE}; the fallback rules were more "
            "confident and their mapping is used there."
        )
    else:
        method, note = "ai", ""
    return assemble(request, mappings, reasons, dropped, proposal.get("_model", ""), method, note, checks)


def mapper_dict(mappings: List[ColumnMapping]) -> str:
    """A draft of the dict etl-framework's SchemaCorrector reads. Direct and nested-path
    mappings are filled in (SchemaCorrector reads dotted paths); every other transform is a
    TODO line for the engineer, carrying the notes."""
    lines = ["mapper_dict = {"]
    for m in mappings:
        if m.transform in ("direct", "nested_path") and len(m.source_fields) == 1:
            lines.append(f'    "{m.dpd_column}": "{m.source_fields[0]}",')
        else:
            detail = m.notes or m.reason
            subs = ", ".join(f"{s.dpd_field}<-{s.source_field}" for s in m.sub_fields)
            lines.append(
                f"    # TODO {m.dpd_column}: {m.transform} from {m.source_fields}"
                + (f" [{subs}]" if subs else "")
                + (f" - {detail}" if detail else "")
            )
    lines.append("}")
    return "\n".join(lines)

