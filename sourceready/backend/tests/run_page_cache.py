"""python -m tests.run_page_cache : every slow answer is kept and given again, until asked for fresh.
Made-up checks, temporary folders: no internet, no AI, nothing written to the real caches."""
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from app import main, page_cache

page_cache.LOCAL, page_cache.SHARED = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
calls = {"check": 0, "recommend": 0, "map": 0}
PERSON = {"name": "Jane Roe", "title": "Licensed plumber", "company": "Roe Plumbing", "location": "Austin, TX"}


def fake_check(url):
    calls["check"] += 1
    return {"url": url, "kind": "page", "result": "easy", "needs_approval": False, "already_collected": False,
            "reason": f"check {calls['check']}", "who": "Plumbers", "people": [PERSON], "fields": [], "route": None,
            "alternatives": [], "similar_to": None, "read_by": "ai", "facts": [], "checks": [],
            "checked_at": datetime.now(timezone.utc)}


def fake_recommend(need, place):
    calls["recommend"] += 1
    return {"need": need, "place": place, "understood": f"answer {calls['recommend']}", "sources": []}


real_map = main._map


def counted_map(*args):
    calls["map"] += 1
    return real_map(*args)


main.check_source, main.recommend, main._map = fake_check, fake_recommend, counted_map
api = TestClient(main.app)
url = "https://example.org/plumbers"

# Collection check: the second ask is the kept answer, with when it was saved; fresh asks again.
first = api.post("/api/harvestability", json={"url": url}).json()
again = api.post("/api/harvestability", json={"url": url}).json()
assert calls["check"] == 1 and first["saved_at"] is None and again["saved_at"] and again["reason"] == "check 1"
assert again["people"] == [PERSON], "this machine keeps the full answer"
fresh = api.post("/api/harvestability", json={"url": url, "fresh": True}).json()
assert calls["check"] == 2 and fresh["reason"] == "check 2" and fresh["saved_at"] is None
assert api.post("/api/harvestability", json={"url": url}).json()["reason"] == "check 2", "a fresh answer replaces the kept one"

# Git gets the check without its example people; another machine (no local copy) still reuses it.
shared = [json.loads(p.read_text()) for p in (page_cache.SHARED / "harvest").glob("*.json")]
assert shared and all(s["value"]["people"] == [] for s in shared) and "Jane Roe" not in json.dumps(shared)
page_cache.LOCAL = Path(tempfile.mkdtemp())
elsewhere = api.post("/api/harvestability", json={"url": url}).json()
assert calls["check"] == 2 and elsewhere["reason"] == "check 2" and elsewhere["people"] == []

# Quick search: kept in git (sources only), same need and place in any case.
api.post("/api/recommend", json={"need": "Plumbers", "place": "Texas"})
assert api.post("/api/recommend", json={"need": "plumbers ", "place": "texas"}).json()["understood"] == "answer 1"
assert calls["recommend"] == 1 and list((page_cache.SHARED / "recommend").glob("*.json"))

# Column mapping: the same file is mapped once; a different file or Map again (fresh) maps again; never in git.
text = (Path(main.__file__).parent / "samples" / "tdlr_sample.csv").read_text()
one = api.post("/api/mapping?source_name=Texas", content=text.encode()).json()
two = api.post("/api/mapping?source_name=Texas", content=text.encode()).json()
assert calls["map"] == 1 and one["saved_at"] is None and two["saved_at"] and two["columns"] == one["columns"]
api.post("/api/mapping?source_name=Texas&fresh=true", content=text.encode())
api.post("/api/mapping?source_name=Texas", content=(text + "\n").encode() + b"x,y\n")
assert calls["map"] == 3
assert not (page_cache.SHARED / "mapping").exists(), "a mapping shows the file's values: never in git"
print(f"page cache: all right ({calls})")
