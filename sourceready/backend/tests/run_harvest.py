"""python -m tests.run_harvest : made-up sites, so no real site is contacted."""
import httpx
from app.harvest.check import check_source
from app.harvest import reader, sample
from app.harvest.reader import _only_real
from app.harvest.robots import blocking_rule

assert blocking_rule("User-agent: *\nDisallow: /*.csv", "/a/b.csv") == "/*.csv"
assert blocking_rule("User-agent: GPTBot\nDisallow: /", "/a") is None, "a rule for another bot is not ours"
assert blocking_rule("User-agent: a\nUser-agent: *\nDisallow: /x\nAllow: /x/open", "/x/open/1") is None
assert blocking_rule("User-agent: *\nDisallow: /p$", "/people") is None
assert blocking_rule("User-agent: *\nDisallow:", "/a") is None

LD = '<script type="application/ld+json">{"@type":"Person","name":"A","jobTitle":"B","worksFor":"C","address":"D"}</script>'
LONG = "<p>" + "Words about our people. " * 80 + "</p>"
LIST = LONG + "1,200 results" + "".join(f'<a href="/people/{i}">P{i}</a>' for i in range(6))
SITES = {
    "open": {"/": LIST, **{f"/people/{i}": LD + LONG for i in range(6)}},
    "login": {"/": '<form><input type="password"></form>'},
    "loginbox": {"/": LIST + '<input type="password"><script src="recaptcha.js"></script>', **{f"/people/{i}": LD + LONG for i in range(6)}},
    "cloudflare": {"/": "<title>Just a moment...</title><script>cf-challenge</script>"},
    "app": {"/": '<div id="root"></div><script src="a.js"></script>'},
    "search": {"/": LONG + "<label>City</label><label>Name</label><form></form>"},
    "nameonly": {"/": LIST, **{f"/people/{i}": "<b>Name</b>" + LONG for i in range(6)}},
    "norobots": {"/robots.txt": "User-agent: *\nDisallow: /", "/": LIST},
    "file": {"/f.csv": "full_name,job_title,company,city\nA,B,C,D\n"},
    "filerule": {"/robots.txt": "User-agent: *\nDisallow: /*.csv", "/f.csv": "full_name\nA\n"},
    "hidden": {"/robots.txt": "User-agent: *\nDisallow: /people/", "/": LIST},
}
asked = []

def serve(req: httpx.Request) -> httpx.Response:
    site, path = req.url.host.split(".")[0], req.url.path
    asked.append((site, req.method, path))
    if site == "down":
        raise httpx.ConnectTimeout("no answer")
    if site == "jump" and path == "/":
        return httpx.Response(302, headers={"location": "http://private.test/secret"})
    body = SITES.get(site, {}).get(path)
    if body is None:
        return httpx.Response(404, text="")
    return httpx.Response(200, text=body, headers={"content-type": "text/csv" if path.endswith("csv") else "text/html"})

EXPECT = {"http://open.test/": ("easy", False), "http://login.test/": ("blocked", False), "http://loginbox.test/": ("easy", False),
          "http://cloudflare.test/": ("blocked", False), "http://app.test/": ("medium", False), "http://search.test/": ("medium", False), "http://nameonly.test/": ("medium", False),
          "http://norobots.test/": ("blocked", False),
          "http://file.test/f.csv": ("easy", False), "http://filerule.test/f.csv": ("easy", True), "http://hidden.test/": ("blocked", False),
          "http://down.test/": ("unknown", False), "http://open.test/missing": ("unknown", False)}
client = httpx.Client(transport=httpx.MockTransport(serve))
bad = 0
for url, want in EXPECT.items():
    r = check_source(url, client, is_public=lambda h: h != "private.test", pause=0)
    ok = (r["result"], r["needs_approval"]) == want
    bad += not ok
    print("ok " if ok else "BAD", url, r["result"], "| needs approval" if r["needs_approval"] else "", "|", r["reason"])
assert ("norobots", "GET", "/") not in asked, "opened a page robots.txt forbids"
assert ("filerule", "GET", "/f.csv") not in asked, "downloaded a file robots.txt forbids"
for url in ("http://private.test/", "http://jump.test/", "ftp://x.test/"):
    try:
        check_source(url, client, is_public=lambda h: h != "private.test", pause=0); bad += 1; print("BAD", url, "was opened")
    except ValueError as exc:
        print("ok ", url, "refused |", exc)
