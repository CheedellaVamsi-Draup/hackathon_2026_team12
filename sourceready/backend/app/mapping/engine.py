"""Map a source's columns to ours, using the column name AND the values inside it.

Every column of the file is in the result, as one of these decisions:
  mapped          - it has a target. `confidence` says how sure we are; "none" means a person
                    should check it.
  column_addition - only from the AI step: no DPD column holds it, so `new_column` proposes
                    one to add.
  left_to_decide  - no target yet. A person (or the AI step) decides; a column nobody maps is
                    not loaded. `needs_ai` lists these.
There is no "not needed": a column we think has no place in a profile is left to decide, with
the reason, so the person can still map it.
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
# The decisions a column can end with. Only the AI proposes column additions: the rules can't
# tell a new kind of information from one they don't recognise.
DECISIONS = ("mapped", "column_addition", "left_to_decide")
# A column unique in fewer rows than this says nothing about the whole file, so no key is offered.
MIN_ROWS_FOR_KEY = 200


# A job title or a place kept with the current job is still the person's job title or place.
SAME = {"currentPositions.title": "title", "currentPositions.raw_title": "title", "currentPositions.location": "location"}


def filled(targets) -> set[str]:
    """Our columns these targets fill, with the key column a current job's field stands for."""
    return set(targets) | {SAME[t] for t in targets if t in SAME}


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
    # Each column's best-scoring target, used as a guess when nothing better maps it.
    guesses: dict[str, tuple[float, str]] = {}

    for col in table.columns:
        out[col.name] = {
            "source_column": col.name, "decision": "left_to_decide", "targets": [], "confidence": "none",
            "reason": "", "how": "", "warnings": [], "fill_pct": round(100 * col.fill, 1),
            "distinct": col.distinct, "examples": col.examples, "new_column": None,
        }
        row = out[col.name]
        scored = sorted(((*_score(col, t), t["id"]) for t in spec["targets"]), key=lambda s: -s[0])
        best, why, target_id = scored[0]
        guesses[col.name] = (best, target_id)
        skip = next((s["why"] for s in spec["skip"] if re.search(s["names"], col.key)), None)
        if col.fill < ALMOST_EMPTY:
            row.update(reason=f"Only {_pct(col.fill)} of rows have a value." if col.filled else "Every row is empty.")
        elif best >= ACCEPT:
            candidates[target_id].append((best, col, why))
        elif skip:
            row.update(reason=skip)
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
                row.update(reason=f"Only {_pct(col.fill)} of rows have a value, against {_pct(winner.fill)} for "
                                  f"{winner.name}. It could fill gaps later.")
            elif col is winner or is_part:
                chosen.setdefault(target_id, []).append(col)
                row.update(decision="mapped", targets=[target_id], reason=why, how=target.get("how", ""),
                           confidence="high" if score >= HIGH and col.fill >= 0.3 else "medium")
            else:
                extra = " It belongs to the same group as the company column." if prefix and _prefix(winner.key) == prefix else ""
                row.update(reason=f"{winner.name} is the better fit for {target['label']}.{extra}")

    # Location waits for the company, so both come from the same group of columns.
    for target_id in sorted(candidates, key=lambda t: "same_group_as" in targets[t]):
        if candidates[target_id]:
            choose(target_id, candidates[target_id])

    # No column of its own (a licence file has no job title): say which column could also fill
    # it. A column keeps one target, so this is a note for the person, not a second target.
    for target_id, target in targets.items():
        if target_id in chosen:
            continue
        for other in target.get("fallback_from", []):
            if other in chosen:
                col = chosen[other][0]
                out[col.name]["warnings"].append(
                    f"The source has no {target['label'].lower()} column. This one could fill it too: change it "
                    f"to {target['label']} if that matters more. It has {col.distinct} different values.")
                break

    # Every column with a value gets one target: the best-scoring one when nothing above picked
    # it, marked for a person to check. Only a column with no value at all is left to decide.
    for col in table.columns:
        row = out[col.name]
        best, target_id = guesses[col.name]
        if row["targets"] or not col.filled or best <= 0:
            continue
        label = targets[target_id]["label"]
        row.update(decision="mapped", targets=[target_id], confidence="none",
                   reason=f"{row['reason']} Best guess from the name and values: {label}.".strip())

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

    mapped = [c for c in table.columns if out[c.name]["decision"] == "mapped"]
    key = _find_key(table, mapped) if table.rows >= MIN_ROWS_FOR_KEY else []
    if key:
        note = f"{' + '.join(key)} is unique in these {table.rows:,} rows. Check it on the full file before using it as the key."
        categories = _key_parts(table, mapped)[1]
        if len(key) == 1 and categories:
            note += f" If it repeats there, try {categories[0].name} + {key[0]}."
        warnings.append(note)
    missing = [t["label"] for t in spec["targets"] if t.get("core") and t["id"] not in filled(chosen)]
    rows = [out[c.name] for c in table.columns]
    return {
        "source_type": source_type, "rows_checked": table.rows, "rows_in_file": table.rows_in_file or table.rows,
        "columns": rows, "missing_core": missing, "unique_key": key, "warnings": warnings,
        "needs_ai": [r["source_column"] for r in rows if r["decision"] == "left_to_decide"],
        "summary": {d: sum(r["decision"] == d for r in rows) for d in DECISIONS},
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
