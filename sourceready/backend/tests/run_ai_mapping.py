"""python -m tests.run_ai_mapping : the AI path with made-up AI answers, so no key and no cost."""
from pathlib import Path

from app.ai_mapping.adapter import all_targets, build_request, map_with_ai_or_rules
from app.mapping.profiler import ANALYSIS_ROWS, read_sample, read_table
from tests.run_tdlr import ANSWER, show

text = (Path(__file__).parents[1] / "app/samples/tdlr_sample.csv").read_text()
# As the API does: 30 rows picked from the whole file, every column kept, every row counted.
table = read_sample(text)
whole = read_table(text)
assert table.rows == ANALYSIS_ROWS and table.rows_in_file == whole.rows > ANALYSIS_ROWS
assert [c.name for c in table.columns] == [c.name for c in whole.columns], "a column was lost"


def m(column, fields, transform="direct", subs=(), confidence=0.95):
    return {"dpd_column": column, "source_fields": fields, "transform": transform, "notes": "", "confidence": confidence,
            "reason": "made up", "sub_fields": [{"dpd_field": d, "source_field": s} for d, s in subs]}


LICENCE = [("name", "LICENSE TYPE"), ("licenseNumber", "LICENSE NUMBER"), ("i18nEndDate", "LICENSE EXPIRATION DATE")]
# LICENSE TYPE gets two targets; the surer one (certification) must be the one kept.
MAPPINGS = [m("fullName", ["NAME"]), m("title", ["LICENSE TYPE"], confidence=0.8), m("location", ["BUSINESS COUNTY"], confidence=0.6),
            m("certification", [s for _, s in LICENCE], "array_of_struct", LICENCE),
            m("currentPositions", ["BUSINESS NAME"], "array_of_struct", [("companyName", "BUSINESS NAME")]),
            m("summary", ["NOT A COLUMN"])]
used = {f for x in MAPPINGS for f in x["source_fields"]}
other = [c.name for c in table.columns if c.name not in used]
fake = {"mappings": MAPPINGS, "_model": "made-up",
        "unmapped_source_fields": [{"source_field": n, "reason": "no place in a profile"} for n in other[1:]]}

request = build_request(table, "Texas")
sent = request.model_dump_json()
assert len(request.sample_rows) == ANALYSIS_ROWS, "the AI sees the same 30 rows the rules saw"
assert len(build_request(whole, "Texas").sample_rows) == ANALYSIS_ROWS
private = build_request(read_table("name,tel,contact,address\nA B,5125557788,a.b@mail.com,742 Evergreen Rd\n"), "x").model_dump_json()
assert not any(v in private for v in ("5125557788", "a.b@mail.com", "742")), "contact details were sent to the AI"

result = map_with_ai_or_rules(table, "Texas", llm=lambda _: fake)
show(result, ANSWER)
rows = {r["source_column"]: r for r in result["columns"]}
assert result["method"] == "ai"
assert all(set(rows[c]["targets"]) == t for c, t in ANSWER.items())
assert len(rows) == len(table.columns), "every column of the file is in the result"
assert {r["decision"] for r in rows.values()} <= {"mapped", "left_to_decide"}
assert all((r["decision"] == "mapped") == bool(r["targets"]) for r in rows.values()), "mapped means it has a target"
unsure = rows["BUSINESS COUNTY"]
assert unsure["decision"] == "mapped" and unsure["confidence"] == "none", "an unsure answer is mapped, for a person to check"
assert all(len(r["targets"]) <= 1 for r in rows.values()), "one target per column"
assert all(r["decision"] == "left_to_decide" for r in rows.values() if not r["fill_pct"]), "an empty column is left to decide"
forgot = rows[other[0]]
assert forgot["decision"] == "left_to_decide" or forgot["confidence"] == "none", "a column the AI forgot is only a guess"
full = [r for r in rows.values() if r["fill_pct"]]
print(f"{sum(r['decision'] == 'mapped' for r in full)} of {len(full)} columns with values are mapped")
assert result["rows_checked"] == ANALYSIS_ROWS and result["rows_in_file"] == whole.rows
assert "summary" not in {t for r in rows.values() for t in r["targets"]}, "a made-up column was accepted"
ids = [t["id"] for t in all_targets()]
assert len(ids) == len(set(ids))


def broken(_):
    raise RuntimeError("secret detail")


fallback = map_with_ai_or_rules(table, "Texas", llm=broken)
assert fallback["method"] == "rules" and "secret" not in fallback["method_note"]
print(fallback["method_note"])
print("AI path: all right")
