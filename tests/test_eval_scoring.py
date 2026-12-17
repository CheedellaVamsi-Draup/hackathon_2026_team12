"""The evaluation's scoring, on hand-made mappings (no data, no Claude)."""

import importlib.util
import json
from pathlib import Path

from app.catalog import struct_fields, target_columns
from app.llm_mapper import system_prompt
from app.schemas import ColumnMapping, SubFieldMapping

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("run_eval", ROOT / "eval" / "run_eval.py")
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)


def m(col, sources, subs=()):
    return ColumnMapping(dpd_column=col, source_fields=sources, transform="direct", confidence=0.9, reason="",
                         sub_fields=[SubFieldMapping(dpd_field=f, source_field=s) for f, s in subs])


class FakeKey:
    def __init__(self, pairs, slots, alts=None):
        self.pairs, self.slots, self.alts = pairs, slots, alts or {}
        self.columns = {c for c, _ in pairs}
        self.struct_columns = {c for c, _ in slots}


def test_pairs_and_struct_fields():
    key = FakeKey(
        pairs={("fullName", "first"), ("fullName", "last"), ("raw_headline", "headline"), ("currentPositions", "jobs")},
        slots={("currentPositions", "companyName"): {"employer"}, ("currentPositions", "title"): {"role"},
               ("currentPositions", "startDateYear"): {"from", "from_year"}},
    )
    s = run_eval.score([
        m("fullName", ["first", "last"]),
        m("headline", ["headline"]),                       # counts as raw_headline
        m("currentPositions", ["jobs"], [("companyName", "jobs.employer"), ("title", "job_title"),
                                         ("startDateYear", "from_year")]),   # an accepted alternative
        m("gender", ["sex"]),                              # not in the key: wrong
    ], key)
    assert s["recall"] == 1.0 and s["precision"] == 0.8
    assert s["wrong"] == ["gender <- sex"]
    assert s["sub_recall"] == 2 / 3 and s["sub_precision"] == 2 / 3
    assert s["wrong_fields"] == ["currentPositions.title <- job_title"]


def test_alternative_columns_stand_for_the_key():
    key = FakeKey(pairs={("secondary_specialties", "sec_1"), ("secondary_specialties", "sec_2")}, slots={},
                  alts={"secondary_specialties": [["sec_all"]]})
    s = run_eval.score([m("secondary_specialties", ["sec_all"])], key)
    assert s["recall"] == 1.0 and s["precision"] == 1.0 and s["wrong"] == []


def test_answer_keys_name_real_dpd_columns():
    for path in (ROOT / "eval" / "answer_keys").glob("*.json"):
        key = json.loads(path.read_text())
        for col, entry in key["columns"].items():
            assert col in target_columns(), f"{path.name}: {col}"
            for field in entry.get("fields", {}):
                assert field in struct_fields(col), f"{path.name}: {col}.{field}"


def test_hidden_names_leave_the_prompt():
    assert "google_author_name" in system_prompt()
    assert "google_author_name" not in system_prompt(exclude_seen_as={"google_author_name"})
    assert "<dpd_columns>" in system_prompt(exclude_seen_as={"google_author_name"})
