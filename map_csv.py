"""Map a source CSV onto DPD columns from the command line.

    .venv/bin/python map_csv.py examples/acme_people.csv
    .venv/bin/python map_csv.py my_source.csv --source-name zoominfo --out out/zoominfo.json

Reads the CSV's header and first 20 rows, asks Claude once, prints the mapping and writes the
full JSON response to --out (default out/<csv name>_mapping.json). Needs the AWS credentials
in .env.
"""

import argparse
import json
import sys
from pathlib import Path

import app  # noqa: F401  loads .env
from app.csv_input import request_from_csv
from app.llm_mapper import MappingError, call_claude
from app.mapper import map_source
from app.schemas import MAX_SAMPLE_ROWS


def main() -> int:
    parser = argparse.ArgumentParser(description="Propose a source CSV -> DPD column mapping")
    parser.add_argument("csv", help="source CSV with a header row")
    parser.add_argument("--source-name", help="name of the source (default: the CSV file name)")
    parser.add_argument("--rows", type=int, default=MAX_SAMPLE_ROWS,
                        help=f"sample rows to send (max {MAX_SAMPLE_ROWS})")
    parser.add_argument("--out", help="where to write the JSON response")
    args = parser.parse_args()

    request = request_from_csv(args.csv, args.source_name, min(args.rows, MAX_SAMPLE_ROWS))
    print(f"{request.source_name}: {len(request.columns)} columns, {len(request.sample_rows)} sample rows")
    try:
        result = map_source(request, call_claude, Path(args.csv).read_text(encoding="utf-8-sig"))
    except MappingError as e:
        print(f"Mapping failed: {e}", file=sys.stderr)
        return 1

    out = Path(args.out or f"out/{Path(args.csv).stem}_mapping.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result.model_dump(), indent=2))

    print(f"\nModel: {result.model}   method: {result.method}")
    if result.method_note:
        print(f"  {result.method_note}")
    print()
    print(f"{'DPD column':<26} {'source field(s)':<28} {'transform':<16} conf")
    print("-" * 78)
    for m in result.mappings:
        flag = ("  [rules]" if m.method == "rules" else "") + ("  <- review" if m.dpd_column in result.needs_review else "")
        print(f"{m.dpd_column:<26} {', '.join(m.source_fields):<28} {m.transform:<16} "
              f"{m.confidence:.2f}{flag}")
        for s in m.sub_fields:
            print(f"{'':<28}{s.dpd_field} <- {s.source_field}")
    print(f"\nUnmapped source fields: {', '.join(u.source_field for u in result.unmapped_source_fields) or '-'}")
    if result.dropped:
        print("Dropped (invalid) proposals:")
        for d in result.dropped:
            print(f"  {d}")
    if result.data_checks:
        dc = result.data_checks
        print(f"\nFile checks ({dc.rows_checked} rows): key={dc.unique_key or '-'}  missing core={dc.missing_core or '-'}")
        for w in dc.warnings:
            print(f"  {w}")
    print(f"\nFull response: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
