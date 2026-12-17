"""python -m tests.run_ai_mapping : the AI path with made-up AI answers, so no key and no cost."""
from pathlib import Path

from app.ai_mapping.adapter import SAMPLE_ROWS, all_targets, build_request, map_with_ai_or_rules
from app.mapping.profiler import read_table
from tests.run_tdlr import ANSWER, show

table = read_table((Path(__file__).parents[1] / "app/samples/tdlr_sample.csv").read_text())


def m(column, fields, transform="direct", subs=(), confidence=0.95):
    return {"dpd_column": column, "source_fields": fields, "transform": transform, "notes": "", "confidence": confidence,
            "reason": "made up", "sub_fields": [{"dpd_field": d, "source_field": s} for d, s in subs]}


LICENCE = [("name", "LICENSE TYPE"), ("licenseNumber", "LICENSE NUMBER"), ("i18nEndDate", "LICENSE EXPIRATION DATE")]
MAPPINGS = [m("fullName", ["NAME"]), m("title", ["LICENSE TYPE"]), m("location", ["BUSINESS COUNTY"], confidence=0.6),
            m("certification", [s for _, s in LICENCE], "array_of_struct", LICENCE),
            m("currentPositions", ["BUSINESS NAME"], "array_of_struct", [("companyName", "BUSINESS NAME")]),
            m("summary", ["NOT A COLUMN"])]
used = {f for x in MAPPINGS for f in x["source_fields"]}
other = [c.name for c in table.columns if c.name not in used]
fake = {"mappings": MAPPINGS, "_model": "made-up",
        "unmapped_source_fields": [{"source_field": n, "reason": "not needed"} for n in other[1:]]}

request = build_request(table, "Texas")
sent = request.model_dump_json()
assert len(request.sample_rows) == SAMPLE_ROWS
private = build_request(read_table("name,tel,contact,address\nA B,5125557788,a.b@mail.com,742 Evergreen Rd\n"), "x").model_dump_json()
assert not any(v in private for v in ("5125557788", "a.b@mail.com", "742")), "contact details were sent to the AI"

result = map_with_ai_or_rules(table, "Texas", llm=lambda _: fake)
show(result, ANSWER)
rows = {r["source_column"]: r for r in result["columns"]}
assert result["method"] == "ai"
assert all(set(rows[c]["targets"]) == t for c, t in ANSWER.items())
assert rows["BUSINESS COUNTY"]["decision"] == "review", "an unsure answer goes to a person"
assert rows[other[0]]["decision"] == "review", "a column the AI forgot goes to a person"
assert "summary" not in {t for r in rows.values() for t in r["targets"]}, "a made-up column was accepted"
ids = [t["id"] for t in all_targets()]
assert len(ids) == len(set(ids))


def broken(_):
    raise RuntimeError("secret detail")


fallback = map_with_ai_or_rules(table, "Texas", llm=broken)
assert fallback["method"] == "rules" and "secret" not in fallback["method_note"]
print(fallback["method_note"])
print("AI path: all right")
