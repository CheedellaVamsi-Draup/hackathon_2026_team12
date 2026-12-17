"""Step 0 of Find a source: where are Draup's people profiles thin?

Pick a country and we ask Draup's Trino, live, for two things per job family: the estimated
workforce, and how many PCE profiles we hold (junk titles removed). Coverage and people missing
follow, the families are ranked by people missing, and a chosen family becomes the search that the
rest of Find a source runs. Nothing here touches the later steps.

The rules, the queries and the fixed data come from Chetan's SourceReady Step 0 (sourceready_full:
sourceready/briefs.py, sourceready/step0/build.py, sql/):
- mock_data/gaps.json is his web/data.json, pulled from Trino on 17 Dec 2026: the job families
  with their frontline flag and roles, the languages, the known-sources registry (Sriram's sheet,
  sources already loaded, Step 1 verdicts), and the 17 Dec workforce and profile counts, which are
  shown when Trino can't be reached.
- The two queries are his sql/workforce.sql and sql/pce_clean.sql, filtered to one country.
"""

import logging
import re
from datetime import date
from functools import lru_cache
import json
from pathlib import Path
from typing import Callable

from ..value import draup

log = logging.getLogger(__name__)
DATA = Path(__file__).parents[1] / "mock_data" / "gaps.json"

ALIAS = {"usa": "United States of America", "us": "United States of America", "u.s.": "United States of America",
         "u.s.a.": "United States of America", "united states": "United States of America", "america": "United States of America",
         "uk": "United Kingdom", "britain": "United Kingdom", "great britain": "United Kingdom", "england": "United Kingdom",
         "korea": "South Korea", "uae": "United Arab Emirates", "czech republic": "Czechia", "philipines": "Philippines",
         "phillipines": "Philippines", "viet nam": "Vietnam", "holland": "Netherlands"}
# Titles that are never a job, removed in every family; owner-type titles, removed only in frontline families
# (they are real titles in office families). From sql/pce_clean.sql.
JUNK_A = ["homemaker", "housewife", "house wife", "mom", "mother", "dad", "father", "wife", "husband", "grandma", "king", "queen",
          "student", "fresher", "retired", "unemployed", "na", "n/a", "none", "me", "employee", "worker"]
JUNK_B = ["owner", "co-owner", "co owner", "company owner", "business owner", "self employed", "self-employed", "boss",
          "freelancer", "freelaner"]
# Titles that are not frontline jobs, kept out of the search (briefs.py EXCL and PROF).
EXCL = re.compile(r"\b(manager|management|director|vice president|vp|head|chief|ceo|coo|cfo|president|partner|owner|founder|executive|"
                  r"analyst|engineer|recruiter|recruiting|consultant|architect|scientist|administrator|coordinator|strategist|planner|"
                  r"designer|developer|accountant|attorney|lawyer|auditor|trader|biller|advisor|program|product|marketing|sales manager)\b", re.I)