def refuse(req: httpx.Request) -> httpx.Response:
    asked.append(("known", req.method, req.url.path))
    if req.url.path == "/robots.txt":
        return httpx.Response(200, text="User-agent: *\nDisallow: /citations?") if "scholar" in req.url.host else httpx.Response(404)
    return httpx.Response(403, text="no")

refusing = httpx.Client(transport=httpx.MockTransport(refuse))
for url, have in {"https://scholar.google.com/citations?user=x": True, "https://www.healthgrades.com/x": True, "https://www.doximity.com/directory": True,
                  "https://data.cms.gov/provider-data/dataset/mj5m-pzi6": True, "https://data.cms.gov/other": False,
                  "https://notdoximity.com/": False, "https://doximity.com.evil.test/": False}.items():
    r = check_source(url, refusing, is_public=lambda h: True, pause=0)
    ok = r["already_collected"] == have and r["result"] == ("easy" if have else "blocked") and not (have and any(c["status"] == "fail" for c in r["checks"]))
    bad += not ok
    print("ok " if ok else "BAD", url, r["result"], "| already collected" if have else "")
assert ("known", "GET", "/citations") not in asked, "opened a page robots.txt forbids"

# The AI's answer: what is not on the page is dropped.
def answer(**extra):
    return {"page_type": "people_list", "who": "Made-up people", "total": None, "people": [], "fields": {}, "data_is_people": False,
            "list_url": None, "file_url": None, "alternatives": [], "similar_to": "none"} | extra

person = lambda name, title="": {"name": name, "title": title, "company": "", "location": ""}
got = _only_real(answer(people=[person("Ana Roy", "Chef"), person("Not There")], total=1200, list_url="http://x.test/no",
                        fields=[{"field": "name", "example": "Ana Roy"}, {"field": "skills", "example": "Juggling"}]),
                 [("u", "Ana Roy, Baker. 1,200 people")], [("a", "http://x.test/yes")], [])
assert got["people"] == [person("Ana Roy")] and got["fields"] == {"name": "Ana Roy"} and got["total"] == 1200 and got["list_url"] is None, got
got = _only_real(answer(people=[person("Ana Roy")], total=99), [], [], [{"first_name": "Roy", "last_name": "Ana"}])
assert got["people"] and got["total"] is None, got

# A fake AI and a fake browser, to check what the rules do with their answers.
FOUND = []
reader.pick_search = lambda url, who, boxes: None
class FakeBrowser:
    def __init__(self, rows): self.rows = rows
    def open(self, url, search=None, may_open=None):
        if search:
            FOUND.append(search(["Email for news", "Last name"]))
            return {"url": url + "results", "status": 200, "html": "<p>" + "Smith, Chef. " * 100, "seconds": 1, "calls": []} if FOUND[-1] else None
        return {"url": url, "status": 200, "html": "<p>" + "People. " * 300, "seconds": 1, "calls": [("http://app.test/api/list?page=1", {"total": 900, "items": self.rows})]}

def check(url, ai, rows=None):
    return check_source(url, client, is_public=lambda h: h != "private.test", pause=0, read=lambda *a: answer(**ai), browser=FakeBrowser(rows) if rows else None)

rows = [{"full_name": "A B", "job_title": "C", "city": "D"}] * 30
alt = lambda url: {"name": "Official", "url": url, "kind": "official_file", "why": "w"}
for label, r, want in [
    ("data behind the page", check("http://app.test/", {"data_is_people": True}, rows), ("easy", "Read the data behind the page")),
    ("data that is not people", check("http://app.test/", {"page_type": "people_search"}, rows), ("medium", "Harvest by searching")),
    ("not a people page", check("http://search.test/", {"page_type": "not_about_people"}), ("wrong_page", "Find the right page first")),
    ("blocked, with another way", check("http://norobots.test/", {"alternatives": [alt("http://open.test/"), alt("http://open.test/gone"), alt("http://private.test/")]}), ("blocked", "Don't harvest it. Use another way in.")),
]:
    ok = (r["result"], r["route"]["title"]) == want
    bad += not ok
    print("ok " if ok else "BAD", label, r["result"], "|", r["route"]["title"])
