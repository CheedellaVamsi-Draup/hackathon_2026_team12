"""Who would we add? How many people the source has, what they do, where they are, and what we would know about them.

Says only what the source itself holds. The count comes from the whole file when we can read it, else from the source's
own count, else from the file's size.
"""

import re
from collections import Counter

from ..mapping.profiler import Table
from .compare import JOB_FIELDS, _columns, _tidy_place, _where_column, line_of_work, read_people
from .impact import SOURCE_FIELDS

MOST = 6
YEARLY = re.compile(r"^(fiscal|payroll|calendar|reporting|report|pay)?_?year$")
# US health registers give a code for the specialty (NUCC taxonomy). Its first digits say the kind of work.
HEALTH_CODES = {"10": "Counselors and social workers", "11": "Chiropractors", "12": "Dental workers", "13": "Dietitians", "14": "Emergency medical workers",
                "15": "Eye care workers", "16": "Nurses", "17": "Other health workers", "18": "Pharmacy workers", "20": "Doctors",
                "21": "Podiatrists", "22": "Physical and respiratory therapists", "23": "Speech and hearing workers", "24": "Medical technicians",
                "36": "Nurse practitioners and physician assistants", "37": "Nursing assistants and aides", "39": "Students in health care"}


def kind(job: str) -> str:
    """"REGISTERED NURSE II" is Nurses. Work we have no group for keeps its own words."""
    code = re.match(r"(\d{2})\d[A-Z0-9]{6}X\b", job)
    if code:
        return HEALTH_CODES.get(code[1], "Other health workers")
    group = line_of_work(job)[0]
    if group != "Other":
        return group
    words = re.sub(r"^\d+\s*[-.:]\s*", "", job.split("; ")[0].strip())  # "15 - Other" is "Other"
    return (words.capitalize() if words.isupper() else words)[:60] if re.search(r"[^\W\d_]{3}", words) else ""


def _top(values: list[str]) -> dict:
    counts = Counter(v for v in values if v)
    top = counts.most_common(MOST)
    return {"items": [{"label": v, "people": n, "pct": round(100 * n / len(values))} for v, n in top], "others": len(counts) - len(top)}


def _share(tally: dict[str, int], name, part: float = 1.0) -> dict:
    """The same as _top, from rows per value. part: how many of those rows we count."""
    counts: Counter = Counter()
    for value, n in tally.items():
        counts[name(value) if value else ""] += n
    all_rows = sum(counts.values())
    del counts[""]
    top = counts.most_common(MOST)
    return {"items": [{"label": v, "people": n if part == 1 else _about(n * part), "pct": round(100 * n / all_rows)} for v, n in top], "others": len(counts) - len(top)}


def _about(n: float) -> int:
    """Two figures are as exact as an estimate gets."""
    digits = max(0, len(str(int(n))) - 2)
    return round(n / 10**digits) * 10**digits


def describe(table: Table, chosen: dict[str, list[str]], whole: bool, total: int | None = None, estimated: bool = False, stated: str = "", count_by=None) -> dict:
    """count_by: gives the rows per value of a column in the whole source, when its portal can count them. total: rows in the source, when only the first ones were read. stated: what the website itself says, such as "About 1,200"."""
    columns = _columns(table, chosen)
    entity = next((c for c in table.columns if c.name == "Entity Type Code"), None)  # NPPES: 1 is a person, 2 an organisation
    people, left_out = read_people(table, columns)
    if entity:
        everyone, people = people, [p for p in people if entity.values[p["row"]] == "1"]
        left_out["Businesses, not people"] = left_out.get("Businesses, not people", 0) + len(everyone) - len(people)
    if not people:
        raise ValueError("No people were found in this source.")
    # A payroll file has a row per person for every year. Only the latest year is counted.
    year, part = next((c for c in table.columns if YEARLY.search(c.key)), None), 1.0
    years = {int(v): n for v, n in ((count_by(year.name) if year and total and count_by else None) or {}).items() if re.fullmatch(r"(19|20)\d\d", v)}
    if year and not years and not whole:
        total, stated = None, ""  # the rows would count everyone again for every year
    if years:
        usual = sorted(years.values())[len(years) // 2]
        latest = max((y for y, n in years.items() if n >= usual / 2), default=max(years))
        part, total = years[latest] / sum(years.values()), years[latest]
    if whole:
        count, about, note = len(people), False, "Counted in the whole file."
    elif total:
        # Not every row is a person. The rows we read say how many are.
        share = (len(people) + left_out.get("Repeated rows", 0)) / table.rows
        count, about = (_about(total * share), True) if estimated or share < 1 else (total, False)
        note = "The source's own count." if not about else "Worked out from the size of the file and its first rows." if estimated else f"Worked out from the source's {total:,} rows and the ones we read."
        if part < 1:
            note = f"Only {latest} is counted, because the source lists people again every year."
    elif re.search(r"\d", stated):
        count, about, note = int(re.sub(r"\D", "", stated)), not stated.startswith("At least"), "From the website itself."
        if stated.startswith("At least"):
            note = "Seen on the pages we opened. The site may have more."
    else:
        count, about, note = None, False, "The source lists people again every year, and we could not count one year." if year else "The source doesn't say how many people it has."
    rows = [p["row"] for p in people]
    fields = []
    for label, targets in SOURCE_FIELDS.items():
        cells = [c for t in targets for c in columns.get(t, [])]
        # A specialty or a licence says what someone does, but it isn't their job title.
        if label == "Job title" and not {"title", "currentPositions.title"} & set(columns):
            label = "Specialty or licence"
        fields.append({"label": label, "pct": round(100 * sum(any(c.values[i] for c in cells) for i in rows) / len(rows)) if cells else 0})
    kinds, places, counted = _top([kind(p["job"]) for p in people]), _top([p["place"] for p in people]), whole
    if count_by and not whole:
        # The job column that says the most about the kind of work.
        jobs = [c for t in JOB_FIELDS for c in columns.get(t, [])]
        job = max(jobs, key=lambda c: sum(line_of_work(c.values[i])[0] != "Other" for i in rows), default=None)
        tally = count_by(job.name) if job else None
        where = _where_column(columns.get("location", []))
        spots = count_by(where.name) if where else None
        counted = bool(tally or spots) and (bool(tally) or not job) and (bool(spots) or not where)
        if counted:
            kinds = _share(tally or {}, kind, part)
            places = _share(spots or {}, lambda v: _tidy_place(v, where), part)
    return {"people": count, "about": about, "at_least": stated.startswith("At least") and not whole and not total, "note": note,
            "read": len(people), "whole": whole, "counted": counted, "kinds": kinds, "places": places,
            "fields": sorted(fields, key=lambda f: -f["pct"]), "left_out": [{"label": k, "count": n} for k, n in left_out.items() if n]}
