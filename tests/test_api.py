"""API tests with a fake model, so they run without credentials or cost."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.catalog import target_columns
from app.llm_mapper import MappingError, call_claude, output_schema, system_prompt, user_message
from app.main import app, get_llm
from app.mapper import field_paths
from app.schemas import MapRequest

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

    assert body["needs_review"] == ["gender"]
    assert "summary" in body["unfilled_dpd_columns"]
    assert "fullName" not in body["unfilled_dpd_columns"]

    unmapped = {u["source_field"] for u in body["unmapped_source_fields"]}
    assert {"internal_score", "person_id", "about", "schools"} <= unmapped

    assert '"fullName": "full_name",' in body["mapper_dict"]
    assert "# TODO skills: split_string" in body["mapper_dict"]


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


class FakeDraupClient:
    """Stands in for DraupLLMManager: streams the reply in chunks like litellm does."""

    def __init__(self, text, finish="stop"):
        self.text, self.finish, self.kwargs = text, finish, None

    def completion(self, **kwargs):
        self.kwargs = kwargs
        half = len(self.text) // 2
        pieces = [self.text[:half], self.text[half:]]
        chunks = [_Obj(model="claude-sonnet-5-5",
                       choices=[_Obj(delta=_Obj(content=p), finish_reason=None)]) for p in pieces]
        chunks.append(_Obj(model="claude-sonnet-5-5",
                           choices=[_Obj(delta=_Obj(content=None), finish_reason=self.finish)]))
        return iter(chunks)


def test_call_claude_through_draup_client():
    req = MapRequest(**EXAMPLE)
    fake = FakeDraupClient(json.dumps({"mappings": [], "unmapped_source_fields": []}))
    result = call_claude(req, client=fake)
    assert result["mappings"] == [] and result["_model"] == "claude-sonnet-5-5"
    assert fake.kwargs["model"] == "claude-sonnet-5-5"
    assert fake.kwargs["stream"] is True
    assert fake.kwargs["response_format"]["json_schema"]["strict"] is True
    assert [m["role"] for m in fake.kwargs["messages"]] == ["system", "user"]


def test_call_claude_rejects_cut_off_reply():
    req = MapRequest(**EXAMPLE)
    with pytest.raises(MappingError, match="max_tokens"):
        call_claude(req, client=FakeDraupClient('{"mappings": [', finish="length"))


def test_prompt_and_schema():
    req = MapRequest(**EXAMPLE)
    assert "<dpd_columns>" in system_prompt()
    assert "acme_people_api" in user_message(req)
    schema = output_schema(list(target_columns()))
    item = schema["properties"]["mappings"]["items"]
    assert item["properties"]["dpd_column"]["enum"] == list(target_columns())
    assert "synon_location" not in target_columns()
