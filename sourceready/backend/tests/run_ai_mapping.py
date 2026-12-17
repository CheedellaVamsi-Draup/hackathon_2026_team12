"""python -m tests.run_ai_mapping : the AI path with made-up AI answers, so no key and no cost."""
from pathlib import Path

from app.ai_mapping.adapter import all_targets, build_request, map_with_ai_or_rules
from app.ai_mapping.catalog import choosable_columns
from app.ai_mapping.llm_mapper import output_schema, system_prompt
from app.mapping.approval import ticket_text
from app.mapping.profiler import ANALYSIS_ROWS, read_sample, read_table
from app.schemas import Approval, ApprovedColumn
from tests.run_tdlr import ANSWER, show

text = (Path(__file__).parents[1] / "app/samples/tdlr_sample.csv").read_text()
# As the API does: the first 30 rows with values, every column kept, every row counted.
table = read_sample(text)
whole = read_table(text)
assert table.rows == ANALYSIS_ROWS and table.rows_in_file == whole.rows > ANALYSIS_ROWS
assert [c.values for c in table.columns] == [c.values[:ANALYSIS_ROWS] for c in whole.columns], "the first 30 rows, nothing else"
# A cell over Python's CSV limit (CoreSignal's activity JSON is 323,000 characters) is read and cut.
huge = read_sample("name,activity\n" + "".join(f"P{i},{'x' * (500_000 if i == 3 else 5)}\n" for i in range(100)))
assert huge.rows == ANALYSIS_ROWS and huge.rows_in_file == 100 and max(len(v) for v in huge.columns[1].values) == 1_000
assert [c.name for c in table.columns] == [c.name for c in whole.columns], "a column was lost"


def m(column, fields, transform="direct", subs=(), confidence=0.95):
    return {"dpd_column": column, "source_fields": fields, "transform": transform, "notes": "", "confidence": confidence,
            "reason": "made up", "sub_fields": [{"dpd_field": d, "source_field": s} for d, s in subs]}


LICENCE = [("name", "LICENSE TYPE"), ("licenseNumber", "LICENSE NUMBER"), ("i18nEndDate", "LICENSE EXPIRATION DATE")]
# LICENSE TYPE gets two targets; the surer one (certification) must be the one kept.
MAPPINGS = [m("fullName", ["NAME"]), m("title", ["LICENSE TYPE"], confidence=0.8), m("location", ["BUSINESS COUNTY"], confidence=0.6),
            m("certification", [s for _, s in LICENCE], "array_of_struct", LICENCE),
            m("currentPositions", ["BUSINESS NAME"], "array_of_struct", [("companyName", "BUSINESS NAME")]),
            m("summary", ["NOT A COLUMN"]),
            m("zip", ["BUSINESS ZIP"], confidence=0.9)]  # our extra column: DPD has no ZIP
used = {f for x in MAPPINGS for f in x["source_fields"]}
other = [c.name for c in table.columns if c.name not in used]
def new(field, name, parent="", kind="text"):
    return {"source_field": field, "name": name, "parent": parent, "type": kind, "description": "made up",
            "reason": "no DPD column holds it", "confidence": 0.8}


# A real addition; a "new" name that already exists in DPD (so it is a mapping); a malformed name.
# These columns are also listed as unmapped: the new-column answer must win.
NEW = [new("LICENSE SUBTYPE", "subtype", "certification"), new("CONTINUING EDUCATION FLAG", "headline"),
       new("BUSINESS COUNTY CODE", "county code", kind="number")]
fake = {"mappings": MAPPINGS, "new_columns": NEW, "_model": "made-up",
        "unmapped_source_fields": [{"source_field": n, "reason": "no place in a profile"} for n in other[1:]]}

request = build_request(table, "Texas")
sent = request.model_dump_json()
assert len(request.sample_rows) == ANALYSIS_ROWS, "the AI sees the same 30 rows the rules saw"
assert len(build_request(whole, "Texas").sample_rows) == ANALYSIS_ROWS
private = build_request(read_table("name,tel,contact,address\nA B,5125557788,a.b@mail.com,742 Evergreen Rd\n"), "x").model_dump_json()
assert not any(v in private for v in ("5125557788", "a.b@mail.com", "742")), "contact details were sent to the AI"

result = map_with_ai_or_rules(table, "Texas", llm=lambda _: fake, use_jev=False)
show(result, ANSWER)
rows = {r["source_column"]: r for r in result["columns"]}
assert result["method"] == "ai"
assert all(set(rows[c]["targets"]) == t for c, t in ANSWER.items())
assert len(rows) == len(table.columns), "every column of the file is in the result"
assert {r["decision"] for r in rows.values()} <= {"mapped", "column_addition", "left_to_decide"}
assert all((r["decision"] == "mapped") == bool(r["targets"]) for r in rows.values()), "mapped means it has a target"
unsure = rows["BUSINESS COUNTY"]
assert unsure["decision"] == "mapped" and unsure["confidence"] == "none", "an unsure answer is mapped, for a person to check"
assert all(len(r["targets"]) <= 1 for r in rows.values()), "one target per column"
assert all(r["decision"] == "left_to_decide" for r in rows.values() if not r["fill_pct"]), "an empty column is left to decide"
forgot = rows[other[0]]
assert forgot["decision"] == "left_to_decide" or forgot["confidence"] == "none", "a column the AI forgot is only a guess"
full = [r for r in rows.values() if r["fill_pct"]]
print(f"{sum(r['decision'] == 'mapped' for r in full)} of {len(full)} columns with values are mapped")

