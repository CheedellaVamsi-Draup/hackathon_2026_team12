"""python -m tests.run_harvest : made-up sites, so no real site is contacted."""
import httpx
from app.harvest.check import check_source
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
print("all right" if not bad else f"{bad} wrong")
raise SystemExit(bool(bad))
