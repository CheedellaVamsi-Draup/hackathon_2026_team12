"""python -m tests.run_agents : Step 1's agent team with a made-up Claude, so no key and no cost."""
import re

from app.discover import gaps
from app.discover.agents import runs
from app.discover.agents.llm import Usage, extract_json
from app.discover.agents.pipeline import Run, to_result
from app.schemas import AgentResult, AgentRun

HVAC = "HVAC Service & Maintenance"

# The brief: who to look for, the gap (from the USA's stored file), where to search, and what we already know.
brief = gaps.brief("USA", HVAC)
assert brief["country"] == "United States of America" and brief["family"]["name"] == HVAC
assert brief["family"]["target_roles"] and brief["gap"]["estimated_workforce"] > 0 and brief["search"]["languages"]
assert brief["data_as_of"] == gaps.stored("United States of America")["as_of"], "the brief's gap comes from the stored file"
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


import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

REAL_STORE, runs.STORE = runs.STORE, Path(tempfile.mkdtemp())  # made-up runs never land in the real (committed) store
runs._saved.cache_clear()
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
# Stored for reuse: it is offered at once as the newest saved run for its country and family, with no AI call.
assert (runs.STORE / f"{done['id']}.json").exists()
mine = [e for e in runs.examples() if e["key"] == f"run-{done['id']}"]
assert mine and mine[0]["country"] == "United States of America" and mine[0]["family"] == HVAC
same_family = [e["key"] for e in runs.examples() if e["family"] == HVAC and e["country"] == "United States of America"]
assert same_family[0] == f"run-{done['id']}", "the newest run comes first, so the page opens it"
assert runs.example(f"run-{done['id']}")["sources"][0]["name"].startswith("Board A (")
runs.STORE = REAL_STORE
runs._saved.cache_clear()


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
print(f"agents: {len(keys)} saved runs; US HVAC shortlist: {hvac['sources'][0]['name']}")
print("agents: all right")

# Live counters: searches and pages count up as Claude starts them, before the call ends; the call's
# exact numbers replace them when it finishes. (A made-up stream, shaped like the SDK's events.)
from types import SimpleNamespace as NS  # noqa: E402

from app.discover.agents.llm import ClaudeClient  # noqa: E402


class LiveStream:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __iter__(self):
        names = ("web_search", "web_search", "web_fetch", "web_search", "web_fetch")
        return iter([NS(type="content_block_start", content_block=NS(type="server_tool_use", name=n)) for n in names])

    def get_final_message(self):
        u = NS(input_tokens=1000, output_tokens=200, cache_read_input_tokens=0, cache_creation_input_tokens=0,
               server_tool_use=NS(web_search_requests=3, web_fetch_requests=2))
        return NS(usage=u, stop_reason="end_turn", content=[NS(type="text", text='{"candidates": []}')])


live, ticks = ClaudeClient(client=NS(messages=NS(stream=lambda **kw: LiveStream()))), []
live.usage.on_change = lambda s: ticks.append((s["searches"], s["fetches"], s["calls"]))
live.run("scout", "system", "user", "claude-sonnet-5-5")
assert ticks[:5] == [(1, 0, 0), (2, 0, 0), (2, 1, 0), (3, 1, 0), (3, 2, 0)], ticks
assert ticks[-1] == (3, 2, 1) and live.usage.summary()["usd"] > 0
print("agents: live counters all right")

# No budget, and no failure at Claude's 1M-token limit: an agent keeps going while Claude pauses, and when
# the next request would be too big it answers from what it found. Every part's cost is counted.
from app.discover.agents import config as agent_config  # noqa: E402
from app.discover.agents.llm import approx_tokens, settle  # noqa: E402

assert all("max_uses" not in t for t in ClaudeClient.tools("scout")), "no search or page budget"


def usage(i):
    return NS(input_tokens=1000 * i, output_tokens=100, cache_read_input_tokens=0, cache_creation_input_tokens=0,
              server_tool_use=NS(web_search_requests=1, web_fetch_requests=1))


