"""python -m tests.run_value : invented people and a made-up Draup, so nothing real is contacted."""
import os

import httpx

os.environ["DRAUP_PROFILES_TABLE"] = "made.up.profiles"
from app.discover.recommend import recommend
from app.harvest import sample
from app.mapping.profiler import read_table
from app.value.compare import compare, line_of_work, split_name

assert split_name("KEATING, ELENA J") == ("elena", "keating") and split_name("Elena J. Keating Jr.") == ("elena", "keating")
assert split_name("Madonna") is None and split_name("O'NEIL, ANNE-MARIE") == ("annemarie", "oneil")
assert line_of_work("Apprentice Electrician")[0] == "Electricians" and line_of_work("Violin' OR 1=1 teacher")[0] == "Teachers"
for job, group in (("Professor of Electrical Engineering", "Teachers"), ("Electrical Engineer", "Engineers"), ("Vice Chair", "Other"), ("Tower Crew", "Other"), ("Cosmetology Hair Weaving Specialist", "Beauty and barbering")):
    assert line_of_work(job)[0] == group, job
assert line_of_work("Beekeeper'; DROP") == ("Other", "beekeep"), line_of_work("Beekeeper'; DROP")

FILE = 'LICENSE TYPE,LICENSE NUMBER,BUSINESS COUNTY,NAME\n' + "".join(
    f'{job},{100 + i},{county},"{name}"\n' for i, (job, county, name) in enumerate([
        ("Journeyman Electrician", "HARRIS", "ROE, ANN"), ("Journeyman Electrician", "HARRIS", "DOE, BOB"), ("Cosmetology Operator", "BEXAR", "POE, CAT"),
        ("Cosmetology Operator", "BEXAR", "LOE, DAN"), ("Journeyman Electrician", "OUT OF STATE", "FAR, AWAY"), ("Mini Establishment", "BEXAR", "SALON SERVICES LLC")]))
asked = []

def draup(sql):
    asked.append(sql)
    # Ann has nobody; Bob has one electrician without a licence number; Cat has only a namesake; Dan has nobody.
    return [[1, 3, 1, True, True, False, False], [2, 5, 0, False, False, False, False]] if "VALUES" in sql else [
        ["Electricians", 90, {"": 50, "MEP": 40}, {"Electrical Technician": 90}], ["Beauty and barbering", 80, {"Grooming": 80}, {"": 80}]]

r = compare(read_table(FILE), "Texas", "Invented", query=draup)
assert (r["compared"], r["new"], r["already"], r["unsure"]) == (4, 2, 1, 1), r
assert (r["new_low_pct"], r["new_high_pct"], r["value"]) == (50, 75, "high") and r["fills"] == ["Licence number"], r
assert {g["label"]: g["in_draup"] for g in r["groups"]} == {"Electricians": 90, "Beauty and barbering": 80}, r["groups"]
assert r["groups"][0]["job_family"] == "MEP" and r["groups"][0]["new_pct"] == 50, r["groups"]
assert r["breakdowns"][0] == {"title": "Location", "others": 0, "items": [{"label": "Harris County", "in_source": 2, "new_pct": 50}, {"label": "Bexar County", "in_source": 2, "new_pct": 50}]}, r["breakdowns"]
assert (r["card"]["name"], r["card"]["location"], r["card"]["job_family"]) == ("Ann Roe", "Harris County", "MEP"), r["card"]
assert {x["label"] for x in r["left_out"]} == {"Businesses, not people", "Outside the place"}, r["left_out"]
assert all("LICENSE" not in q and "--" not in q for q in asked)
# The same person again without a place is a repeat; with another place it may be someone else.
twice = read_table('title,state,name\nFinancial Adviser,,ANN ROE\nFinancial Adviser,NSW,ANN ROE\nFinancial Adviser,VIC,ANN ROE\nFinancial Adviser,,BOB DOE\n')
got = compare(twice, "Australia", "x", {"title": ["title"], "state": ["location"], "name": ["fullName"]}, query=lambda sql: [])
assert got["compared"] == 3 and got["groups"][0]["label"] == "Financial advisers", got
# One person with two rows and one licence number counts once. A job that has ended doesn't count.
from app.value.impact import impact
from app.value import summary as stored
jobs = read_table("name,role,reg_no,role_status,country\n" + "".join(f"{n},Financial Adviser,{i},{s},Australia\n" for n, i, s in (
    ("ANN ROE", 1, "Current"), ("ANN ROE", 1, "Current"), ("BOB DOE", 2, "Ceased"), ("CAT POE", 3, "Current"))))
