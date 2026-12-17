"""python -m tests.run_ladder : Claude proposes, JEV decides, the ladder applies. Made-up Claude and
JEV answers, so no key and no cost. Every step of ai_mapping/ladder.py is checked once."""
import re

from app.ai_mapping.adapter import map_with_ai_or_rules
from app.ai_mapping.jev import config
from app.ai_mapping.ladder import first_questions, state
from app.mapping.profiler import read_table

HEAD = ["NAME", "EMPTY", "Same Address or not", "ROW NUMBER", "LICENSE TYPE", "LICENSE TYPE 2", "COUNTY",
        "BUSINESS NAME", "SUBTYPE", "CE FLAG", "LEVEL CODE"]
ROWS = [[f"\"SMITH, JOHN{i}\"", "", "Y" if i % 2 else "N", str(i), "A/C Technician", "Electrician", "TRAVIS",
         f"ACME {i} LLC", "Journeyman", "Y" if i % 3 else "N", f"L{i % 4}"] for i in range(30)]
CSV = "\n".join(",".join(r) for r in [HEAD, *ROWS])
table = read_table(CSV)


def m(column, fields, subs=(), transform="direct"):
    return {"dpd_column": column, "source_fields": fields, "transform": transform, "notes": "", "confidence": 0.9,
            "reason": "Claude's reason", "sub_fields": [{"dpd_field": d, "source_field": s} for d, s in subs]}


CLAUDE = {
    "_model": "made-up", "source_summary": "Licences.",
    "mappings": [m("fullName", ["NAME"]), m("location", ["COUNTY"]),
                 m("certification", ["LICENSE TYPE"], [("name", "LICENSE TYPE")], "array_of_struct"),
                 m("currentPositions", ["BUSINESS NAME"], [("companyName", "BUSINESS NAME")], "array_of_struct")],
    "new_columns": [{"source_field": "SUBTYPE", "name": "subtype", "parent": "certification", "type": "text",
                     "description": "Licence level", "reason": "no DPD column holds it", "confidence": 0.8}],
    "unmapped_source_fields": [],
    "candidates": [{"source_field": "LICENSE TYPE 2", "targets": ["certification.name", "title"]},
                   {"source_field": "BUSINESS NAME", "targets": ["mvp_company_name", "fullName"]},
                   {"source_field": "SUBTYPE", "targets": ["certification.name"]}],
}


def choice(pick, **p):
    return {"choice": pick, "confidence": p.get(pick, 0.0), "probabilities": {k: v for k, v in p.items()}}


# Per column: (about_person, target, is_new, holds_field)
JEV = {
    "NAME": (0.95, choice("fullName", fullName=0.9), 0.1, None),                                   # step 3
    "ROW NUMBER": (0.1, choice("none", none=0.9), 0.1, None),                                      # step 2
    "COUNTY": (0.9, choice("location", location=0.6, none=0.3), 0.2, 0.8),                         # step 4 passes
    "BUSINESS NAME": (0.9, choice("fullName", fullName=0.5, **{"currentPositions.companyName": 0.3}), 0.3, 0.2),  # step 5
    "SUBTYPE": (0.9, choice("none", none=0.55, **{"certification.name": 0.4}), 0.85, 0.2),       # second check fails -> Claude's column
    "CE FLAG": (0.9, choice("none", none=0.95, **{"certification.name": 0.05}), 0.9, None),      # step 6, named by Claude
    "LEVEL CODE": (0.8, choice("none", none=0.9), 0.8, None),                                      # step 6, named from header
    "LICENSE TYPE": (0.95, choice("certification.name", **{"certification.name": 0.95}), 0.1, None),
    "LICENSE TYPE 2": (0.95, choice("certification.name", **{"certification.name": 0.8, "title": 0.3}), 0.1, None),  # conflict
}
asked = []


def fake_jev(text, questions):
    column = re.search(r'Column: "(.+)"', text).group(1)
    asked.append((column, sorted(questions)))
    about, target, is_new, holds = JEV[column]
    if "holds_field" in questions:
        return {"model": "jev-test", "answers": {"holds_field": {"noul": holds}}}
    if "target" in questions:
        offered = set(questions["target"]["criteria"])
        assert set(target["probabilities"]) <= offered, (column, target["probabilities"], offered)
    return {"model": "jev-test", "answers": {"about_person": {"noul": about}, "target": target, "is_new": {"noul": is_new}}}


named = []


def fake_names(columns, summary):
    named.append([c["source_field"] for c in columns])
    return {"CE FLAG": {"name": "continuingEducationFlag", "parent": "", "type": "boolean", "description": "made up"},
            "LEVEL CODE": {"name": "not a name!", "parent": "", "type": "text", "description": ""}}


