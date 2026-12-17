"""Turns Claude's proposal into the API response: checks it against the catalog and the
sample data, lists what is unmapped and unfilled, and drafts a mapper_dict."""

import re
from typing import Any, Callable, Dict, List, Set

from .catalog import choosable_columns, load_catalog, struct_fields, target_columns
from .schemas import ColumnMapping, MapRequest, MapResponse, NewColumn, SubFieldMapping, UnmappedField

REVIEW_THRESHOLD = 0.7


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


def validate(proposal: dict, request: MapRequest) -> MapResponse:
    columns = target_columns()
    paths = field_paths(request.sample_rows)
    declared = {c.name for c in request.columns}
    known_paths = paths | declared

    mappings: List[ColumnMapping] = []
    dropped: List[str] = []
    choosable = choosable_columns()  # the DPD columns and our extra columns (a ZIP code)
    for raw in proposal.get("mappings", []):
        m = ColumnMapping(**raw)
        if m.dpd_column not in choosable:
            dropped.append(f"{m.dpd_column}: not a DPD column in the catalog")
            continue
        unknown = [f for f in m.source_fields if f not in known_paths]
        if unknown or not m.source_fields:
            dropped.append(f"{m.dpd_column}: source field(s) not in the data: {unknown or '[]'}")
            continue

        allowed = struct_fields(m.dpd_column)
        if m.sub_fields:
            inner = set()
            for f in m.source_fields:
                inner |= element_keys(request.sample_rows, f)
            kept = []
            for sf in m.sub_fields:
                if allowed and sf.dpd_field not in allowed:
                    dropped.append(f"{m.dpd_column}.{sf.dpd_field}: not a field of {m.dpd_column}")
                elif inner and sf.source_field not in inner:
                    dropped.append(
                        f"{m.dpd_column}.{sf.dpd_field}: '{sf.source_field}' not found inside "
                        f"{m.source_fields}"
                    )
                else:
                    kept.append(sf)
            m.sub_fields = kept
        mappings.append(m)

    def top(field: str) -> str:
        """The column a field belongs to. A column whose own name has a dot (S.No.) is kept whole."""
        return field if field in declared else field.split(".")[0]

    used = set()
    for m in mappings:
        for f in m.source_fields:
            used.add(top(f))

    # May add mappings (a proposed name that already exists), so `used` is counted again after.
    new_columns = proposed_columns(proposal, known_paths, top, used, mappings, dropped)
    used = {top(f) for m in mappings for f in m.source_fields} | {top(n.source_field) for n in new_columns}

    unmapped = [UnmappedField(**u) for u in proposal.get("unmapped_source_fields", [])
                if top(u.get("source_field", "")) not in used]
    listed = {top(u.source_field) for u in unmapped}
    for name in request.columns:
        if name.name not in used and name.name not in listed:
            unmapped.append(UnmappedField(source_field=name.name,
                                          reason="not used by any mapping"))

    filled = {m.dpd_column for m in mappings}
    needs_review = sorted({m.dpd_column for m in mappings
                           if m.confidence < REVIEW_THRESHOLD or m.transform == "other"})

    return MapResponse(
        source_name=request.source_name,
        model=proposal.get("_model", ""),
        source_summary=proposal.get("source_summary", ""),
        looks_like_profiles=proposal.get("looks_like_profiles"),
        mappings=mappings,
        new_columns=new_columns,
        unmapped_source_fields=unmapped,
        unfilled_dpd_columns=[c for c in columns if c not in filled],
        needs_review=needs_review,
        dropped=dropped,
        mapper_dict=mapper_dict(mappings),
        # Checked against our column list later (ladder.py), where unknown names are dropped.
        candidates={top(c["source_field"]): [str(t) for t in c.get("targets", [])][:3]
                    for c in proposal.get("candidates", []) if top(c.get("source_field", "")) in known_paths},
    )


NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*")


def proposed_columns(proposal: dict, known_paths: Set[str], top: Callable[[str], str], used: Set[str],
                     mappings: List[ColumnMapping], dropped: List[str]) -> List[NewColumn]:
    """The new DPD columns Claude proposed, checked. A field keeps one answer, so one that is
    already mapped keeps its mapping. A proposed name that already exists becomes a mapping to
    it (appended to `mappings`); one the pipeline derives, or a malformed one, is dropped."""
    columns = choosable_columns()
    derived = set(load_catalog().get("derived_columns_excluded", []))
    kept: List[NewColumn] = []
    taken = set(used)
    for raw in proposal.get("new_columns", []):
        n = NewColumn(**raw)
        n.name, n.parent = n.name.strip(), n.parent.strip()
        label = f"new column {n.parent + '.' if n.parent else ''}{n.name}"
        if n.source_field not in known_paths:
            dropped.append(f"{label}: source field '{n.source_field}' not in the data")
            continue
        if top(n.source_field) in taken:
            continue
        if n.parent and not struct_fields(n.parent):
            n.parent = ""  # not a group in DPD: the new column goes at the top level
        if not NAME.fullmatch(n.name):
            dropped.append(f"{label}: not a usable column name")
            continue
        if n.parent and n.name in struct_fields(n.parent):
            mappings.append(ColumnMapping(
                dpd_column=n.parent, source_fields=[n.source_field], transform="struct",
                sub_fields=[SubFieldMapping(dpd_field=n.name, source_field=n.source_field)],
                confidence=n.confidence, reason=n.reason or n.description))
        elif not n.parent and n.name in columns:
            mappings.append(ColumnMapping(
                dpd_column=n.name, source_fields=[n.source_field], transform="direct",
                confidence=n.confidence, reason=n.reason or n.description))
        elif not n.parent and n.name in derived:
            dropped.append(f"{label}: the pipeline already derives this column")
            continue
        else:
            kept.append(n)
        taken.add(top(n.source_field))
    return kept


def mapper_dict(mappings: List[ColumnMapping]) -> str:
    """A draft of the dict etl-framework's SchemaCorrector reads. Direct and nested-path
    mappings are filled in (SchemaCorrector reads dotted paths); every other transform is a
    TODO line for the engineer, carrying Claude's notes."""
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


def map_source(request: MapRequest, llm: Callable[[MapRequest], dict]) -> MapResponse:
    return validate(llm(request), request)