to = {"name": ["fullName"], "role": ["title"], "reg_no": ["certification.licenseNumber"]}
have = [4, 4, 4, 3, 2, 0]
counts = stored.build(lambda sql: [["australia", "Financial advisers", None, 1, 4, have, {"Finance": 3}, {"x": 1}], ["australia", "Financial advisers", "Victoria", 0, 3, have, None, None]])
got = impact(jobs, None, "x", to, counts, "full")
assert (got["place"], got["place_guessed"], got["people"], got["level"]) == ("Australia", True, 2, "high"), got
assert got["groups"][0]["in_draup"] == 4 and got["groups"][0]["job_family"] == "Finance" and got["areas"] == [{"label": "Victoria", "people": 3}], got
assert {f["label"]: f["effect"] for f in got["fields"]} == {"Licence number": "fills", "Job title": "have", "Company": "none", "Location": "none", "Skills": "none", "Education": "none"}, got["fields"]
assert {x["label"] for x in got["left_out"]} == {"The job or licence has ended", "Repeated rows"}, got["left_out"]
assert "up to" not in impact(jobs, "Australia", "x", to, counts, "sample")["reason"]
# Kinds of work, licences that ended and the place, as other states write them.
from app.harvest import open_data
from app.value.compare import line_of_work
for job, kind in {"ASSOCIATE BROKER": "Real estate agents", "Insurance Broker": "Other", "C.P.A. Permit": "Accountants", "Family NP": "Nurses", "General Counsel": "Lawyers",
                  "Mental Health Counselor License": "Counselors and social workers", "Physical Therapist Assistant": "Physical and speech therapists"}.items():
    assert line_of_work(job)[0] == kind, (job, line_of_work(job))
some = read_table("name,type,no,status,state\n" + "".join(f"P{i} Q,Registered Nurse,{i},{s},{w}\n" for i, (s, w) in enumerate(
    [("Active", "WA"), ("Active", "WA"), ("Active", "WA"), ("Active", "WA"), ("Active", "OR"), ("Summary Suspension", "WA"), ("Deactivated", "WA")])))
got = impact(some, "Washington", "x", {"name": ["fullName"], "type": ["title"], "no": ["certification.licenseNumber"], "state": ["location"]}, counts, "full")
assert got["people"] == 4 and {x["label"]: x["count"] for x in got["left_out"]} == {"Outside the place": 1, "The job or licence has ended": 2}, got
assert got["groups"][0]["in_draup"] is None and "on top of" not in got["reason"], "a kind that was never counted is not 0"
assert open_data.is_socrata("https://data.wa.gov/resource/qxh8-f4bd.csv?$limit=5") and not open_data.is_socrata("https://x.test/a.csv")
for place, text in (("Texas' OR 1=1", FILE), ("Texas", "colour,size\nred,1\nblue,2\n")):
    try:
        compare(read_table(text), place, "x", query=draup); raise SystemExit("BAD: this should be refused")
    except ValueError as exc:
        print("ok  refused |", exc)

# Recommendations: files first, dead links and home pages dropped, what we have goes last.
def serve(req):
    return httpx.Response({"/gone": 404, "/robots.txt": 404, "/wall": 403}.get(req.url.path, 200), text="x" * 2000)

src = lambda kind, url: {"name": url, "url": url, "kind": kind, "covers": "", "size": "", "fields": [], "why": "", "watch_out": ""}
answer = {"understood": "x", "sources": [src("public_directory", "http://a.test/list"), src("official_file", "http://b.test/gone"), src("official_file", "http://c.test/"),
          src("official_file", "http://d.test/wall"), src("official_file", "https://www.healthgrades.com/x"), src("official_file", "http://e.test/file")]}
got = recommend("x", "y", ask=lambda n, p: answer, client=httpx.Client(transport=httpx.MockTransport(serve)), is_public=lambda h: True, pause=0)
assert [(s["url"], s["access"]) for s in got["sources"]] == [("http://e.test/file", "opens"), ("http://d.test/wall", "needs_permission"),
       ("http://a.test/list", "opens"), ("https://www.healthgrades.com/x", "opens")], got["sources"]

# Samples: contact details are left out, a cut last row is dropped, and robots.txt is followed.
sample.keep("data", {"data": [{"name": {"first": "Ann"}, "email": "a@b.c", "tags": ["x", "y"]}]})
assert sample.take("data")["csv"].split() == ["name_first,tags", "Ann,x;", "y"] or "email" not in sample.take("data")["csv"]
assert sample._from_text("a,b\n1,2\n3,") == ("a,b\n1,2\n", 1)
def forbid(req):
    assert req.url.path == "/robots.txt", "fetched a file robots.txt forbids"
    return httpx.Response(200, text="User-agent: *\nDisallow: /*.csv")
sample.keep("file", {"file": "http://f.test/people.csv"})
try:
    sample.take("file", client=httpx.Client(transport=httpx.MockTransport(forbid)), is_public=lambda h: True, pause=0); raise SystemExit("BAD: forbidden file was read")
except sample.NoSample as exc:
    print("ok  no sample |", exc)
print("value, recommendations and samples: all right")

# The catalogue: every row has its own id, a group and words to show, and a people source we tested has a link to check.
from app.discover.catalogue import catalogue  # noqa: E402

listed = catalogue()
assert len({s.id for s in listed}) == len(listed) and all(s.section and s.name and s.gives for s in listed)
assert all(s.url for s in listed if s.section == "Professional profiles")
print("catalogue: all right,", len(listed), "sources")
