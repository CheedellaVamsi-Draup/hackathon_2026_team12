"""Make Step 0's stored country files from two Trino exports, so no machine needs Trino or waits.

    .venv/bin/python -m tools.build_gap_files WORKFORCE.csv PROFILES.csv [--measured 2026-12-17T19:05]

The two CSVs are Step 0's queries (app/discover/gaps.py workforce_sql and profiles_sql) for one
country or for all of them, with a country column added:
  workforce: country, job_family, workforce
  profiles:  country, job_family, profiles, junk_a, junk_b
They can come from the Trino connector's export or from `make trino` with any SQL client. Counts
only: no person's details are in them, or in the files made from them.

One file per country goes to app/gap_data/<country>.json, holding the rows as they came, by
family. gaps.stored() turns them into the numbers with the same code as a live query
(gaps.numbers), so a stored country and a live one can't disagree. A country not in Step 0's list,
or with no workforce estimate, is skipped and said so.
"""

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.discover import gaps  # noqa: E402


def read(path: str) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:  # the export starts with a BOM
        return list(csv.DictReader(f))


def build(workforce_csv: str, profiles_csv: str, measured: str, store: Path = gaps.STORE) -> list[str]:
    """Writes the files; returns the countries written."""
    known = set(gaps.data()["countries"])
    by_country: dict[str, dict] = {}
    for r in read(workforce_csv):
        c = by_country.setdefault(r["country"], {"workforce": {}, "profiles": {}})
        c["workforce"][r["job_family"]] = c["workforce"].get(r["job_family"], 0) + int(float(r["workforce"] or 0))
    for r in read(profiles_csv):
        c = by_country.setdefault(r["country"], {"workforce": {}, "profiles": {}})
        old = c["profiles"].get(r["job_family"], [0, 0, 0])
        c["profiles"][r["job_family"]] = [o + int(r[k] or 0) for o, k in zip(old, ("profiles", "junk_a", "junk_b"))]

    store.mkdir(parents=True, exist_ok=True)
    written = []
    for country, rows in sorted(by_country.items()):
        if country not in known:
            print(f"skipped {country}: not one of Step 0's countries")
            continue
        try:  # the same check as a live query: no workforce estimate, no file
            gaps.numbers(country, rows["workforce"].items(), [(k, *v) for k, v in rows["profiles"].items()])
        except RuntimeError as exc:
            print(f"skipped {country}: {exc}")
            continue
        doc = {"country": country, "measured": measured, "source": "trino",
               "queries": "app/discover/gaps.py workforce_sql and profiles_sql",
               "workforce": dict(sorted(rows["workforce"].items())),
               "profiles": dict(sorted(rows["profiles"].items()))}
        (store / f"{gaps.slug(country)}.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        written.append(country)
    return written


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("workforce_csv")
    p.add_argument("profiles_csv")
    p.add_argument("--measured", default=datetime.now().strftime("%Y-%m-%dT%H:%M"),
                   help="when the queries ran (default: now)")
    args = p.parse_args(argv)
    written = build(args.workforce_csv, args.profiles_csv, args.measured)
    print(f"{len(written)} country files in {gaps.STORE}: {', '.join(written)}")
    return 0 if written else 1


if __name__ == "__main__":
    sys.exit(main())
