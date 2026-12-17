"""Runs the fallback rules and turns their result into our response pieces.

The rules (engine.py, profiler.py, targets/profile.json) need no AI: they decide each source
column from its name and its values. Their targets use DPD names: `fullName`, or
`education.schoolName` for a field inside a DPD struct. `zip` is the one target that is not a
DPD column; it is reported as a note, not a mapping.
"""

import json
import logging
from typing import Any, Dict, List, Optional

from app.catalog import target_columns
from app.fallback.engine import map_table
from app.fallback.profiler import Column, Table, read_table
from app.schemas import ColumnMapping, DataChecks, MapRequest, SubFieldMapping

log = logging.getLogger(__name__)

# The rules' confidence words as numbers (the rules README: 0.95 = name and values fit,
# 0.60 = only the name fits).
CONFIDENCE = {"high": 0.95, "medium": 0.6}


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def table_from_request(request: MapRequest) -> Table:
    names = [c.name for c in request.columns]
    rows = request.sample_rows
    columns = [Column(name, [_text(row.get(name)) for row in rows]) for name in names]
    return Table(columns, len(rows), 0)


class RulesResult:
    def __init__(self, mappings: List[ColumnMapping], skip_reasons: Dict[str, str], data_checks: DataChecks):
        self.mappings = mappings
        self.skip_reasons = skip_reasons    # source column -> why the rules did not map it
        self.data_checks = data_checks

    def by_dpd_column(self) -> Dict[str, ColumnMapping]:
        return {m.dpd_column: m for m in self.mappings}


def run_rules(request: MapRequest, csv_text: Optional[str] = None) -> Optional[RulesResult]:
    """The rules on the whole CSV when we have it (better fill and key statistics), else on the
    sample rows. None if the rules cannot read the input (e.g. two columns with the same name)."""
    if not csv_text and not request.sample_rows:
        return None  # names only: the rules judge columns by their values, so they cannot run
    try:
        table = read_table(csv_text) if csv_text else table_from_request(request)
        return convert(map_table(table))
    except Exception:  # the rules are a fallback: never let them break the AI path
        log.exception("Fallback rules failed")
        return None


def convert(result: dict) -> RulesResult:
    catalog = target_columns()
    groups: Dict[str, dict] = {}
    skip_reasons: Dict[str, str] = {}

    for row in result["columns"]:
        source = row["source_column"]
        if row["decision"] != "map":
            prefix = "Needs a person: " if row["decision"] == "review" else ""
            skip_reasons[source] = f"{prefix}{row['reason'] or 'No rule matched.'} (fallback rules)"
            continue
        for target in row["targets"]:
            column, _, field = target.partition(".")
            if column not in catalog:  # zip: a helper for location, not a DPD column
                skip_reasons[source] = f"{row['how'] or row['reason']} (fallback rules)"
                continue
            g = groups.setdefault(column, {"sources": [], "subs": [], "conf": [], "reasons": [], "notes": []})
            if source not in g["sources"]:
                g["sources"].append(source)
            if field:
                g["subs"].append(SubFieldMapping(dpd_field=field, source_field=source))
            g["conf"].append(CONFIDENCE.get(row["confidence"], 0.3))
            for text, bucket in [(row["reason"], "reasons"), (row["how"], "notes")] + [(w, "notes") for w in row["warnings"]]:
                if text and text not in g[bucket]:
                    g[bucket].append(text)

    mappings = []
    for column, g in groups.items():
        ctype = catalog[column]["type"]
        notes = list(g["notes"])
        if g["subs"]:
            transform = "struct"
            notes.insert(0, f"Build one {column} entry per row from these flat columns.")
        elif ctype == "array<string>" and column == "skills":
            transform = "split_string"
        elif ctype == "array<string>":
            transform = "wrap_in_array"
        elif len(g["sources"]) > 1:
            transform = "combine_fields"
        else:
            transform = "direct"
        mappings.append(ColumnMapping(
            dpd_column=column,
            source_fields=g["sources"],
            transform=transform,
            sub_fields=g["subs"],
            notes=" ".join(notes),
            confidence=min(g["conf"]),
            reason=" ".join(g["reasons"]),
            method="rules",
        ))

    checks = DataChecks(
        rows_checked=result["rows_checked"],
        warnings=result["warnings"],
        missing_core=result["missing_core"],
        unique_key=result["unique_key"],
    )
    return RulesResult(mappings, skip_reasons, checks)
