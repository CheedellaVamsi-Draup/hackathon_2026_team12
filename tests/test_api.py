"""API tests with a fake model, so they run without credentials or cost."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.catalog import target_columns
from app.csv_input import request_from_csv, request_from_csv_text
from app.llm_mapper import MappingError, call_claude, output_schema, system_prompt, user_message
from app.main import app, get_llm
from app.mapper import field_paths
from app.schemas import MapRequest

CSV_PATH = Path(__file__).resolve().parent.parent / "examples" / "acme_people.csv"
EXAMPLE = json.loads(
    (Path(__file__).resolve().parent.parent / "examples" / "acme_people_request.json").read_text()
)

FAKE_PROPOSAL = {
    "mappings": [
        {"dpd_column": "fullName", "source_fields": ["full_name"], "transform": "direct",
         "sub_fields": [], "notes": "", "confidence": 0.98, "reason": "person names"},
        {"dpd_column": "publicLink", "source_fields": ["linkedin_profile"], "transform": "direct",
         "sub_fields": [], "notes": "", "confidence": 0.95, "reason": "linkedin.com/in URLs"},
        {"dpd_column": "skills", "source_fields": ["skills_csv"], "transform": "split_string",
         "sub_fields": [], "notes": "split on ', '", "confidence": 0.9, "reason": "comma list"},
        {"dpd_column": "currentPositions", "source_fields": ["jobs"], "transform": "array_of_struct",
         "sub_fields": [
             {"dpd_field": "companyName", "source_field": "employer"},
             {"dpd_field": "title", "source_field": "role"},
             {"dpd_field": "i18nStartDate", "source_field": "from"},
             {"dpd_field": "made_up_field", "source_field": "role"},
             {"dpd_field": "location", "source_field": "not_in_data"},
         ],
         "notes": "", "confidence": 0.85, "reason": "list of roles"},
        {"dpd_column": "gender", "source_fields": ["gender"], "transform": "direct",
         "sub_fields": [], "notes": "", "confidence": 0.6, "reason": "often null"},
        {"dpd_column": "summary", "source_fields": ["no_such_column"], "transform": "direct",
         "sub_fields": [], "notes": "", "confidence": 0.9, "reason": "hallucinated"},
        {"dpd_column": "not_a_dpd_column", "source_fields": ["about"], "transform": "direct",
         "sub_fields": [], "notes": "", "confidence": 0.9, "reason": "bad target"},
    ],
    "unmapped_source_fields": [
        {"source_field": "internal_score", "reason": "internal score, no DPD column"},
    ],
    "_model": "fake-model",
}


@pytest.fixture
def client():
    app.dependency_overrides[get_llm] = lambda: (lambda request: FAKE_PROPOSAL)
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["dpd_columns"] == len(target_columns())


def test_map_keeps_valid_and_drops_invalid(client):
    resp = client.post("/map", json=EXAMPLE)
    assert resp.status_code == 200, resp.text
    body = resp.json()

    mapped = {m["dpd_column"]: m for m in body["mappings"]}
    assert set(mapped) == {"fullName", "publicLink", "skills", "currentPositions", "gender"}

    # struct fields that are not DPD fields, or not in the data, are removed
    subs = {s["dpd_field"] for s in mapped["currentPositions"]["sub_fields"]}
    assert subs == {"companyName", "title", "i18nStartDate"}
    assert any("made_up_field" in d for d in body["dropped"])
    assert any("not_in_data" in d for d in body["dropped"])
    assert any("no_such_column" in d for d in body["dropped"])
    assert any("not_a_dpd_column" in d for d in body["dropped"])

    # Claude scored gender 0.6; the rules map it with 0.95, so their mapping replaces it
    assert mapped["gender"]["method"] == "rules" and mapped["gender"]["confidence"] == 0.95
    assert body["method"] == "ai+rules" and "gender" in body["method_note"]
    assert mapped["fullName"]["method"] == "ai"          # high-score Claude mappings are kept
    assert body["needs_review"] == []
    assert body["data_checks"]["rows_checked"] == 20
    assert body["data_checks"]["missing_core"] == ["Location"]   # positions cover title + company
    assert "summary" in body["unfilled_dpd_columns"]
    assert "fullName" not in body["unfilled_dpd_columns"]

    unmapped = {u["source_field"] for u in body["unmapped_source_fields"]}
    assert {"internal_score", "person_id", "about", "schools"} <= unmapped

    assert '"fullName": "full_name",' in body["mapper_dict"]
    assert "# TODO skills: split_string" in body["mapper_dict"]


def test_rules_take_over_when_claude_fails():
    def broken_llm(request):
        raise RuntimeError("ExpiredToken: the security token included in the request is expired")

    app.dependency_overrides[get_llm] = lambda: broken_llm
    try:
        with open(CSV_PATH, "rb") as f:
            resp = TestClient(app).post("/map/csv", files={"file": ("acme_people.csv", f, "text/csv")})
    finally:
        app.dependency_overrides.clear()
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["method"] == "rules" and body["model"] == "fallback-rules"
    assert "ExpiredToken" in body["method_note"]
    mapped = {m["dpd_column"]: m for m in body["mappings"]}
    assert {"fullName", "publicLink", "location", "gender", "skills"} <= set(mapped)
    assert all(m["method"] == "rules" for m in body["mappings"])
    assert mapped["publicLink"]["source_fields"] == ["linkedin_profile"]
    # JSON-list columns are left alone: flat rules cannot map nested fields
    assert "education" not in mapped and "currentPositions" not in mapped
    unmapped = {u["source_field"]: u["reason"] for u in body["unmapped_source_fields"]}
    assert "nested JSON" in unmapped["schools"]


def test_low_score_kept_when_rules_are_not_more_confident():
    from app.mapper import merge_low_scores
    from app.fallback.convert import RulesResult
    from app.schemas import ColumnMapping, DataChecks

    ai = [ColumnMapping(dpd_column="title", source_fields=["headline_text"], transform="direct",
                        confidence=0.65, reason="")]
    rules = RulesResult([ColumnMapping(dpd_column="title", source_fields=["role"], transform="direct",
                                       confidence=0.6, reason="", method="rules")], {},
                        DataChecks(rows_checked=1, warnings=[], missing_core=[], unique_key=[]))
    merged, replaced = merge_low_scores(ai, rules)
    assert replaced == [] and merged[0].method == "ai"


def test_rule_targets_are_dpd_columns():
    from app.catalog import struct_fields
    from app.fallback.engine import load_targets

    for t in load_targets("profile")["targets"]:
        column, _, field = t["id"].partition(".")
        if column == "zip":          # a location helper, reported as a note
            continue
        assert column in target_columns(), t["id"]
        if field:
            assert field in struct_fields(column), t["id"]


def test_rules_on_their_own_sample_are_unchanged():
    sample = Path(__file__).resolve().parent.parent / "fallback-rules" / "sample_invented_people.csv"
    if not sample.exists():
        pytest.skip("fallback-rules sample not present")
    from app.fallback.engine import map_table
    from app.fallback.profiler import read_table

    result = map_table(read_table(sample.read_text()))
    assert result["summary"] == {"map": 6, "skip": 17, "review": 0}
    assert result["unique_key"] == ["LICENSE TYPE", "LICENSE NUMBER"]


def test_request_limits(client):
    too_many = dict(EXAMPLE, sample_rows=EXAMPLE["sample_rows"] * 2)
    assert client.post("/map", json=too_many).status_code == 422
    assert client.post("/map", json=dict(EXAMPLE, sample_rows=[])).status_code == 422


def test_columns_inferred_from_rows():
    req = MapRequest(**EXAMPLE)
    names = [c.name for c in req.columns]
    assert names[:3] == ["person_id", "full_name", "headline_text"]


def test_field_paths_walk_lists():
    paths = field_paths(EXAMPLE["sample_rows"])
    assert {"jobs", "jobs.employer", "schools.school"} <= paths


class _Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class FakeAnthropic:
    """Stands in for anthropic.Anthropic: records the request, returns a canned response."""

    def __init__(self, text, stop_reason="end_turn"):
        self.kwargs = None
        outer = self

        class _Messages:
            def create(self, **kwargs):
                outer.kwargs = kwargs
                return _Obj(model="claude-sonnet-5-5", stop_reason=stop_reason, stop_details=None,
                            content=[_Obj(type="text", text=text)])

        self.beta = _Obj(messages=_Messages())


def test_call_claude_request_shape():
    req = MapRequest(**EXAMPLE)
    fake = FakeAnthropic(json.dumps({"mappings": [], "unmapped_source_fields": []}))
    result = call_claude(req, client=fake)
    assert result["mappings"] == [] and result["_model"] == "claude-sonnet-5-5"
    assert fake.kwargs["model"] == "claude-sonnet-5-5"
    assert fake.kwargs["output_config"]["format"]["type"] == "json_schema"
    assert "<dpd_columns>" in fake.kwargs["system"][0]["text"]
    assert fake.kwargs["messages"][0]["role"] == "user"


def test_call_claude_rejects_cut_off_reply():
    req = MapRequest(**EXAMPLE)
    with pytest.raises(MappingError, match="max_tokens"):
        call_claude(req, client=FakeAnthropic('{"mappings": [', stop_reason="max_tokens"))


def test_csv_input():
    req = request_from_csv(str(CSV_PATH))
    assert req.source_name == "acme_people"
    assert len(req.sample_rows) == 20
    assert [c.name for c in req.columns][:2] == ["person_id", "full_name"]
    first = req.sample_rows[0]
    assert isinstance(first["jobs"], list) and first["jobs"][0]["employer"] == "Northwind"
    assert req.sample_rows[1]["about"] is None           # blank cell -> None
    assert first["city"] == "Austin, Texas"                # quoted comma kept


def test_csv_limits_rows():
    header = "a,b\n"
    text = header + "".join(f"{i},x\n" for i in range(30))
    assert len(request_from_csv_text(text, "t").sample_rows) == 20
    with pytest.raises(ValueError):
        request_from_csv_text("a,b\n", "t")


def test_map_csv_upload(client):
    with open(CSV_PATH, "rb") as f:
        resp = client.post("/map/csv", files={"file": ("acme_people.csv", f, "text/csv")})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["source_name"] == "acme_people"
    assert {m["dpd_column"] for m in body["mappings"]} >= {"fullName", "currentPositions"}


def test_cors_allows_a_browser_frontend(client):
    resp = client.options("/map/csv", headers={
        "Origin": "http://localhost:3000",
        "Access-Control-Request-Method": "POST",
    })
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] in ("*", "http://localhost:3000")


def test_prompt_and_schema():
    req = MapRequest(**EXAMPLE)
    assert "<dpd_columns>" in system_prompt()
    assert "acme_people_api" in user_message(req)
    schema = output_schema(list(target_columns()))
    item = schema["properties"]["mappings"]["items"]
    assert item["properties"]["dpd_column"]["enum"] == list(target_columns())
    assert "synon_location" not in target_columns()


def test_columns_only_request(client):
    """No sample rows: names, types and nested fields alone. The rules cannot run on names."""
    body = {"source_name": "names_only", "columns": [
        {"name": "full_name", "type": "string"},
        {"name": "linkedin_profile", "type": "string"},
        {"name": "skills_csv", "type": "string"},
        {"name": "gender", "type": "string"},
        {"name": "jobs", "type": "list<struct>", "fields": ["employer", "role", "from", "to"]},
        {"name": "internal_score", "type": "number"},
    ]}
    resp = client.post("/map", json=body)
    assert resp.status_code == 200, resp.text
    out = resp.json()
    mapped = {m["dpd_column"]: m for m in out["mappings"]}
    # nested fields declared in `fields` are valid struct sources; undeclared ones are dropped
    subs = {s["dpd_field"] for s in mapped["currentPositions"]["sub_fields"]}
    assert subs == {"companyName", "title", "i18nStartDate"}
    assert out["data_checks"] is None and out["method"] == "ai"


def test_request_needs_rows_or_columns(client):
    assert client.post("/map", json={"source_name": "x"}).status_code == 422