assert [(a["url"], a["opens"]) for a in r["alternatives"]] == [("http://open.test/", True), ("http://private.test/", False)], r["alternatives"]
# People show only after a search: one search is made, and its page gives the fields. Two pages are never searched twice.
reader.pick_search = lambda url, who, boxes: (1, "Smith")
asks = iter([answer(page_type="home_page"), answer(people=[person("Smith", "Chef")], fields={"name": "Smith", "job_title": "Chef"}, total=7)])
FOUND.clear()
r = check_source("http://app.test/", client, is_public=lambda h: True, pause=0, read=lambda *a: next(asks), browser=FakeBrowser([]))
assert FOUND == [(1, "Smith")] and "We made one search" in r["reason"] and r["result"] == "medium", r
assert {f["label"] for f in r["fields"]} == {"Name", "Current job title"} and not r["facts"], r
got = sample.take("http://app.test/", read_pages=lambda pages: "full_name,job_title\nSmith,Chef\n")
assert sample.sample_columns(got["csv"]) == [{"name": "full_name", "example": "Smith"}, {"name": "job_title", "example": "Chef"}], got
# Menus can fill the top of a page. Reading starts where the people do.
SITES["menus"] = {"/": "<p>" + "Filter by court. " * 2000 + "</p>" + "".join(f'<a href="/people/{i}">Ana Roy{i}</a>' for i in range(6))}
check("http://menus.test/", {"people": [person("Ana Roy0")]})
assert 0 < sample.KEPT["http://menus.test/"]["pages"][0][1].find("Ana Roy0") < 1000
# The sample reads several people's own pages, without the menu they share, and not the short list.
check("http://open.test/", {"people": [person("P0"), person("P1")]})
given = []
sample.take("http://open.test/", client=client, is_public=lambda h: True, pause=0, read_pages=lambda pages: given.append(pages) or "full_name,school\nA,B\nC,D\n")
assert len(given) == 1 and len(given[0]) == 6 and all("/people/" in u for u, _ in given[0]), given
# A big zip is read in parts: the biggest table inside, without empty and repeated columns, phones or the rest of the file.
import io, random, zipfile  # noqa: E401, E402
from app.harvest import packed  # noqa: E402

wide = ["id", "last name", "phone"] + [f"code_{i}" for i in range(1, 80)] + ["empty"]
table = ",".join(wide) + "\n" + "".join(",".join([str(i), f"Roy{i}", "555"] + [str(random.random())] * 79 + [""]) + "\n" for i in range(9000))
xml = "<all><people>" + "".join(f'<p><info last="Roy{i}"/><job at="Acme"/><job at="Beta"/></p>' for i in range(50)) + "</people></all>"
for name, inside, want in [("a.csv", table, ["id", "last name", "code_1"]), ("a.xml", xml, ["info_last", "job_at"])]:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("readme.txt", "hello"), z.writestr(name, inside)
    raw = out.getvalue()
    def parts(request, raw=raw):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if "range" not in request.headers:
            return httpx.Response(200)
        a, b = map(int, request.headers["range"][6:].split("-"))
        return httpx.Response(206, content=raw[a:b + 1], headers={"content-range": f"bytes {a}-{b}/{len(raw)}"})
    sample.keep("http://zip.test/a.zip", {"file": "http://zip.test/a.zip"})
    got = sample.take("http://zip.test/a.zip", client=httpx.Client(transport=httpx.MockTransport(parts)), is_public=lambda h: True, pause=0)
    assert [c["name"] for c in sample.sample_columns(got["csv"])] == want, got["csv"][:300]
assert got["rows"] == 50 and "Acme; Beta" in got["csv"], got
# A PDF is not a file we can load.
r = check("http://open.test/", {"people": [person("A")], "file_url": "http://open.test/roster.pdf"})
assert r["route"]["title"] != "Download the file", r["route"]
print("all right" if not bad else f"{bad} wrong")
raise SystemExit(bool(bad))