class Pausing:
    """Claude that pauses every turn, each time adding a page of `size` characters and a search left unanswered."""

    def __init__(self, size, too_long_after=None):
        self.size, self.too_long_after, self.streams, self.finished = size, too_long_after, 0, []

    def stream(self, **kw):
        self.streams += 1
        if self.too_long_after and self.streams > self.too_long_after:
            raise RuntimeError("APIStatusError: prompt is too long: 1524595 tokens > 1000000 maximum")
        n = self.streams
        content = [{"type": "server_tool_use", "id": f"s{n}", "name": "web_fetch", "input": {}},
                   {"type": "web_fetch_tool_result", "tool_use_id": f"s{n}", "content": {"url": f"https://x/{n}", "text": "p" * self.size}},
                   {"type": "server_tool_use", "id": f"open{n}", "name": "web_search", "input": {}}]  # paused before its result
        outer = self

        class S(LiveStream):
            def __iter__(self):
                return iter([])

            def get_final_message(self):
                return NS(usage=usage(outer.streams), stop_reason="pause_turn", content=content)
        return S()

    def create(self, **kw):
        self.finished.append(kw)
        return NS(usage=usage(1), stop_reason="end_turn", content=[NS(type="text", text='{"candidates": [], "notes": "stopped"}')])


old_finish = agent_config.FINISH_AT
agent_config.FINISH_AT = 50_000  # a small ceiling, so the test is quick
fake = Pausing(size=20_000)
agent = ClaudeClient(client=NS(messages=NS(stream=fake.stream, create=fake.create)))
assert agent.run("scout", "system", "user", "claude-sonnet-5-5") == {"candidates": [], "notes": "stopped"}
assert 2 < fake.streams < 12, f"it kept going ({fake.streams} turns) until the size neared the ceiling"
sent = fake.finished[0]
assert sent["tool_choice"] == {"type": "none"} and sent["messages"][-1]["role"] == "user", "it finishes with tools off"
assert all(b["type"] != "server_tool_use" or b["id"].startswith("s") for m in sent["messages"][1:-1] for b in m["content"]), \
    "a search paused before its result is dropped before the finishing question"
assert approx_tokens("system", sent["messages"][:-1]) < agent_config.FINISH_AT * 1.5
assert agent.usage.calls[-1]["searches"] == fake.streams + 1 and agent.usage.calls[-1]["usd"] > 0, "every part's cost is counted, the finish too"

# Claude still says "prompt is too long": finish from one step back instead of failing.
fake2 = Pausing(size=10, too_long_after=3)
agent2 = ClaudeClient(client=NS(messages=NS(stream=fake2.stream, create=fake2.create)))
agent2.run("scout", "system", "user", "claude-sonnet-5-5")
assert fake2.finished and len(fake2.finished[0]["messages"]) == 1 + 2 + 1, "finished from the last accepted size"

# A call that fails still counts what it used.
class Broken(Pausing):
    def create(self, **kw):
        raise RuntimeError("Claude is down")


fake3 = Broken(size=20_000)
agent3 = ClaudeClient(client=NS(messages=NS(stream=fake3.stream, create=fake3.create)))
try:
    agent3.run("scout", "system", "user", "claude-sonnet-5-5")
    raise SystemExit("BAD: a broken finish should fail")
except RuntimeError:
    pass
assert agent3.usage.calls and agent3.usage.calls[-1]["searches"] == fake3.streams, "the failed call's parts are still counted"
assert settle({"role": "user", "content": "x"}) == {"role": "user", "content": "x"}
agent_config.FINISH_AT = old_finish
print("agents: no budget, finishing near the limit, all right")

# Fallbacks: a reply cut off at its length cap is continued and read whole; a reply that isn't JSON gets a
# second chance from the agent itself (tools off); one failed agent can't sink the run.
from app.discover.agents.llm import JSON_NOTE, reply_json  # noqa: E402