PROF = re.compile(r"\b(nurse|therapist|physician|surgeon|doctor|pharmacist)\b", re.I)
# Words that tie a known source to a family (briefs.py FAM_KW); other families use the words of their name.
FAM_KW = {
    "HVAC Service & Maintenance": ["hvac", "air condition", "a/c", "refrigera", "heating", "epa 608", "mechanical"],
    "Mechanical, Electrical & Plumbing (MEP)": ["electric", "plumb", "pipefit", "mechanical"],
    "Construction Trades & Management": ["contractor", "construction", "builder", "building", "electric", "plumb", "trades"],
    "Construction Equipment Operations": ["crane", "equipment operator", "heavy equipment"],
    "Transportation & Fleet Management": ["driver", "truck", "tow truck", "towing", "carrier", "cdl", "motor carrier", "chauffeur", "bus driver"],
    "Personal Care & Service Management": ["aide", "home care", "home health", "care worker", "caregiver", "cna", "social care", "nursing assistant"],
    "Personal Grooming Services": ["cosmetolog", "barber", "nail", "esthetic", "beauty", "hair", "appearance enhancement"],
    "Childcare & Residential Services": ["childcare", "early childhood", "child care"],
    "Facility Cleaning": ["clean", "janitor", "pest", "housekeep"],
    "Landscaping & Ground Maintenance": ["landscap", "arborist", "pesticide", "grounds"],
    "Safety, Security, & Protective Services": ["security", "guard"],
    "Aircraft Maintenance, Repair, & Overhaul (MRO) Technicians": ["aircraft", "aviation", "airmen", "a&p", "mechanics (a&p)"],
    "Aviation Operations": ["pilot", "airmen", "air traffic", "dispatcher", "tower operator"],
    "Automobile & Heavy Equipment Service & Maintenance": ["automotive", "auto ", "vehicle", "mechanic"],
    "Utilities Equipment Installation & Maintenance": ["lineman", "electric", "utility"],
    "Residential & Commercial Equipment Installation": ["elevator", "appliance", "installer", "solar"],
    "Assembly, Fabrication, & Welding": ["weld", "fabricat"],
    "Machine Operations & Tooling": ["machin", "cnc"],
    "Nursing & Patient Care": ["nurs", "rn,", "lpn", "cna", "nurse aide"],
    "Emergency Transportation Services": ["emt", "paramedic", "ems", "emergency"],
    "Emergency & Rescue Services": ["emt", "paramedic", "ems", "emergency"],
    "Animal Care Services": ["veterinar", "animal"],
    "Telecommunications Operations & Maintenance": ["telecom", "radio", "fcc"],
    "Drilling & Extraction": ["well driller", "drilling", "mining", "water well"],
    "Funeral & Mortuary Services": ["funeral", "mortician", "embalm"],
    "Security Equipment Installation & Maintenance": ["alarm", "security system", "fire alarm"],
    "Recreation & Amusement Services": ["gaming", "casino"],
    "Agricultural Operations & Equipment Management": ["pesticide", "agri", "farm"],
    "Food Preparation & Culinary Operations": ["food"],
    "Food & Beverage Services": ["food"],
    "Food Production & Processing": ["food"],
}
STOP = {"services", "service", "management", "operations", "and", "the", "maintenance", "support", "equipment", "installation",
        "general", "specialty", "workers", "repair", "repairs"}
# Where to look first, by family where known, else by occupation (briefs.py LOOK_FAM and LOOK_OCC, shortened).
LOOK_FAM = {
    "HVAC Service & Maintenance": ["State mechanical and HVAC licensing boards", "Refrigerant-handling certification lists", "Apprenticeship registries"],
    "Mechanical, Electrical & Plumbing (MEP)": ["Electrician and plumber licensing boards", "Electrical safety regulator licence lists", "Apprenticeship registries"],
    "Construction Trades & Management": ["Contractor and trade licensing boards", "Building regulator licence registers", "Apprenticeship registries"],
    "Transportation & Fleet Management": ["Commercial driver permits published by transport regulators", "Transport operator and carrier registries", "Transparency-portal licence lists"],
    "Personal Care & Service Management": ["Nurse-aide, care-worker and home-health-aide registries", "National vocational certificates for caregivers"],
    "Personal Grooming Services": ["Cosmetology and barber licensing boards", "Beauty and wellness vocational certificates"],
    "Nursing & Patient Care": ["Nursing boards and nurse-aide registries", "National health-workforce registers"],
    "Safety, Security, & Protective Services": ["Private security licensing authority", "Armed-guard permit lists"],
}
LOOK_OCC = {
    "Construction & Extraction": ["Trade licensing boards", "Apprenticeship registries", "National skills-certification registries"],
    "Installation, Maintenance & Repair": ["Trade licensing boards", "National skills-certification registries", "Apprenticeship registries"],
    "Manufacturing & Production": ["Vocational-certificate registries", "Apprenticeship registries", "Welding and machining certification bodies"],
    "Personal Care & Services": ["Care-worker registers", "Cosmetology and barber boards", "Childcare worker registers"],
    "Supply Chain, Logistics & Transportation": ["Operator permits published by transport regulators", "Equipment operator certification registries"],
    "Security & Protective Services": ["Security guard licensing authority", "Emergency services registers"],
    "Hospitality, Recreation & Food Services": ["Food-handler certificate registries", "Gaming and casino licence lists"],
    "Healthcare": ["Nursing and allied-health boards", "National provider ID files"],
}


class UnknownCountry(ValueError):
    """Not one of the countries with a workforce estimate."""


class UnknownFamily(ValueError):
    """Not one of the job families."""


@lru_cache(maxsize=1)
def data() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _family_index() -> dict[str, int]:
    return {f["n"]: i for i, f in enumerate(data()["fam"])}


