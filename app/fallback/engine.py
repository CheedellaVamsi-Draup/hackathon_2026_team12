"""Map a source's columns to ours, using the column name AND the values inside it.

Every column ends as one of:
  map   - we know where it goes
  skip  - we know we don't need it
  review - we can't tell; a person (or the AI step) decides. `needs_ai` lists these.
"""

import json
import re
from functools import cache
from pathlib import Path

from .profiler import Column, Table

TARGETS_DIR = Path(__file__).parent / "targets"
NAME_SCORE, VALUES_FIT, VALUES_CLASH = 0.6, 0.35, -0.45
HIGH, ACCEPT = 0.9, 0.5
ALMOST_EMPTY = 0.05


@cache
def load_targets(source_type: str) -> dict:
    path = TARGETS_DIR / f"{source_type}.json"
    if path not in TARGETS_DIR.glob("*.json"):
        raise ValueError(f"No column list for source type '{source_type}' yet.")
    return json.loads(path.read_text())


def _pct(x: float) -> str:
    return f"{x:.0%}" if x == 0 or x >= 0.01 else "under 1%"


def _score(col: Column, target: dict) -> tuple[float, str]:
    if not re.search(target["names"], col.key):
        return 0.0, ""
    if target.get("not_names") and re.search(target["not_names"], col.key):
        return 0.0, ""
    # Added in this project: the rules read flat values only, so a column of JSON lists or
    # objects (job history, schools) is left to the AI or a person.
    if col.share("json") > 0.5:
        return NAME_SCORE + VALUES_CLASH, f"The name fits {target['label']}, but the values are nested JSON lists or objects."
    clash = col.share(*target.get("bad_values", []))
    # A 5-digit number reads as a ZIP, so it is no evidence against a number column.
    if "number" in target["values"]:
        clash -= col.share("zip") if "zip" in target.get("bad_values", []) else 0
    if clash > 0.5:
        kind = next(iter(col.kinds), "other").replace("_", " ")
        return NAME_SCORE + VALUES_CLASH, f"The name fits {target['label']}, but the values look like: {kind}."
    fits = col.share(*target["values"]) + (col.share("zip") if "number" in target["values"] else 0)
    if fits >= 0.5:
        return NAME_SCORE + VALUES_FIT, f"The name and the values both fit {target['label']}."
    return NAME_SCORE, f"The name fits {target['label']}. The values neither confirm nor rule it out."


def _prefix(key: str) -> str:
    return key.split("_", 1)[0]


def _name_note(col: Column) -> str:
    if sum("," in v for v in col.values) > 0.5 * max(col.filled, 1):
        return 'Names are written "SURNAME, FIRST". Turn them round and fix the capitals.'
    return "Join the name columns if there are several, then fix the capitals."


def _same_share(a: Column, b: Column) -> float:
    """Share of a's filled rows holding the same words as b: "KEN ROBBINS" = "ROBBINS, KEN"."""
    def words(v):
        return sorted(re.findall(r"[a-z0-9']+", v.lower()))
    both = [(x, y) for x, y in zip(a.values, b.values) if x]
    return sum(words(x) == words(y) for x, y in both) / len(both) if both else 0.0


def _find_key(table: Table, picked: list[Column]) -> list[str]:
    """The ID column that tells rows apart, with a category beside it when the same ID
    repeats across categories (licence 1234 exists for electricians and for barbers).
    Every row must differ: on a sample, a few repeats mean many in the full file.
    Dates, names and places are never part of a key: they only look unique by chance."""
    ids, categories = _key_parts(table, picked)
    for group in [(c,) for c in ids] + [(k, c) for c in ids for k in categories]:
        if len(set(zip(*(c.values for c in group)))) == table.rows:
            return [c.name for c in group]
    return []


def _key_parts(table: Table, picked: list[Column]) -> tuple[list[Column], list[Column]]:
    ids = [c for c in picked if c.fill > 0.99 and c.share("number", "zip", "code", "url") > 0.5
           and c.distinct > 0.2 * table.rows]
    categories = [c for c in picked if c.fill > 0.9 and c.distinct < 0.1 * table.rows
                  and _part_kind(c.key) == "whole"]
    return ids, categories