assert reply_json([NS(content=[NS(type="text", text='{"a": ')]), NS(content=[NS(type="text", text='1}')])]) == {"a": 1}, \
    "a reply split across parts is read whole"


class Replies:
    """Claude whose turn ends with the given (stop_reason, text) parts in order; create() answers `second`."""

    def __init__(self, parts, second='{"candidates": [], "notes": "second chance"}'):
        self.parts, self.second, self.asked = list(parts), second, []

    def stream(self, **kw):
        stop, text = self.parts.pop(0)

        class S(LiveStream):
            def __iter__(self):
                return iter([])

            def get_final_message(self):
                return NS(usage=usage(1), stop_reason=stop, content=[NS(type="text", text=text)])
        return S()

    def create(self, **kw):
        self.asked.append(kw)
        return NS(usage=usage(1), stop_reason="end_turn", content=[NS(type="text", text=self.second)])


cut = Replies([("max_tokens", 'Here it is: {"candidates": [{"id": "c1"'), ("end_turn", '}], "notes": "done"}')])
got = ClaudeClient(client=NS(messages=NS(stream=cut.stream, create=cut.create))).run("scout", "s", "u", "claude-sonnet-5-5")
assert got == {"candidates": [{"id": "c1"}], "notes": "done"} and not cut.asked, "a cut-off reply is continued and joined"

prose = Replies([("end_turn", "I found several registers but ran out of room to write them up.")])
got = ClaudeClient(client=NS(messages=NS(stream=prose.stream, create=prose.create))).run("scout", "s", "u", "claude-sonnet-5-5")
assert got["notes"] == "second chance" and prose.asked[0]["messages"][-1]["content"] == JSON_NOTE, \
    "a reply that isn't JSON: the agent is asked again, with tools off"
assert prose.asked[0]["tool_choice"] == {"type": "none"}

hopeless = Replies([("end_turn", "no json here")], second="still not json")
try:
    ClaudeClient(client=NS(messages=NS(stream=hopeless.stream, create=hopeless.create))).run("scout", "s", "u", "claude-sonnet-5-5")
    raise SystemExit("BAD: a reply that never becomes JSON should fail that agent")
except ValueError as exc:
    assert "even after asking it again" in str(exc)
assert len(hopeless.asked) == 2, "second chance, then the text-only repair"


class OneScoutFails(FakeClaude):
    def run(self, role, system, user, model):
        if role == "scout" and '"angle_key": "gov"' in user:
            raise ValueError("The scout's reply was not valid JSON, even after asking it again")
        return super().run(role, system, user, model)


went_on = Run(brief, OneScoutFails(), angles=["gov", "industry", "local", "platforms"]).go()
assert went_on["briefs"][0]["counts"]["candidates"] == 6, "the other three scouts' candidates go on"
assert any("1 of 4 scouts" in p for p in went_on["problems"]), went_on["problems"]
shown = to_result(went_on["briefs"][0], went_on, saved=False)
assert shown["problems"] and AgentResult(**shown).problems == shown["problems"], "the page is told what went missing"


class AllScoutsFail(FakeClaude):
    def run(self, role, system, user, model):
        if role == "scout":
            raise ValueError("no answer")
        return super().run(role, system, user, model)


try:
    Run(brief, AllScoutsFail(), angles=["gov", "industry"]).go()
    raise SystemExit("BAD: with every scout failed there is nothing to go on")
except RuntimeError as exc:
    assert "Every scout failed" in str(exc)


class HarvesterFails(FakeClaude):
    def run(self, role, system, user, model):
        if role == "harvester":
            raise ValueError("no answer")
        return super().run(role, system, user, model)


no_check = Run(brief, HarvesterFails(), angles=["gov"]).go()
assert no_check["briefs"][0]["counts"]["shortlisted"] == 1 and any("harvester" in p for p in no_check["problems"])
print("agents: fallbacks all right")