@lru_cache(maxsize=1)
def _role_family() -> dict[str, int]:
    return {r.lower(): i for i, f in enumerate(data()["fam"]) for r in f["r"]}


def country_index(name: str) -> int:
    """The country, from its name, a common alias ("USA") or an unambiguous start ("Phil")."""
    D, t = data(), name.strip().lower()
    for k, c in enumerate(D["countries"]):
        if c.lower() == t:
            return k
    if t in ALIAS and ALIAS[t] in D["countries"]:
        return D["countries"].index(ALIAS[t])
    starts = [c for c in D["countries"] if c.lower().startswith(t)]
    if len(starts) == 1 and len(t) >= 3:
        return D["countries"].index(starts[0])
    other = next((o for o in D.get("others", []) if o[0].lower() == t), None)
    if other:
        raise UnknownCountry(f"{other[0]} has no workforce estimate yet ({other[1]:,} PCE profiles), so there is no gap to measure.")
    raise UnknownCountry(f'No country called "{name.strip()}" has a workforce estimate. Try another spelling.')


def family_index(name: str) -> int:
    t = name.strip().lower()
    for i, f in enumerate(data()["fam"]):
        if f["n"].lower() == t:
            return i
    raise UnknownFamily(f'No job family called "{name.strip()}".')


# ---------- the numbers: live from Trino, or the 17 Dec figures ----------

def _quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def workforce_sql(country: str) -> str:
    """sql/workforce.sql for one country, with the family's name instead of its id."""
    return f"""SELECT jf.job_family, sum(t.talent_size)
FROM gateway.ace.machine_learning_countryjobfamilytalentsize t
JOIN gateway.iris1.iris1_mastercountry mc ON t.country_id = mc.id
JOIN gateway.ace.machine_learning_jobfamily jf ON t.job_family_id = jf.id
WHERE t.is_delete = 0 AND t.year = 2026 AND mc.country_name = {_quote(country)}
GROUP BY 1"""


def profiles_sql(country: str) -> str:
    """sql/pce_clean.sql for one country: profiles per family, with the junk titles to take off."""
    a, b = ", ".join(map(_quote, JUNK_A)), ", ".join(map(_quote, JUNK_B))
    return f"""WITH p AS (
  SELECT coalesce(job_family, '(no family)') AS job_family, regexp_replace(lower(trim(title)), '\\s+', ' ') AS t
  FROM delta.bde_prod.profiles_pce_calc_pce_snapshot_delta
  WHERE deleted = false AND country = {_quote(country)}
)
SELECT job_family, count(*), count_if(t IN ({a})), count_if(t IN ({b}))
FROM p
GROUP BY 1"""


def _live(country: str, query: Callable[[str], list[list]]) -> dict:
    """Workforce and profiles per family for one country, from Trino."""
    fams, index = data()["fam"], _family_index()
    W, P, PR, no_family = [0] * len(fams), [0] * len(fams), [0] * len(fams), 0
    for name, size in query(workforce_sql(country)):
        if name in index:
            W[index[name]] += int(size or 0)
    if not any(W):
        raise RuntimeError(f"Trino has no workforce estimate for {country}")
    for name, profiles, junk_a, junk_b in query(profiles_sql(country)):
        if name == "(no family)" or name not in index:
            no_family += int(profiles)
            continue
        i = index[name]
        P[i] += int(profiles) - int(junk_a) - (int(junk_b) if fams[i]["f"] else 0)
        PR[i] += int(profiles)
    return {"W": W, "P": P, "PR": PR, "no_family": no_family}


def _saved(ci: int) -> dict:
    D = data()
    return {"W": D["W"][ci], "P": D["P"][ci], "PR": D["PR"][ci], "no_family": D["nofam"][ci]}


def _odd(W: list[int]) -> set[int]:
    """Implausible estimates, hidden from the ranking: in farming countries the estimate spreads farm
    labour into scientist and inspection families (India "Agricultural Scientists" 67.6M). build.py's rule."""
    total = sum(W) or 1
    out = set()
    for i, f in enumerate(data()["fam"]):
        limit = 0.02 if f["n"] == "Quality Assurance & Control" else 0.01
        if ("Scientist" in f["n"] or f["n"] in ("Agricultural Quality & Inspection", "Quality Assurance & Control")) and W[i] / total > limit:
            out.add(i)
    return out


_cache: dict[tuple[int, str], dict] = {}


