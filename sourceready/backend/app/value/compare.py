"""What would a source add to the profiles Draup already has?

People are matched on first and last name, in the same place, and then on their line of work.
A name alone doesn't prove it is the same person, so every answer is a range, not one number.
"""

import random
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import lru_cache

from ..mapping.engine import SAME, load_targets, map_table
from ..mapping.profiler import ORG_WORDS, Table
from . import draup

MAX_PEOPLE = 2000
MAX_GROUPS = 6
SUFFIX = {"jr", "sr", "ii", "iii", "iv", "md", "do", "phd", "mr", "mrs", "ms", "dr"}
# How a line of work is written in the source, and how people describe it in their profile.
TRADES = [
    ("Teachers", r"teacher|professor|faculty|lecturer|educator", r"teacher|professor|faculty|lecturer|educator"),
    ("Electricians", r"electrician|wireman|lineman|electrical (contractor|sign)", r"electrician|wireman|lineman|electrical (contractor|apprentice|foreman|superintendent|supervisor|technician|helper)"),
    ("Beauty and barbering", r"cosmet|barber|manicur|\bnail tech|esthetic|\bhair|\blash\b|eyelash", r"cosmetolog|\bhair|salon|stylist|beautician|barber|\bnail tech|manicur|esthetician|aesthetician|\blash\b|eyelash|makeup"),
    ("Heating and A/C", r"\ba/c\b|hvac|air condition|refrigerat", r"hvac|\ba/c\b|air condition|\bheating\b|refrigerat"),
    ("Towing", r"\btow\b|\btowing\b|^vsf\b", r"\btow truck|\btowing\b|wrecker|roadside"),
    ("Property tax", r"property tax", r"property tax|apprais|assessor|tax collector"),
    ("Nurses", r"\bnurs(e|es|ing)\b|\brn\b|\blpn\b|\bnp\b", r"\bnurs(e|es|ing)\b|\brn\b|\blpn\b"),
    ("Doctors", r"physician|surgeon|\bmd\b|\bdoctor\b", r"physician|surgeon|\bdoctor\b"),
    ("Lawyers", r"attorney|lawyer|\bcounsel\b", r"attorney|lawyer|\bcounsel\b"),
    ("Financial advisers", r"(financial|wealth|investment) (advis|planner)", r"(financial|wealth|investment|private client) advis|financial planner|paraplanner|wealth manage"),
    ("Engineers", r"engineer", r"engineer"),
    ("Plumbers", r"plumb|pipefit", r"plumb|pipefit"),
    ("Carpenters and welders", r"carpent|\bweld|cabinetmak", r"carpent|\bweld|cabinetmak"),
    ("Mechanics", r"mechanic\b|millwright", r"mechanic\b|millwright"),
    ("Drivers", r"\bdriver\b|chauffeur", r"\b(truck|delivery|bus|van|cdl|taxi) driver|chauffeur"),
    ("Security guards", r"security (guard|officer)", r"security (guard|officer)"),
    ("Pharmacy workers", r"pharmac(ist|y)", r"pharmac(ist|y)"),
    ("Dental workers", r"dentist|dental", r"dentist|dental"),
    ("Accountants", r"accountant|\bc\.?p\.?a\b", r"accountant|\bcpa\b"),
    ("Real estate agents", r"real estate|realtor|(?<!insurance )(?<!mortgage )(?<!customs )(?<!freight )\bbroker\b", r"real estate (agent|broker|sales)|realtor"),
    ("Massage therapists", r"massage", r"massage therap|masseu"),
    ("Physical and speech therapists", r"(physical|occupational|respiratory) therap|respiratory (care|pract)|speech.{0,3}lang|athletic trainer", r"(physical|occupational|respiratory) therap|speech.{0,3}lang|athletic trainer"),
    ("Counselors and social workers", r"counsell?or|social work|psycholog|marriage and family|substance use|behavior tech", r"counsell?or|social work|psycholog|psychotherap|behavior (tech|analyst)"),
    ("Medical assistants", r"(medical|health care) assistant|phlebotom", r"(medical|health ?care) assistant|phlebotom"),
    ("Emergency medical workers", r"emergency medical|paramedic|\bemt\b|\bems\b", r"emergency medical|paramedic|\bemt\b"),
    ("Medical technicians", r"radiolog|x-?ray|surgical tech|sonograph", r"radiolog|x-?ray|surgical tech|sonograph"),
    ("Veterinary workers", r"veterinar", r"veterinar"),
    ("Eye care workers", r"optomet|optician", r"optomet|optician"),
]
BLUE_COLLAR = {"Electricians", "Beauty and barbering", "Heating and A/C", "Towing", "Plumbers", "Carpenters and welders", "Mechanics", "Drivers"}
COMMON = {"senior", "junior", "assistant", "associate", "licensed", "certified", "registered", "apprentice", "master", "class",
          "specialist", "manager", "officer", "other", "general", "establishment", "service", "services", "limited", "full"}