added = rows["LICENSE SUBTYPE"]
assert added["decision"] == "column_addition" and not added["targets"], "a proposed column is an addition, not a mapping"
assert added["new_column"] == {"name": "subtype", "parent": "certification", "type": "text", "description": "made up"}
assert rows["CONTINUING EDUCATION FLAG"]["targets"] == ["headline"], "a 'new' column that already exists is a mapping to it"
assert rows["BUSINESS COUNTY CODE"]["decision"] != "column_addition"
assert any("county code" in d for d in result["dropped"]), "a malformed name is dropped, and said so"
assert result["summary"]["column_addition"] == 1
# BUSINESS ZIP is empty in the first 30 rows: left to decide, whatever the AI said.
assert rows["BUSINESS ZIP"]["decision"] == "left_to_decide" and not rows["BUSINESS ZIP"]["fill_pct"]
assert "<extra_columns>" in system_prompt() and "zip" in output_schema(list(choosable_columns()))[
    "properties"]["mappings"]["items"]["properties"]["dpd_column"]["enum"]

ticket = ticket_text(Approval(source_name="Texas", rows_checked=result["rows_checked"], columns=[
    ApprovedColumn(source_column=r["source_column"], targets=r["targets"], new_column=r["new_column"]) for r in rows.values()]))
assert "- certification.subtype (text) <- LICENSE SUBTYPE" in ticket, ticket
assert "1 new DPD columns to add" in ticket

# The ticket goes to Jira once, or opens Jira's own page with everything filled in when there is no token.
import httpx  # noqa: E402
from app.mapping import jira  # noqa: E402

conf = {"JIRA_SITE": "https://jira.test", "JIRA_PROJECT_ID": "1", "JIRA_ISSUE_TYPE_ID": "2"}
form = jira.create("Profiles | Texas", "x -> y\n" * 3000, conf)
assert form["key"] is None and form["url"].startswith("https://jira.test/secure/") and len(form["url"]) <= jira.LONGEST_LINK
sent = []
answer = lambda code: httpx.Client(transport=httpx.MockTransport(lambda r: sent.append(r) or httpx.Response(code, json={"key": "AB-1"})))
conf |= {"JIRA_EMAIL": "a@jira.test", "JIRA_API_TOKEN": "made-up"}
assert jira.create("Profiles | Texas", ticket, conf, answer(201)) == {"key": "AB-1", "url": "https://jira.test/browse/AB-1"} and len(sent) == 1
for client, settings in [(answer(401), conf), (answer(400), conf), (None, {})]:
    try:
        jira.create("t", "x", settings, client)
        raise AssertionError("should have refused")
    except jira.TicketProblem as exc:
        assert "made-up" not in str(exc)
assert result["rows_checked"] == ANALYSIS_ROWS and result["rows_in_file"] == whole.rows
assert "summary" not in {t for r in rows.values() for t in r["targets"]}, "a made-up column was accepted"
ids = [t["id"] for t in all_targets()]
assert len(ids) == len(set(ids))


def broken(_):
    raise RuntimeError("secret detail")


fallback = map_with_ai_or_rules(table, "Texas", llm=broken, use_jev=False)
assert fallback["method"] == "rules" and "secret" not in fallback["method_note"]
print(fallback["method_note"])
print("AI path: all right")

# First and last name travel together, even when only one was picked. A full name column makes the parts spare.
from app.ai_mapping.adapter import keep_names_whole  # noqa: E402


def _named(header: str, picked: dict) -> dict:
    t = read_table(header + "\n" + "\n".join(",".join(f"Ana{i}" for _ in header.split(",")) for i in range(5)))
    r = {"columns": [{"source_column": c.name, "fill_pct": 100, "targets": picked.get(c.name, []), "new_column": None, "decision": "left_to_decide"} for c in t.columns]}
    keep_names_whole(t, r)
    return {c["source_column"]: c["targets"] for c in r["columns"]}


assert _named("first_name,last_name,agency_name", {"last_name": ["fullName"]}) == {"first_name": ["fullName"], "last_name": ["fullName"], "agency_name": []}
assert _named("full_name,first_name,last_name", {"full_name": ["fullName"]}) == {"full_name": ["fullName"], "first_name": [], "last_name": []}
print("name parts: all right")

from app.mapping.engine import filled  # noqa: E402

assert filled(["currentPositions.title", "currentPositions.location"]) >= {"title", "location"} and "title" not in filled(["summary"])

from app.ai_mapping.adapter import keep_the_job  # noqa: E402


def _job(header: str, picked: dict, value: str = "6 - STAFF NURSE") -> dict:
    t = read_table(header + "\n" + "\n".join(",".join(value for _ in header.split(",")) for _ in range(3)))
    r = {"columns": [{"source_column": c.name, "targets": picked.get(c.name, []), "new_column": None} for c in t.columns]}
    keep_the_job(t, r)
    return {c["source_column"]: c["targets"] for c in r["columns"]}


assert _job("practice_position_type,setting", {}) == {"practice_position_type": ["currentPositions.title"], "setting": []}
assert _job("position_type,job", {"job": ["title"]})["position_type"] == [] and _job("position_code", {})["position_code"] == []
print("job title: all right")