def analyse(country: str, query: Callable[[str], list[list]] = draup.query, today: str | None = None) -> dict:
    """The country's numbers. Live from Trino, kept for the day; the 17 Dec figures when Trino can't
    be reached (not kept, so the next try asks Trino again)."""
    ci = country_index(country)
    name, today = data()["countries"][ci], today or date.today().isoformat()
    if (ci, today) in _cache:
        return _cache[(ci, today)]
    try:
        numbers = _live(name, query) | {"source": "trino", "as_of": today, "note": ""}
        _cache[(ci, today)] = numbers
        return numbers
    except (draup.NotConnected, RuntimeError, OSError) as exc:
        log.warning("Step 0 analysis for %s fell back to the saved figures: %s", name, exc)
        why = "Trino isn't connected" if isinstance(exc, draup.NotConnected) else f"Trino failed ({str(exc)[:120]})"
        return _saved(ci) | {"source": "saved", "as_of": data()["asOf"],
                             "note": f"{why}, so these are the saved figures from {data()['asOf']}."}


# ---------- families, known sources, the search ----------

def _rows(numbers: dict, frontline: bool) -> tuple[list[dict], list[dict]]:
    """Families with a workforce estimate, largest gap first; and the implausible ones left out."""
    D, odd = data(), _odd(numbers["W"])
    rows, hidden = [], []
    for i, f in enumerate(D["fam"]):
        w, p = numbers["W"][i], numbers["P"][i]
        if w <= 0 or (frontline and not f["f"]):
            continue
        row = {"i": i, "name": f["n"], "occupation": D["occ"][f["o"]], "frontline": bool(f["f"]), "workforce": w, "profiles": p,
               "coverage_pct": round(p / w * 100, 1), "missing": max(0, w - p), "over_estimate": p > w}
        (hidden if i in odd else rows).append(row)
    return sorted(rows, key=lambda r: -r["missing"]), hidden


def _totals(rows: list[dict]) -> dict:
    w, p, miss = sum(r["workforce"] for r in rows), sum(r["profiles"] for r in rows), sum(r["missing"] for r in rows)
    # Coverage is capped per family: profiles above a family's estimate don't make up for another family.
    return {"workforce": w, "profiles": p, "missing": miss, "coverage_pct": round((w - miss) / w * 100, 1) if w else None}


def _keywords(f: dict) -> list[re.Pattern]:
    words = FAM_KW.get(f["n"]) or [w for w in re.split(r"[^a-z]+", f["n"].lower()) if len(w) > 4 and w not in STOP]
    return [re.compile(r"(?<![a-z])" + re.escape(k)) for k in words]


def known_for(ci: int, f: dict | None = None) -> list[dict]:
    """Known sources in the country, and for a family the ones that match it (briefs.py known_for)."""
    name = data()["countries"][ci]
    in_country = [r for r in data()["reg"] if name in r["c"]]
    if f is None:
        return in_country
    kws, out = _keywords(f), []
    for r in in_country:
        k = r.get("k") or ""
        if re.search(r"many tvet", k, re.I) and f["f"]:
            out.append(r)
        elif re.match(r"^\s*all\s*$", k, re.I):
            continue
        elif any(rx.search(" ".join(str(r.get(x) or "") for x in ("n", "h", "k", "v")).lower().replace("thin for aides", "")) for rx in kws):
            out.append(r)
        elif ";" in k and f["o"] in r.get("o", []) and f["f"]:
            out.append(r)
    return out


def status(r: dict, f: dict | None = None) -> tuple[str, str]:
    """(kind, label) of a known source: loaded, lead, dead, commercial or not_people (briefs.py src_status)."""
    st, legal, kind = str(r.get("st") or ""), str(r.get("l") or ""), str(r.get("t") or "") + " " + r["n"]
    if re.search(r"loaded|loading", st, re.I):
        return "loaded", "Loaded or loading"
    if f and f["n"] in (r.get("s1rej") or []):
        return "dead", "Rejected in Step 1 for this family"
    if st.startswith("Partnership target"):
        return "not_people", "Partnership target"
    if st.startswith("Rejected in Step 1"):
        return "dead", "Rejected in Step 1"
    if re.match(r"(Shortlisted|On hold) in Step 1", st):
        return "lead", st
    if re.search(r"vendor", kind, re.I):
        return "commercial", "Commercial (buy)"
    if re.search(r"job board|job postings", kind, re.I):
        return "not_people", "Job postings only"
    if re.search(r"recruiting platform", kind, re.I):
        return "not_people", "Partnership only"
    if re.search(r"restricted|not available", legal, re.I):
        return "dead", "Dead end: " + re.sub(r"\s*\(.*\)", "", legal, count=1)
    return "lead", "Lead to verify"