COUNTRIES = ["Argentina", "Australia", "Belgium", "Brazil", "Canada", "Chile", "Colombia", "Egypt", "France", "Germany", "India",
             "Indonesia", "Ireland", "Italy", "Japan", "Malaysia", "Mexico", "Netherlands", "New Zealand", "Nigeria", "Pakistan", "Philippines",
             "Poland", "Portugal", "Saudi Arabia", "Singapore", "South Africa", "South Korea", "Spain", "Sweden", "Switzerland", "Turkey",
             "United Arab Emirates", "United Kingdom"]
PLACES = ["Anywhere", "United States", *COUNTRIES, "Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado", "Connecticut", "Delaware",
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


@lru_cache(maxsize=100_000)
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
    if place in COUNTRIES:
        return f"fullname IS NOT NULL AND (msa LIKE '%, {place}' OR regexp_like(location, '(?i)(^|, ){place}$'))"
    # The state alone isn't enough: most people in New Jersey are stored under Greater New York City, New York.
    return f"fullname IS NOT NULL AND (state = '{place}' OR regexp_like(location, '(?i)(^|, ){place}(, (United States|USA?))?$'))"


JOB_FIELDS = ("title", "certification.name", "clinician_type", "specialty")


def _columns(table: Table, chosen: dict[str, list[str]]) -> dict[str, list]:
    by_name = {c.name: c for c in table.columns}
    out: dict[str, list] = {}
    for source, targets in chosen.items():
        # A column can go to education as a whole, which fills the school too.
        for target in dict.fromkeys("education.university" if t == "education" else t for t in targets):
            if source in by_name:
                out.setdefault(target, []).append(by_name[source])
    for target, same in SAME.items():
        if target in out and same not in out:
            out[same] = out[target]
    return out


def _where_column(columns: list):
    """The column to group places by: a county, city or state rather than a street address."""
    ranked = [c for word in ("county", "city", "metro", "state", "location", "region", "country") for c in columns if word in c.key and "code" not in c.key]
    return next((c for c in ranked if c.distinct > 1), None)


def _tidy_place(value: str, column) -> str:
    """"HOUSTON TX 77002" becomes "Houston, TX", and "FORT BEND" in a county column "Fort Bend County"."""
    place = re.sub(r"[\s,]*\b\d{5}(-\d{4})?$", "", value).strip()
    state = re.fullmatch(r"(.*?)[ ,]+([A-Z]{2})", place)
    if state:
        place = f"{state[1].title() if state[1].isupper() else state[1]}, {state[2]}"
    elif place.isupper() and len(place) > 3:
        place = place.title()
    return f"{place} County" if place and "county" in column.key and "county" not in place.lower() else place


def make_card(table: Table, columns: dict[str, list]) -> dict:
    """The fullest person, as a profile. Contact details are never shown."""
    def get(i, *targets):
        for target in targets:
            found = [c.values[i] for c in columns.get(target, []) if c.values[i]]
            if found:
                return found
        return []

    def build(i):
        names = sorted(columns["fullName"], key=lambda c: 2 if re.search("last|surname|family", c.key) else 1 if "middle" in c.key else 0)
        full = " ".join(c.values[i] for c in names if c.values[i])
        last, comma, first = full.partition(",")
        full = f"{first.strip()} {last.strip()}" if comma and set(re.findall(r"[a-z]+", first.lower())) - SUFFIX else full
        where = _where_column(columns.get("location", []))
        skills = [s.strip() for v in get(i, "skills") for s in re.split(r"[;|,]", v) if s.strip()]
        job = " ".join(get(i, "title", "certification.name", "specialty"))
        return {"name": full.title() if full.isupper() else full, "title": job, "company": " ".join(get(i, "currentPositions.companyName")),
                "location": _tidy_place(where.values[i], where) if where else ", ".join(get(i, "location"))[:80], "skills": skills[:8],
                "education": " ".join(get(i, "education.university"))[:120],
                "licence": " ".join(get(i, "certification.name"))[:120], "licence_number": " ".join(get(i, "certification.licenseNumber")),
                "licence_expires": " ".join(get(i, "certification.endDate")), "job_family": None, "job_role": None, "group": line_of_work(job)[0]}

    best = None
    ended = _ended(table)
    for i in [i for i in range(table.rows) if i not in ended][:300]:
        full = " ".join(c.values[i] for c in columns["fullName"])
        if ORG_WORDS.search(full) or not split_name(full):
            continue
        card = build(i)
        score = sum(bool(v) for v in card.values()) + (card["group"] != "Other")
        if best is None or score > best[0]:
            best = (score, card)
    return best[1] if best else {}


ENDED = re.compile(r"ceased|inactive|not (registered|current|active)|expired|cancel|revok|lapse|surrender|retired|deceased|closed|suspen|deactivat|annul|inoperable|void|terminat|denied|withdrawn|pending|delinquent|relinquish|superseded|\bnot renewed", re.I)
ACTIVE = re.compile(r"active|current|registered|licensed|valid|in force|practi[sc]ing|good standing|probation|condition|renewed|issued|approved", re.I)
STATES = dict(zip("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".lower().split(),
                  PLACES[PLACES.index("Alabama"):]))


def _ended(table: Table) -> set[int]:
    """Rows about a job or licence that is over, when the source has a status column that says so."""
    best = None
    for c in table.columns:
        if "status" not in c.key or c.fill <= 0.9 or c.distinct > 60 or (best and best[0].fill >= c.fill):
            continue
        over = {v: bool(ENDED.search(v)) for v in set(c.values) if v and (ENDED.search(v) or ACTIVE.search(v))}
        known = sum(v in over for v in c.values)
        if known > 0.9 * c.filled and any(over.values()) and not all(over.values()):
            best = (c, over)
    return {i for i, v in enumerate(best[0].values) if best[1].get(v)} if best else set()


def _state_column(columns: list):
    """A column of US states, so people who live elsewhere can be left out."""
    for c in columns:
        if "state" in re.split(r"_|(?<=state)", c.key) or c.key.endswith("state"):
            filled = [v.lower() for v in c.values if v]
            if filled and sum(v in STATES or v.title() in STATES.values() for v in filled) > 0.8 * len(filled):
                return c


def read_people(table: Table, columns: dict[str, list], place: str = "Anywhere") -> tuple[list[dict], dict[str, int]]:
    names = columns.get("fullName")
    if not names:
        raise ValueError("No name column is mapped, so people can't be compared. Map the name column first.")
    # First name before last name, however the file orders them.
    names = sorted(names, key=lambda c: 2 if re.search("last|surname|family", c.key) else 1 if "middle" in c.key else 0)
    jobs = [columns[t] for t in JOB_FIELDS if t in columns]
    numbers = columns.get("certification.licenseNumber", [])
    people, left_out, seen = [], {"Businesses, not people": 0, "No full name": 0, "Outside the place": 0, "The job or licence has ended": 0, "Repeated rows": 0}, set()
    places = columns.get("location", [])
    where, ended = _where_column(places), _ended(table)
    state = _state_column(table.columns) if place in STATES.values() else None
    elsewhere = {v for v in set(state.values) if v and STATES.get(v.lower(), v.title()) != place} if state else set()
    # Rows with a place first, so a second row about the same person without one is seen as a repeat.
    for i in sorted(range(table.rows), key=lambda i: not any(c.values[i] for c in places)):
        full = " ".join(c.values[i] for c in names if c.values[i])
        # The title says what someone does. When it doesn't tell us the kind of work, the licence often does.
        said = [j for j in (" ".join(c.values[i] for c in cells if c.values[i]) for cells in jobs) if j]
        job = next((j for j in said if line_of_work(j)[0] != "Other"), said[0] if said else "")
        name = split_name(full)
        person, at = (full.lower(), job.lower()), tuple(c.values[i] for c in places)
        number = " ".join(c.values[i] for c in numbers if c.values[i])
        # The same name with the same licence number is one person, wherever they work.
        key = (*person, number) if number else (*person, at)
        if ORG_WORDS.search(full) or "establishment" in job.lower():
            left_out["Businesses, not people"] += 1
        elif not name:
            left_out["No full name"] += 1
        elif (state and state.values[i] in elsewhere) or any(re.search(r"out of state", c.values[i], re.I) for c in places):
            left_out["Outside the place"] += 1
        elif i in ended:
            left_out["The job or licence has ended"] += 1
        elif key in seen or (not number and person in seen and not any(at)):
            left_out["Repeated rows"] += 1
        else:
            seen |= {key, person}
            group, words = line_of_work(job)
            people.append({"row": i, "first": name[0], "last": name[1], "group": group, "words": words, "job": job[:80].strip(), "place": _tidy_place(where.values[i], where) if where else ""})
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
    """Per line of work: how many people Draup has, and the job families and roles it gives them."""
    labels = ", ".join(f"IF(regexp_like(job, '{words}'), '{label}')" for label, words in groups)
    return f"""SELECT g, count(*), histogram(coalesce(job_family, '')), histogram(coalesce(role, ''))
FROM (SELECT {JOB_SQL} job, job_family, element_at(job_role, 1) role FROM {draup.table()} WHERE {_place_sql(place)})
CROSS JOIN UNNEST(filter(ARRAY[{labels}], x -> x IS NOT NULL)) t(g) GROUP BY 1"""


def most_common(counts: dict[str, int], share: float) -> str | None:
    """The most common name, if at least this share of people have it."""
    named = {k: n for k, n in counts.items() if k}
    top = max(named, key=named.get, default=None)
    return top if top and named[top] >= share * sum(counts.values()) else None


def breakdown(title: str, rows: list[tuple[str, str]]) -> dict | None:
    """rows: (value, "new" | "already" | "unsure") for every person. The biggest values first."""
    tally: dict[str, Counter] = {}
    for value, kind in rows:
        if value:
            tally.setdefault(value, Counter())[kind] += 1
    top = sorted(tally.items(), key=lambda x: -sum(x[1].values()))[:MAX_GROUPS]
    if len(tally) < 2:
        return None
    return {"title": title, "others": len(tally) - len(top),
            "items": [{"label": v, "in_source": sum(c.values()), "new_pct": round(100 * c["new"] / sum(c.values()))} for v, c in top]}


def compare(table: Table, place: str, source_name: str, chosen: dict[str, list[str]] | None = None, query=draup.query) -> dict:
    chosen = chosen or {c["source_column"]: c["targets"] for c in map_table(table)["columns"] if c["targets"]}
    columns = _columns(table, chosen)
    _place_sql(place)
    everyone, left_out = read_people(table, columns, place)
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
        found, sizes = {r[0]: r[1:] for r in match.result()}, {r[0]: r[1:] for r in size.result()} if size else {}

    tally: dict[str, dict] = {}
    have = {"Job title": 0, "Company": 0, "Skills": 0, "Licence number": 0}
    kinds = []
    for i, p in enumerate(people):
        row = tally.setdefault(p["group"], {"label": p["group"], "in_source": 0, "in_draup": sizes[p["group"]][0] if p["group"] in sizes else 0 if p["group"] in dict(groups) else None, "new": 0, "already": 0, "unsure": 0})
        row["in_source"] += 1
        same_name, same_job, *flags = found.get(i, (0, 0, False, False, False, False))
        kinds.append("new" if not same_name else "already" if same_job else "unsure")
        row[kinds[-1]] += 1
        if same_job:
            for label, yes in zip(have, flags):
                have[label] += bool(yes)
    rows = sorted(tally.values(), key=lambda g: (g["label"] == "Other", -g["in_source"]))
    for g in rows:
        _, families, roles = sizes.get(g["label"], (0, {}, {}))
        g["job_family"], g["job_role"] = most_common(families, 0.2), most_common(roles, 0.4)
    card = make_card(table, columns)
    tagged = next((g for g in rows if g["label"] == card.get("group")), {})
    card = card | {"job_family": tagged.get("job_family"), "job_role": tagged.get("job_role")} if card else None
    breakdowns = [b for b in (breakdown("Location", [(p["place"], k) for p, k in zip(people, kinds)]),
                              breakdown("Job title", [(p["job"], k) for p, k in zip(people, kinds)])) if b]
    already = sum(g["already"] for g in rows)
    return finish(source_name, place, rows, [{"label": k, "have": n, "of": already} for k, n in have.items()], left_out,
                  chosen_targets=set(columns), total=len(everyone), sampled=len(people) < len(everyone), breakdowns=breakdowns, card=card)


def finish(source_name: str, place: str, groups: list[dict], have: list[dict], left_out: dict, chosen_targets: set[str], total: int, sampled: bool, breakdowns: list[dict] = (), card: dict | None = None) -> dict:
    for g in groups:
        g["new_pct"] = round(100 * g["new"] / g["in_source"])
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
            "value": value, "reason": reason, "groups": groups, "breakdowns": list(breakdowns), "card": card, "have": have, "fills": gaps, "brings": brings, "missing": missing,
            "left_out": [{"label": k, "count": n} for k, n in left_out.items()], "checked_at": datetime.now(timezone.utc).isoformat()}