result = map_with_ai_or_rules(table, "Texas", llm=lambda _: CLAUDE, jev_call=fake_jev, name_columns=fake_names)
rows = {r["source_column"]: r for r in result["columns"]}
step = {c: (r["decision"], r["confidence"], r["targets"], (r["check"] or {}).get("step")) for c, r in rows.items()}
for c, s in step.items():
    print(f"  {c:20} {s}")

assert result["method"] == "ai" and "JEV (jev-test) decided" in result["method_note"], result["method_note"]
assert step["EMPTY"][0] == "left_to_decide" and step["EMPTY"][3] == "Empty"
assert step["Same Address or not"][3] == "Derived flag", "a yes/no flag about another column: rules, no AI"
assert "Same Address or not" not in {c for c, _ in asked} and "EMPTY" not in {c for c, _ in asked}
assert step["CE FLAG"][3] != "Derived flag", "a flag that is its own information is not a derived flag"
assert step["ROW NUMBER"][:2] == ("left_to_decide", "none") and step["ROW NUMBER"][3] == "Not about the person"
assert step["NAME"] == ("mapped", "high", ["fullName"], "JEV's pick")
assert step["COUNTY"] == ("mapped", "medium", ["location"], "Second check")
assert step["BUSINESS NAME"] == ("mapped", "none", ["currentPositions.companyName"], "Claude's pick, JEV unsure"), \
    "a low second check takes Claude's pick, Not sure"
assert step["SUBTYPE"][0] == "column_addition" and rows["SUBTYPE"]["new_column"]["name"] == "subtype"
assert step["CE FLAG"][0] == "column_addition" and rows["CE FLAG"]["new_column"]["type"] == "boolean"
assert rows["LEVEL CODE"]["new_column"]["name"] == "levelCode" and "header" in step["LEVEL CODE"][3], \
    "a name Claude can't give is made from the header, and marked"
assert named == [["CE FLAG", "LEVEL CODE"]], "one naming call, only for columns Claude had not named"
assert step["LICENSE TYPE"] == ("mapped", "high", ["certification.name"], "JEV's pick")
assert step["LICENSE TYPE 2"] == ("mapped", "none", ["title"], "Next choice (place taken)"), \
    "the lower score on a taken place takes its next choice"
assert all(r["check"] for r in rows.values()), "every column says which step decided it"
assert result["summary"] == {d: sum(r["decision"] == d for r in rows.values()) for d in result["summary"]}

# JEV's input is the same whatever Claude said: no summary, options sorted.
cfg = config()
column = next(c for c in table.columns if c.name == "COUNTY")
text = state(table, column, rows["COUNTY"], "Texas", cfg["examples"])
assert "Licences." not in text and '"TRAVIS"' in text
assert list(first_questions(cfg, sorted(["zip", "location"]))["target"]["criteria"]) == ["location", "zip", "none"]
assert "Location" in first_questions(cfg, ["location"])["is_new"]["instructions"], "is_new sees the places offered"

# The next choice needs some weight: below next_choice_at the loser takes Claude's column or is left.
JEV["LICENSE TYPE 2"] = (0.95, choice("certification.name", **{"certification.name": 0.8, "title": 0.05}), 0.1, None)
low = {r["source_column"]: r for r in map_with_ai_or_rules(table, "Texas", llm=lambda _: CLAUDE, jev_call=fake_jev,
                                                             name_columns=fake_names)["columns"]}
assert low["LICENSE TYPE 2"]["decision"] == "left_to_decide" and low["LICENSE TYPE 2"]["check"]["step"] == "Place taken"


def down(*_):
    raise ConnectionError("no route")


off = map_with_ai_or_rules(table, "Texas", llm=lambda _: CLAUDE, jev_call=down, name_columns=fake_names)
off_rows = {r["source_column"]: r for r in off["columns"]}
assert "JEV could not be reached" in off["method_note"]
assert off_rows["NAME"]["targets"] == ["fullName"] and off_rows["NAME"]["confidence"] == "none", \
    "without JEV, Claude's picks stay, marked Not sure"
assert off_rows["NAME"]["check"]["step"] == "JEV unavailable"


def broken(_):
    raise RuntimeError("no Claude")


rules_then_jev = map_with_ai_or_rules(table, "Texas", llm=broken, jev_call=fake_jev, name_columns=fake_names)
assert "Our rules proposed" in rules_then_jev["method_note"] and rules_then_jev["method"] == "ai"
assert {r["source_column"]: r for r in rules_then_jev["columns"]}["NAME"]["targets"] == ["fullName"]
assert map_with_ai_or_rules(table, "Texas", llm=lambda _: CLAUDE, use_jev=False)["columns"][0].get("check") is None
print("ladder: all right")
