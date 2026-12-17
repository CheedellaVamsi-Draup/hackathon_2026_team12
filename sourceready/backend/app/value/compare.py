"""What would a source add to the profiles Draup already has?

People are matched on first and last name, in the same place, and then on their line of work.
A name alone doesn't prove it is the same person, so every answer is a range, not one number.
"""

import random
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from ..mapping.engine import load_targets, map_table
from ..mapping.profiler import ORG_WORDS, Table
from . import draup

MAX_PEOPLE = 2000
MAX_GROUPS = 6
SUFFIX = {"jr", "sr", "ii", "iii", "iv", "md", "do", "phd", "mr", "mrs", "ms", "dr"}
# How a line of work is written in the source, and how people describe it in their profile.
TRADES = [
    ("Teachers", r"teacher|professor|faculty|lecturer|educator", r"teacher|professor|faculty|lecturer|educator"),
    ("Electricians", r"electrician|wireman|lineman|electrical (contractor|sign)", r"electrician|wireman|lineman|electrical (contractor|apprentice|foreman|superintendent|supervisor|technician|helper)"),
    ("Beauty and barbering", r"cosmet|barber|manicur|esthetic|\bhair|\blash\b|eyelash", r"cosmetolog|\bhair|salon|stylist|beautician|barber|\bnail tech|manicur|esthetician|aesthetician|\blash\b|eyelash|makeup"),
    ("Heating and A/C", r"\ba/c\b|hvac|air condition|refrigerat", r"hvac|\ba/c\b|air condition|\bheating\b|refrigerat"),
    ("Towing", r"\btow\b|\btowing\b|^vsf\b", r"\btow truck|\btowing\b|wrecker|roadside"),
    ("Property tax", r"property tax", r"property tax|apprais|assessor|tax collector"),
    ("Nurses", r"\bnurs(e|es|ing)\b|\brn\b|\blpn\b", r"\bnurs(e|es|ing)\b|\brn\b|\blpn\b"),
    ("Doctors", r"physician|surgeon|\bmd\b|\bdoctor\b", r"physician|surgeon|\bdoctor\b"),
    ("Lawyers", r"attorney|lawyer|\bcounsel\b", r"attorney|lawyer|\bcounsel\b"),
    ("Engineers", r"engineer", r"engineer"),
]
COMMON = {"senior", "junior", "assistant", "associate", "licensed", "certified", "registered", "apprentice", "master", "class",
          "specialist", "manager", "officer", "other", "general", "establishment", "service", "services", "limited", "full"}
PLACES = ["Anywhere", "United States", "Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado", "Connecticut", "Delaware",
          "Florida", "Georgia", "Hawaii", "Idaho", "Illinois", "Indiana", "Iowa", "Kansas", "Kentucky", "Louisiana", "Maine", "Maryland",
          "Massachusetts", "Michigan", "Minnesota", "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada", "New Hampshire",
          "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota", "Ohio", "Oklahoma", "Oregon", "Pennsylvania",
          "Rhode Island", "South Carolina", "South Dakota", "Tennessee", "Texas", "Utah", "Vermont", "Virginia", "Washington",
          "West Virginia", "Wisconsin", "Wyoming"]
NAME_SQL = "trim(regexp_replace(regexp_replace(lower(fullname), ',.*$', ''), '[^a-z ]+', ''))"
JOB_SQL = "lower(coalesce(title, '') || ' | ' || coalesce(substr(headline, 1, 200), ''))"


def split_name(full: str) -> tuple[str, str] | None:
    """("elena", "keating") from "KEATING, ELENA J" or "Elena J. Keating"."""
    clean = lambda s: [w for w in re.sub(r"[^a-z ]+", "", s.lower()).split() if w not in SUFFIX]
    last, comma, first = full.partition(",")
    if comma and clean(first):
        first, last = clean(first), clean(last)
        return (first[0], last[-1]) if last else None
    words = clean(last)
    return (words[0], words[-1]) if len(words) > 1 else None


