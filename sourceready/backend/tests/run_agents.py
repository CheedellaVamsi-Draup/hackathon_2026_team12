"""python -m tests.run_agents : Step 1's agent team with a made-up Claude, so no key and no cost."""
from app.discover import gaps
from app.discover.agents import runs
from app.discover.agents.llm import Usage, extract_json
from app.discover.agents.pipeline import Run, to_result
from app.schemas import AgentResult, AgentRun

HVAC = "HVAC Service & Maintenance"
QUIET = lambda _: []  # no Trino: the brief uses the saved numbers

# The brief: who to look for, the gap, where to search, and what we already know.
gaps._cache.clear()
original = gaps.analyse
gaps.analyse = lambda country, query=None, today=None: original(country, query=QUIET, today=today)
brief = gaps.brief("USA", HVAC)
assert brief["country"] == "United States of America" and brief["family"]["name"] == HVAC
assert brief["family"]["target_roles"] and brief["gap"]["estimated_workforce"] > 0 and brief["search"]["languages"]
assert brief["search"]["regions"]["level"] == "state", "US briefs say which states are known and open"
known = [s["name"] for bucket in brief["known_sources"].values() for s in bucket]
assert any("Connecticut" in n for n in known), "the agents are told what we already know"


class FakeClaude:
    """Answers each agent with a made-up reply, like the real ones."""

    def __init__(self):
        self.usage, self.asked = Usage(), []

    def run(self, role, system, user, model):
        self.asked.append((role, model))
        assert "Individual people only" in system, "every agent gets the shared rules"
        self.usage.calls.append({"role": role, "model": model, "searches": 2, "fetches": 3, "usd": 0.5})
        if role == "scout":
            return {"searches": ["hvac licence csv"], "rejected_on_sight": [{"name": "Some directory", "url": "x", "reason": "companies"}],
                    "candidates": [
                        {"id": "c1", "name": "Board A", "url": "https://a.example/licences.csv", "why_relevant": "Call 512-555-0100 or a.b@mail.com",
                         "evidence": [{"url": "https://a.example", "quote": " ".join(["word"] * 30)}], "access_hint": "bulk file"},
                        {"id": "c2", "name": "Lookup B", "url": "https://b.example", "access_hint": "lookup only"}]}
        if role == "analyst":
            return {"profiles": [{"id": "c1", "access": "bulk file", "records": {"individuals_in_scope": 11000}, "legal": {"verdict": "usable"}},
                                 {"id": "c2", "access": "lookup only"}]}
        if role == "lead":
            return {"decisions": [{"id": "c2", "decision": "reject", "gate_failed": "lookup only", "score": {"value": 1}},
                                  {"id": "c1", "decision": "shortlist", "rationale": "Free bulk file.",
                                   "score": {"value": 20, "uniqueness": 15, "trust": 15, "harvestability": 15, "mapping": 5, "freshness": 5, "total": 99}}],
                    "recommendation": "Load Board A.", "partnership_targets": [{"name": "Union C", "people": 50000, "why": "Ask for a list"}]}
        return {"reports": [{"id": "c1", "verdict": "harvestable", "download": {"url": "https://a.example/licences.csv"}, "effort": "S"}]}


fake = FakeClaude()
stages = []
pipeline = Run(brief, fake, status=lambda stage, cost, **kw: stages.append(stage)).go()
assert stages == ["scouts", "analyst", "team lead", "harvester"]
assert [r for r, _ in fake.asked] == ["scout", "analyst", "lead", "harvester"]
assert dict(fake.asked)["lead"] == "claude-opus-5-5" and dict(fake.asked)["scout"] == "claude-sonnet-5-5"

result = to_result(pipeline["briefs"][0], pipeline, saved=False)
AgentResult(**result)
first, second = result["sources"]
assert first["name"] == "Board A" and first["decision"] == "shortlist" and second["decision"] == "reject", "shortlisted first"
assert first["score"] == 75, "the total is the sum of the parts, not what the team lead wrote"
assert first["harvest"]["verdict"] == "harvestable" and first["people_in_scope"] == "11000"
assert "512-555" not in first["why"] and "@" not in first["why"], "no contact data is kept"
assert len(first["evidence"][0]["quote"].split()) <= 16, "quotes are cut to 15 words"
assert result["counts"]["shortlisted"] == 1 and result["counts"]["harvestable"] == 1 and result["counts"]["rejected_on_sight"] == 1
assert result["recommendation"] == "Load Board A." and result["partners"][0]["name"] == "Union C"
assert pipeline["cost"]["usd"] == 2.0 and pipeline["cost"]["searches"] == 8

# In the background: a run reports its stage, and keeps its result.
done = runs.start("USA", HVAC, client_factory=FakeClaude, wait=True)
AgentRun(**done)
assert done["stage"] == "done" and done["result"]["sources"][0]["name"] == "Board A"
assert runs.get(done["id"])["stage"] == "done"
(runs.KEPT / f"{done['id']}.json").unlink()


class BrokenClaude(FakeClaude):
    def run(self, role, system, user, model):
        raise RuntimeError("the AI could not be reached")


failed = runs.start("USA", HVAC, client_factory=BrokenClaude, wait=True)
assert failed["stage"] == "failed" and "could not be reached" in failed["error"]

# Chetan's 17 Dec runs are examples that need no AI call.
keys = [e["key"] for e in runs.examples()]
assert {"us-hvac", "us-mep-holdout", "jp-construction-deep"} <= set(keys), keys
for key in keys:
    AgentResult(**runs.example(key))
hvac = runs.example("us-hvac")
assert hvac["sources"][0]["decision"] == "shortlist" and "Connecticut" in hvac["sources"][0]["name"], hvac["sources"][0]["name"]
assert runs.example("jp-construction-deep")["partners"], "the deep dive has partnership targets"

assert extract_json('Here you go: ```json\n{"a": 1}\n```') == {"a": 1}
gaps.analyse = original
print(f"agents: {len(keys)} saved runs; US HVAC shortlist: {hvac['sources'][0]['name']}")
print("agents: all right")
