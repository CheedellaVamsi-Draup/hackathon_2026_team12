"""How would Draup's profiles change if we added this source?

Counts everyone in the source and sets that against Draup's stored summary, so it takes seconds.
It can't say who is already in Draup. That needs the names, which is the detailed check in compare.py.
"""

import re
from collections import Counter
from urllib.parse import urlsplit

from ..mapping.engine import SAME
from ..mapping.profiler import Table
from .compare import JOB_FIELDS, BLUE_COLLAR, PLACES, STATES, _columns, _place_sql, _state_column, read_people
from .summary import EVERYONE, FIELDS

SOURCE_FIELDS = {
    "Job title": ("title", "currentPositions.title", "specialty", "certification.name"),
    "Company": ("currentPositions.companyName",),
    "Location": ("location",),
    "Skills": ("skills", "synon_skills"),
    "Education": ("education", "education.university", "education.raw_degree", "education.degree"),
    "Licence number": ("certification.licenseNumber",),
}

# Only these are read from a big file. Links, dates and the rest say nothing about the impact.
NEEDED = {"fullName", "country", *SAME, *JOB_FIELDS, *(t for targets in SOURCE_FIELDS.values() for t in targets)}

NAMES = {"Licence number": "licence numbers", "Job title": "job titles", "Company": "companies", "Location": "locations"}


COUNTRY_SITES = {"gov.au": "Australia", "gouv.fr": "France", "gov.uk": "United Kingdom", "gc.ca": "Canada", "canada.ca": "Canada", "gov.br": "Brazil", "gov.in": "India",
                 "gov.sg": "Singapore", "govt.nz": "New Zealand", "gov.ie": "Ireland", "gov.za": "South Africa", "admin.ch": "Switzerland"}


def guess_place(table: Table, url: str = "") -> str | None:
    """The state or country, when the source or its web address says it."""
    by_name = {p.lower(): p for p in PLACES} | {"usa": "United States", "us": "United States", "uk": "United Kingdom"}
    found = []
    for c in table.columns:
        us = _state_column([c])
        if us or "country" in c.key:
            counts = Counter(v.lower() for v in c.values if v)
            value, n = counts.most_common(1)[0] if counts else ("", 0)
            name = STATES.get(value) if us and value in STATES else by_name.get(value)
            if name and n >= 0.8 * sum(counts.values()):
                found.append(name)
    host = (urlsplit(url).hostname or "").lower()
    us = re.search(r"(?:^|\.)([a-z]{2}|[a-z]+)\.gov$", host)
    site = next((p for end, p in COUNTRY_SITES.items() if host.endswith(end)), None)
    if us:
        site = STATES.get(us[1]) or next((s for s in STATES.values() if s.replace(" ", "").lower() == us[1]), None)
    if site:
        found.append(site)
    # A state says more than its country.
    return next((p for p in found if p in STATES.values()), found[0] if found else None)


def impact(table: Table, place: str | None, source_name: str, chosen: dict[str, list[str]], summary: dict, basis: str, counted: list[dict] | None = None, url: str = "") -> dict:
    """counted: people per line of work, when the whole source was counted before."""
    guessed = not place
    place = place or guess_place(table, url)
    if not place:
        raise ValueError("Choose where these people are, so we compare with the right profiles.")
    _place_sql(place)
    columns = _columns(table, chosen)
    people, left_out = read_people(table, columns, place)
    if not people:
        raise ValueError("No people were found in this file.")
    draup = summary["places"].get(place, {})
    counted_kinds = {g for p in summary["places"].values() for g in p}  # a kind we never counted is not known, which is not 0
    tally = {g["label"]: g["in_source"] for g in counted} if counted else Counter(p["group"] for p in people)
    total = sum(tally.values())
    groups = []
    for label, count in sorted(tally.items(), key=lambda x: (x[0] == "Other", -x[1])):
        known = draup.get(label, {})
        groups.append({"label": label, "in_source": count, "in_draup": None if label not in counted_kinds else known.get("people", 0),
                       "job_family": known.get("job_family"), "job_role": known.get("job_role"), "blue_collar": label in BLUE_COLLAR})
    main = [g["label"] for g in groups if g["label"] != "Other" and g["in_source"] >= 0.05 * total]
    like = [draup[label] for label in main if label in draup] or [draup.get(EVERYONE, {"people": 0, "have": {}, "areas": []})]
    in_draup = sum(d["people"] for d in like)

    rows = [p["row"] for p in people]
    fields = []
    for label in FIELDS:
        cells = [c for t in SOURCE_FIELDS[label] for c in columns.get(t, [])]
        source = round(100 * sum(any(c.values[i] for c in cells) for i in rows) / len(rows)) if cells else 0
        ours = round(100 * sum(d["have"].get(label, 0) for d in like) / in_draup) if in_draup else 0
        effect = "none" if not source else "fills" if ours < 50 <= source else "have" if ours >= 90 or source <= 10 else "helps"
        fields.append({"label": label, "draup_pct": ours, "source_pct": source, "effect": effect})
    fields.sort(key=lambda f: (["fills", "helps", "have", "none"].index(f["effect"]), f["draup_pct"]))
    fills = [f["label"] for f in fields if f["effect"] == "fills"]

    areas = Counter()
    for d in like:
        for name, n in d["areas"]:
            areas[name] += n
    blue = [g for g in groups if g["blue_collar"]]
    # Speak of blue-collar work only when most of these people do it.
    if len(blue) < 2 or sum(g["in_source"] for g in blue) < 0.5 * sum(g["in_source"] for g in groups if g["label"] != "Other"):
        blue = []
    # How big it is next to what we have for the same work.
    size = sum(g["in_source"] for g in groups if g["label"] in main) / in_draup if main and in_draup else 1.0 if main else 0.0
    whole = basis != "sample"
    also = f" It also adds {' and '.join(NAMES.get(f, f.lower()) for f in fills)}, which few of them have today." if fills else ""
    if not whole:
        level = "medium" if fills else "low"
        reason = "Only a sample could be read, so we can't say how much Draup would grow." + also
    elif not main:
        level, reason = ("medium" if fills else "low"), f"We don't recognise this kind of work yet, so it is compared with everyone in {place}." + also
    else:
        level = "high" if size >= 0.5 else "medium" if size >= 0.1 or fills else "low"
        who = "blue-collar workers" if blue else main[0].lower()
        adds, today = (sum(g[k] or 0 for g in blue) if blue else groups[0][k] for k in ("in_source", "in_draup"))
        now = "" if today is None else f", on top of {today:,} {'in the same trades ' if blue else ''}today"
        reason = f"Draup could gain up to {adds:,} {who} in {place}{now}." + also
    return {"source_name": source_name, "place": place, "place_guessed": guessed, "basis": basis, "people": total, "groups": groups,
            "blue_collar": {"in_source": sum(g["in_source"] for g in blue), "in_draup": sum(g["in_draup"] or 0 for g in blue)} if blue else None,
            "fields": fields, "compared_with": main, "areas": [{"label": a, "people": n} for a, n in areas.most_common(5)],
            "level": level, "reason": reason, "left_out": [] if counted else [{"label": k, "count": n} for k, n in left_out.items()],
            "draup_counted_at": summary["built_at"]}