def line_of_work(job: str) -> tuple[str, str]:
    """(group, words to look for in a profile). Only a-z, spaces, / and | go into the query."""
    for label, source, profile in TRADES:
        if re.search(source, job, re.I):
            return label, profile
    words = [w for w in re.findall(r"[a-z]{5,}", job.lower()) if w not in COMMON]
    return "Other", "|".join(dict.fromkeys(w[:7] for w in words[:2]))


def _place_sql(place: str) -> str:
    if place not in PLACES:
        raise ValueError("Choose a place from the list.")
    if place == "Anywhere":
        return "fullname IS NOT NULL"
    if place == "United States":
        return "fullname IS NOT NULL AND msa LIKE '%United States%'"
    # The state alone isn't enough: most people in New Jersey are stored under Greater New York City, New York.
    return f"fullname IS NOT NULL AND (state = '{place}' OR regexp_like(location, '(?i)(^|, ){place}(, (United States|USA?))?$'))"


def _columns(table: Table, chosen: dict[str, list[str]]) -> dict[str, list]:
    by_name = {c.name: c for c in table.columns}
    out: dict[str, list] = {}
    for source, targets in chosen.items():
        for target in targets:
            if source in by_name:
                out.setdefault(target, []).append(by_name[source])
    return out


def read_people(table: Table, columns: dict[str, list]) -> tuple[list[dict], dict[str, int]]:
    names = columns.get("fullName")
    if not names:
        raise ValueError("No name column is mapped, so people can't be compared. Map the name column first.")
    # First name before last name, however the file orders them.
    names = sorted(names, key=lambda c: 2 if re.search("last|surname|family", c.key) else 1 if "middle" in c.key else 0)
    jobs = next((columns[t] for t in ("title", "certification.name", "specialty") if t in columns), [])
    people, left_out, seen = [], {"Businesses, not people": 0, "No full name": 0, "Outside the place": 0, "Repeated rows": 0}, set()
    places = columns.get("location", [])
    for i in range(table.rows):
        full = " ".join(c.values[i] for c in names if c.values[i])
        job = " ".join(c.values[i] for c in jobs if c.values[i])
        name = split_name(full)
        key = (full.lower(), job.lower(), tuple(c.values[i] for c in places))
        if ORG_WORDS.search(full) or "establishment" in job.lower():
            left_out["Businesses, not people"] += 1
        elif not name:
            left_out["No full name"] += 1
        elif any(re.search(r"out of state", c.values[i], re.I) for c in places):
            left_out["Outside the place"] += 1
        elif key in seen:
            left_out["Repeated rows"] += 1
        else:
            seen.add(key)
            group, words = line_of_work(job)
            people.append({"first": name[0], "last": name[1], "group": group, "words": words})
    return people, {k: n for k, n in left_out.items() if n}


def _match_sql(people: list[dict], place: str) -> str:
    rows = ",".join(f"({i},'{p['first']}','{p['last']}','{p['words'] or '-none-'}')" for i, p in enumerate(people))
    return f"""WITH s(id, f, l, w) AS (VALUES {rows}),
d AS (SELECT split_part(n, ' ', 1) f, element_at(split(n, ' '), -1) l, job, job <> ' | ' has_title, has_job, has_skills, has_licence FROM (
  SELECT {NAME_SQL} n, {JOB_SQL} job, coalesce(cardinality(currentpositions), 0) > 0 has_job, coalesce(cardinality(synon_skills), 0) > 0 has_skills,
    any_match(coalesce(certification, ARRAY[]), c -> coalesce(c.licensenumber, '') <> '') has_licence
  FROM {draup.table()} WHERE {_place_sql(place)}) WHERE n LIKE '% %')
SELECT s.id, count(*), count_if(regexp_like(d.job, s.w)), bool_or(regexp_like(d.job, s.w) AND has_title), bool_or(regexp_like(d.job, s.w) AND has_job),
  bool_or(regexp_like(d.job, s.w) AND has_skills), bool_or(regexp_like(d.job, s.w) AND has_licence)
FROM s JOIN d ON s.f = d.f AND s.l = d.l GROUP BY 1"""


