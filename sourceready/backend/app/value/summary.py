"""Draup's side of the impact analysis: counts per place and line of work, so nobody waits for the whole profiles table.

Built with `make summary` and kept in backend/data, which is never committed. Holds counts only, no people.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from . import draup
from .compare import COUNTRIES, JOB_SQL, PLACES, TRADES, most_common

FILE = Path(__file__).parents[2] / "data" / "draup_summary.json"
EVERYONE = "Everyone"
FIELDS = {
    "Job title": "coalesce(title, '') <> ''",
    "Company": "coalesce(cardinality(currentpositions), 0) > 0",
    "Location": "coalesce(msa, location, '') <> ''",
    "Skills": "coalesce(cardinality(synon_skills), 0) > 0",
    "Education": "coalesce(cardinality(education), 0) > 0",
    "Licence number": "any_match(coalesce(certification, ARRAY[]), c -> coalesce(c.licensenumber, '') <> '')",
}
STATES = [p for p in PLACES if p not in COUNTRIES and p not in ("Anywhere", "United States")]


def _list(names: list[str]) -> str:
    return ", ".join(f"'{n.lower()}'" for n in names)


def build_sql(labels: list[str]) -> str:
    """One read of the whole table. A person counts in every place they match, the same way as in the detailed check."""
    last, before = "lower(trim(element_at(split(location, ', '), -1)))", "lower(trim(element_at(split(location, ', '), -2)))"
    country = "lower(trim(element_at(split(msa, ', '), -1)))"
    places = f"""array_distinct(filter(ARRAY['anywhere', IF(msa LIKE '%United States%', 'united states'),
      IF({country} IN ({_list(COUNTRIES)}), {country}), IF({last} IN ({_list(COUNTRIES)}), {last}),
      IF(lower(state) IN ({_list(STATES)}), lower(state)), IF({last} IN ({_list(STATES)}), {last}),
      IF({last} IN ('united states', 'usa', 'us') AND {before} IN ({_list(STATES)}), {before})], x -> x IS NOT NULL))"""
    groups = ", ".join(f"IF(regexp_like(job, '{profile}'), '{label}')" for label, _, profile in TRADES if label in labels)
    everyone = f"'{EVERYONE}', " if EVERYONE in labels else ""
    fields = ", ".join(f"{sql} f{i}" for i, sql in enumerate(FIELDS.values()))
    counts = ", ".join(f"count_if(f{i})" for i in range(len(FIELDS)))
    return f"""WITH d AS (SELECT {JOB_SQL} job, {places} places, state, split_part(msa, ',', 1) city, job_family, element_at(job_role, 1) job_role, {fields}
  FROM {draup.table()} WHERE fullname IS NOT NULL),
g AS (SELECT p, g, IF(p IN ({_list(STATES)}), city, state) area, d.* FROM d
  CROSS JOIN UNNEST(places) a(p) CROSS JOIN UNNEST(filter(ARRAY[{everyone}{groups}], x -> x IS NOT NULL)) b(g)),
c AS (SELECT p, g, area, grouping(area) whole, count(*) n, ARRAY[{counts}] have,
    IF(grouping(area) = 1, approx_most_frequent(3, job_family, 500)) families, IF(grouping(area) = 1, approx_most_frequent(3, job_role, 1000)) roles
  FROM g GROUP BY GROUPING SETS ((p, g), (p, g, area)))
SELECT p, g, area, whole, n, have, families, roles FROM (
  SELECT *, row_number() OVER (PARTITION BY p, g, whole ORDER BY n DESC) r FROM c WHERE whole = 1 OR coalesce(area, '') <> '') WHERE r <= 6"""


def build(query=draup.query, labels: list[str] | None = None) -> dict:
    names = {p.lower(): p for p in PLACES}
    places: dict[str, dict] = {}
    rows = query(build_sql(labels or [EVERYONE, *(t[0] for t in TRADES)]))
    for p, g, _, whole, n, have, families, roles in rows:
        if whole:
            share = lambda counts, least: most_common({**(counts or {}), "": n - sum((counts or {}).values())}, least)
            places.setdefault(names[p], {})[g] = {"people": n, "have": dict(zip(FIELDS, have)), "areas": [],
                                                  "job_family": share(families, 0.2), "job_role": share(roles, 0.4)}
    for p, g, area, whole, n, *_ in sorted(rows, key=lambda r: -r[4]):
        if not whole:
            places[names[p]][g]["areas"].append([area, n])
    return {"built_at": datetime.now(timezone.utc).isoformat(), "places": places}


def load() -> dict:
    if not FILE.exists():
        raise draup.NotConnected("Draup's summary isn't on this computer yet. Run `make trino`, then `make summary`.")
    return json.loads(FILE.read_text())


if __name__ == "__main__":
    import os
    import sys

    for line in (Path(__file__).parents[2] / ".env").read_text().splitlines():
        if line.startswith(("DRAUP_", "TRINO_")) and "=" in line:
            os.environ.setdefault(*line.split("=", 1))
    draup.LIMIT = 1500
    # Only the kinds of work that are not counted yet, unless everything is asked for again.
    old = json.loads(FILE.read_text()) if FILE.exists() and "--all" not in sys.argv else {"places": {}}
    have = {g for place in old["places"].values() for g in place}
    missing = [g for g in [EVERYONE, *(t[0] for t in TRADES)] if g not in have]
    if not missing:
        sys.exit("Every kind of work is counted. Add --all to count again.")
    result = build(labels=missing)
    for place, groups in old["places"].items():
        result["places"][place] = groups | result["places"].get(place, {})
    FILE.parent.mkdir(exist_ok=True)
    FILE.write_text(json.dumps(result))
    print(f"Saved Draup's counts for {len(result['places'])} places.")
