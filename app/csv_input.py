"""Reads a source CSV into a MapRequest: the header gives the columns, the first rows the samples."""

import csv
import io
import sys
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.schemas import MAX_SAMPLE_ROWS, MapRequest, SourceColumn


# Real records can hold large JSON cells (job history, publications): lift csv's 128 KB limit.
csv.field_size_limit(sys.maxsize)


def parse_cell(value: Optional[str]) -> Any:
    """Blank -> None. A cell holding a JSON list or object (a nested field exported to CSV)
    becomes that list or object; everything else stays the string it was."""
    if value is None:
        return None
    value = value.strip()
    if value == "":
        return None
    if value[0] in "[{":
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            pass
    return value


def rows_from_csv_text(text: str, max_rows: int = MAX_SAMPLE_ROWS) -> (List[str], List[Dict[str, Any]]):
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("The CSV has no header row")
    columns = [c.strip() for c in reader.fieldnames]
    rows = []
    for raw in reader:
        if len(rows) >= max_rows:
            break
        row = {k.strip(): parse_cell(v) for k, v in raw.items() if k is not None}
        if any(v is not None for v in row.values()):
            rows.append(row)
    if not rows:
        raise ValueError("The CSV has no data rows")
    return columns, rows


def request_from_csv_text(text: str, source_name: str, max_rows: int = MAX_SAMPLE_ROWS) -> MapRequest:
    columns, rows = rows_from_csv_text(text, max_rows)
    return MapRequest(
        source_name=source_name,
        sample_rows=rows,
        columns=[SourceColumn(name=c) for c in columns],
    )


def request_from_csv(path: str, source_name: str = None, max_rows: int = MAX_SAMPLE_ROWS) -> MapRequest:
    p = Path(path)
    text = p.read_text(encoding="utf-8-sig")  # utf-8-sig drops an Excel BOM
    return request_from_csv_text(text, source_name or p.stem, max_rows)