def _size_sql(groups: list[tuple[str, str]], place: str) -> str:
    counts = ", ".join(f"count_if(regexp_like(job, '{words}'))" for _, words in groups)
    return f"SELECT {counts} FROM (SELECT {JOB_SQL} job FROM {draup.table()} WHERE {_place_sql(place)})"


def compare(table: Table, place: str, source_name: str, chosen: dict[str, list[str]] | None = None, query=draup.query) -> dict:
    chosen = chosen or {c["source_column"]: c["targets"] for c in map_table(table)["columns"] if c["targets"]}
    columns = _columns(table, chosen)
    _place_sql(place)
    everyone, left_out = read_people(table, columns)
    if not everyone:
        raise ValueError("No people were found in this file.")
    people = everyone if len(everyone) <= MAX_PEOPLE else random.Random(1).sample(everyone, MAX_PEOPLE)

    words = {}
    for p in people:
        if p["group"] != "Other":
            words.setdefault(p["group"], p["words"])
    groups = list(words.items())[:MAX_GROUPS]
    with ThreadPoolExecutor(2) as pool:
        match = pool.submit(query, _match_sql(people, place))
        size = pool.submit(query, _size_sql(groups, place)) if groups else None
        found, sizes = {r[0]: r[1:] for r in match.result()}, dict(zip(words, size.result()[0])) if size else {}

    tally: dict[str, dict] = {}
    have = {"Job title": 0, "Company": 0, "Skills": 0, "Licence number": 0}
    for i, p in enumerate(people):
        row = tally.setdefault(p["group"], {"label": p["group"], "in_source": 0, "in_draup": sizes.get(p["group"]), "new": 0, "already": 0, "unsure": 0})
        row["in_source"] += 1
        same_name, same_job, *flags = found.get(i, (0, 0, False, False, False, False))
        row["new" if not same_name else "already" if same_job else "unsure"] += 1
        if same_job:
            for label, yes in zip(have, flags):
                have[label] += bool(yes)
    rows = sorted(tally.values(), key=lambda g: (g["label"] == "Other", -g["in_source"]))
    already = sum(g["already"] for g in rows)
    return finish(source_name, place, rows, [{"label": k, "have": n, "of": already} for k, n in have.items()], left_out,
                  chosen_targets=set(columns), total=len(everyone), sampled=len(people) < len(everyone))


def finish(source_name: str, place: str, groups: list[dict], have: list[dict], left_out: dict, chosen_targets: set[str], total: int, sampled: bool) -> dict:
    compared = sum(g["in_source"] for g in groups)
    new, already, unsure = (sum(g[k] for g in groups) for k in ("new", "already", "unsure"))
    labels = {t["id"]: t["label"] for t in load_targets("profile")["targets"]}
    brings = [labels[t] for t in labels if t in chosen_targets]
    missing = [labels[t] for t in ("title", "currentPositions.companyName", "location", "skills", "education.university", "linkedin_url") if t not in chosen_targets]
    gaps = [h["label"] for h in have if h["of"] and h["have"] < 0.5 * h["of"] and (h["label"] in brings or (h["label"] == "Company" and "Current company" in brings))]
    low, high = new / compared, 1 - already / compared
    where = "Draup" if place == "Anywhere" else f"Draup's {place} profiles"
    if low >= 0.25:
        value, reason = "high", f"At least {low:.0%} of these people have no one with the same name in {where}."
    elif low >= 0.1 or gaps:
        value, reason = "medium", (f"At least {low:.0%} of these people look new to {where}."
                                   + (f" It would also fill {' and '.join(g.lower() for g in gaps)} for people we have." if gaps else ""))
    else:
        value, reason = "low", f"Only {low:.0%} of these people are clearly new to {where}, and it fills few gaps."
    return {"source_name": source_name, "place": place, "compared": compared, "total": total, "sampled": sampled,
            "new": new, "already": already, "unsure": unsure, "new_low_pct": round(100 * low), "new_high_pct": round(100 * high),
            "value": value, "reason": reason, "groups": groups, "have": have, "fills": gaps, "brings": brings, "missing": missing,
            "left_out": [{"label": k, "count": n} for k, n in left_out.items()], "checked_at": datetime.now(timezone.utc).isoformat()}