def search_roles(i: int) -> list[str]:
    """The roles to search for: the taxonomy's frontline roles, else the commonest PCE titles (briefs.py roles_of)."""
    f = data()["fam"][i]
    taxonomy = f["r"] or f.get("e") or []
    target = [r for r in taxonomy if not EXCL.search(r)]
    if not target:
        target = [t for t, _ in f["p"] if not EXCL.search(t) and not (f["f"] and PROF.search(t))][:8]
    return list(dict.fromkeys(target))


def search_text(i: int) -> str:
    """What goes in the search's "People" box: a few roles, and the family they belong to."""
    f, roles = data()["fam"][i], search_roles(i)[:3]
    text = f"{', '.join(roles)} ({f['n']})" if roles else f["n"]
    return text[:200]


def countries(frontline: bool = True) -> dict:
    """Every country with a workforce estimate, ranked by people missing in the 17 Dec figures."""
    D, out = data(), []
    for ci, name in enumerate(D["countries"]):
        out.append({"country": name, **_totals(_rows(_saved(ci), frontline)[0])})
    return {"as_of": D["asOf"], "frontline": frontline, "countries": sorted(out, key=lambda c: -c["missing"]),
            "without_estimate": [o[0] for o in D.get("others", [])]}


def country_view(country: str, frontline: bool = True, query: Callable[[str], list[list]] = draup.query) -> dict:
    ci = country_index(country)
    numbers = analyse(country, query)
    rows, hidden = _rows(numbers, frontline)
    D = data()
    families = []
    for r in rows:
        kinds = [status(s, D["fam"][r["i"]])[0] for s in known_for(ci, D["fam"][r["i"]])]
        families.append({k: v for k, v in r.items() if k != "i"} | {
            "known_loaded": kinds.count("loaded"), "known_leads": kinds.count("lead"), "known_dead": kinds.count("dead")})
    return {"country": D["countries"][ci], "source": numbers["source"], "as_of": numbers["as_of"], "note": numbers["note"],
            "frontline": frontline, "totals": _totals(rows), "families": families,
            "hidden": [f"{h['name']} ({h['workforce']:,})" for h in hidden], "no_family": numbers["no_family"]}


def family_view(country: str, family: str, query: Callable[[str], list[list]] = draup.query) -> dict:
    ci, i = country_index(country), family_index(family)
    D, f = data(), data()["fam"][i]
    numbers = analyse(country, query)
    w, p = numbers["W"][i], numbers["P"][i]
    if w <= 0:
        raise UnknownFamily(f"There is no workforce estimate for {f['n']} in {D['countries'][ci]}.")
    rows, _ = _rows(numbers, bool(f["f"]))
    known = []
    for r in known_for(ci, f):
        kind, label = status(r, f)
        known.append({"name": r["n"], "url": r.get("u") or None, "kind": kind, "status": label,
                      "state": r.get("s") or None, "access": r.get("a") or None})
    order = {"lead": 0, "loaded": 1, "commercial": 2, "not_people": 3, "dead": 4}
    m = re.match(r"^.*?[.](?=\s|$)", f["d"])
    return {"country": D["countries"][ci], "family": f["n"], "occupation": D["occ"][f["o"]], "frontline": bool(f["f"]),
            "definition": m.group(0) if m else f["d"], "workforce": w, "profiles": p,
            "coverage_pct": round(p / w * 100, 1), "missing": max(0, w - p), "over_estimate": p > w,
            "rank": next((k + 1 for k, r in enumerate(rows) if r["i"] == i), 0), "of": len(rows),
            "source": numbers["source"], "as_of": numbers["as_of"],
            "known": sorted(known, key=lambda k: order[k["kind"]]),
            "look_first": LOOK_FAM.get(f["n"]) or LOOK_OCC.get(D["occ"][f["o"]]) or ["Professional licensing boards", "National certification bodies"],
            "roles": search_roles(i)[:8], "need": search_text(i), "place": D["countries"][ci]}
