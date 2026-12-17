"""python -m tests.run_agents : Step 1's agent team with a made-up Claude, so no key and no cost."""
import re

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
    """Answers each agent with a made-up reply, like the real ones. Each scout finds a bulk file (c1) and a
    lookup (c2) for its angle; the later agents answer for whatever candidates they are given."""

    def __init__(self):
        self.usage, self.asked = Usage(), []

    def run(self, role, system, user, model):
        self.asked.append((role, model, system))
        assert "Individual people only" in system, "every agent gets the shared rules"
        self.usage.calls.append({"role": role, "model": model, "searches": 2, "fetches": 3, "usd": 0.5})
        ids = list(dict.fromkeys(re.findall(r'"id": "([^"]*c[12])"', user)))
        if role == "scout":
            angle = re.search(r'"angle_key": "([^"]+)"', user).group(1)
            p, tag = ("", "") if angle == "main" else (f"{angle}-", f" ({angle})")
            return {"searches": [f"hvac licence csv {angle}"], "rejected_on_sight": [{"name": "Some directory", "url": "x", "reason": "companies"}],
                    "candidates": [
                        {"id": f"{p}c1", "name": f"Board A{tag}", "url": "https://a.example/licences.csv", "why_relevant": "Call 512-555-0100 or a.b@mail.com",
                         "evidence": [{"url": "https://a.example", "quote": " ".join(["word"] * 30)}], "access_hint": "bulk file"},
                        {"id": f"{p}c2", "name": f"Lookup B{tag}", "url": "https://b.example", "access_hint": "lookup only"}]}
        if role == "analyst":
            return {"profiles": [{"id": i, "access": "bulk file", "records": {"individuals_in_scope": 11000}, "legal": {"verdict": "usable"}}
                                 if i.endswith("c1") else {"id": i, "access": "lookup only"} for i in ids]}
        if role == "lead":
            return {"decisions": [{"id": i, "decision": "shortlist", "rationale": "Free bulk file.",
                                   "score": {"value": 20, "uniqueness": 15, "trust": 15, "harvestability": 15, "mapping": 5, "freshness": 5, "total": 99}}
                                  if i.endswith("c1") else {"id": i, "decision": "reject", "gate_failed": "lookup only", "score": {"value": 1}} for i in ids],
                    "recommendation": "Load Board A.", "partnership_targets": [{"name": "Union C", "people": 50000, "why": "Ask for a list"}]}
        return {"reports": [{"id": i, "verdict": "harvestable", "download": {"url": "https://a.example/licences.csv"}, "effort": "S"}
                            for i in ids if i.endswith("c1")]}


fake = FakeClaude()
stages = []
pipeline = Run(brief, fake, status=lambda stage, cost, **kw: stages.append(stage)).go()
assert stages == ["scouts", "analyst", "team lead", "harvester"]
assert [r for r, _, _ in fake.asked] == ["scout", "analyst", "lead", "harvester"]
models = {r: m for r, m, _ in fake.asked}
assert models["lead"] == "claude-opus-5-5" and models["scout"] == "claude-sonnet-5-5"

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

# In the background: every run is a deep dive, one scout per angle; it reports its stage and keeps its result.
clients = []


def factory():
    clients.append(FakeClaude())
    return clients[-1]


done = runs.start("USA", HVAC, client_factory=factory, wait=True)
AgentRun(**done)
scouts = [system for role, _, system in clients[0].asked if role == "scout"]
assert len(scouts) == 4 and all("ANGLE:" in s for s in scouts), "four scouts, each on its own angle"
assert {s.split("ANGLE:")[1].split()[0] for s in scouts} == {"government", "industry-wide", "named-person", "worker"}
r = done["result"]
assert done["stage"] == "done" and done["deep"] and r["deep"]
assert r["counts"]["candidates"] == 8 and r["counts"]["shortlisted"] == 4 and r["counts"]["searches"] == 4
assert r["sources"][0]["name"].startswith("Board A (") and r["sources"][0]["decision"] == "shortlist"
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
# Our own live runs kept in the repo are saved runs too, newest first.
ours = [e for e in runs.examples() if e["key"].startswith("run-")]
assert {e["key"] for e in ours} >= {"run-44a4a7c8d7be", "run-f4fa55c3c476"}, ours
assert runs.example("run-44a4a7c8d7be")["deep"] and runs.example("run-44a4a7c8d7be")["saved"]
assert [e["finished"] for e in runs.examples()] == sorted((e["finished"] for e in runs.examples()), reverse=True)

assert extract_json('Here you go: ```json\n{"a": 1}\n```') == {"a": 1}
gaps.analyse = original
print(f"agents: {len(keys)} saved runs; US HVAC shortlist: {hvac['sources'][0]['name']}")
print("agents: all right")