def map_table(table: Table, source_type: str = "profile") -> dict:
    spec = load_targets(source_type)
    targets = {t["id"]: t for t in spec["targets"]}
    out: dict[str, dict] = {}
    candidates: dict[str, list[tuple[float, Column, str]]] = {t: [] for t in targets}

    for col in table.columns:
        out[col.name] = {
            "source_column": col.name, "decision": "review", "targets": [], "confidence": "none",
            "reason": "", "how": "", "warnings": [], "fill_pct": round(100 * col.fill, 1),
            "distinct": col.distinct, "examples": col.examples,
        }
        row = out[col.name]
        scored = sorted(((*_score(col, t), t["id"]) for t in spec["targets"]), key=lambda s: -s[0])
        best, why, target_id = scored[0]
        skip = next((s["why"] for s in spec["skip"] if re.search(s["names"], col.key)), None)
        if col.fill < ALMOST_EMPTY:
            row.update(decision="skip", confidence="high", reason=f"Only {_pct(col.fill)} of rows have a value." if col.filled else "Every row is empty.")
        elif best >= ACCEPT:
            candidates[target_id].append((best, col, why))
        elif skip:
            row.update(decision="skip", confidence="high", reason=skip)
        else:
            row["reason"] = why or "The name doesn't match any of our columns."

    chosen: dict[str, list[Column]] = {}

    def choose(target_id: str, entries: list[tuple[float, Column, str]]):
        target = targets[target_id]
        group = chosen.get(target.get("same_group_as", ""), [])
        prefix = _prefix(group[0].key) if group else None

        def rank(entry):
            return (entry[0] >= HIGH, _prefix(entry[1].key) == prefix, entry[1].fill)

        entries = sorted(entries, key=rank, reverse=True)
        winner = entries[0][1]
        for score, col, why in entries:
            row = out[col.name]
            # First name + last name, or city + state, are parts of one target. They belong
            # together when they share a prefix, or when neither says whose it is.
            together = (_prefix(col.key) == _prefix(winner.key) or _part_kind(col.key) == "suff"
                        or (_is_bare(col.key) and _is_bare(winner.key)))
            is_part = target.get("parts") and together and _part_kind(col.key) != _part_kind(winner.key)
            if is_part and "same_group_as" in target and col.fill < 0.3 * winner.fill:
                row.update(decision="skip", confidence="medium",
                           reason=f"Only {_pct(col.fill)} of rows have a value, against {_pct(winner.fill)} for "
                                  f"{winner.name}. It could fill gaps later.")
            elif col is winner or is_part:
                chosen.setdefault(target_id, []).append(col)
                row.update(decision="map", targets=[target_id], reason=why, how=target.get("how", ""),
                           confidence="high" if score >= HIGH and col.fill >= 0.3 else "medium")
            else:
                extra = " It belongs to the same group as the company column." if prefix and _prefix(winner.key) == prefix else ""
                row.update(decision="skip", confidence="medium",
                           reason=f"{winner.name} is the better fit for {target['label']}.{extra}")

    # Location waits for the company, so both come from the same group of columns.
    for target_id in sorted(candidates, key=lambda t: "same_group_as" in targets[t]):
        if candidates[target_id]:
            choose(target_id, candidates[target_id])

    # No column of its own (a licence file has no job title): use the next best one.
    for target_id, target in targets.items():
        if target_id in chosen:
            continue
        for other in target.get("fallback_from", []):
            if other in chosen:
                col = chosen[other][0]
                chosen[target_id] = [col]
                row = out[col.name]
                row["targets"].append(target_id)
                row["confidence"] = "medium"
                row["warnings"].append(
                    f"The source has no {target['label'].lower()} column, so this also fills it. "
                    f"It has {col.distinct} different values: check that each one reads like a {target['label'].lower()}.")
                break

    warnings = []
    name = chosen.get("fullName", [])
    company = chosen.get("currentPositions.companyName", [])
    if name:
        for col in name:
            out[col.name]["how"] = _name_note(col)
        orgs = name[0].share("org_name")
        if orgs > 0.5:
            warnings.append(f"{_pct(orgs)} of the names look like businesses. This may not be a list of people.")
        elif orgs > 0.01:
            warnings.append(f"{_pct(orgs)} of the names look like businesses. Load only the rows that are people.")
    if company:
        row = out[company[0].name]
        row["how"] = "Match to our company list."
        same = _same_share(company[0], name[0]) if len(name) == 1 else 0.0
        if same > 0.05:
            row["confidence"] = "medium"
            row["how"] = f"Use it only when it differs from {name[0].name}, then match to our company list."
            row["warnings"].append(f"{_pct(same)} of rows repeat the person's own name here instead of a company.")
    for col in chosen.get("location", []):
        out[col.name]["how"] = ("Add the state and country, then match to our location list."
                                if "county" in col.key else "Match to our location list.")
        odd = sorted({v for v in col.values if re.search(r"out of|unknown|foreign|other", v, re.I)})
        if odd:
            out[col.name]["warnings"].append(f"Not a place: {', '.join(odd[:3])}. Leave the location empty for these.")
    if table.uneven_rows:
        warnings.append(f"{table.uneven_rows:,} rows have more or fewer values than the header. "
                        "Their later columns may be shifted.")

    mapped = [c for c in table.columns if out[c.name]["decision"] == "map"]
    key = _find_key(table, mapped)
    if key:
        note = f"{' + '.join(key)} is unique in these {table.rows:,} rows. Check it on the full file before using it as the key."
        categories = _key_parts(table, mapped)[1]
        if len(key) == 1 and categories:
            note += f" If it repeats there, try {categories[0].name} + {key[0]}."
        warnings.append(note)
    missing = [t["label"] for t in spec["targets"] if t.get("core") and t["id"] not in chosen]
    rows = [out[c.name] for c in table.columns]
    return {
        "source_type": source_type, "rows_checked": table.rows, "columns": rows,
        "missing_core": missing, "unique_key": key, "warnings": warnings,
        "needs_ai": [r["source_column"] for r in rows if r["decision"] == "review"],
        "summary": {d: sum(r["decision"] == d for r in rows) for d in ("map", "skip", "review")},
    }


PARTS = ("first", "given", "middle", "last", "surname", "family", "suff", "city", "state", "county", "country")


def _is_bare(key: str) -> bool:
    """city_town and state are bare; business_county says whose county it is."""
    return key.startswith(PARTS)


def _part_kind(key: str) -> str:
    for part in PARTS:
        if re.search(rf"(^|_){part}", key):
            return {"given": "first", "surname": "last", "family": "last"}.get(part, part)
    return "whole"
