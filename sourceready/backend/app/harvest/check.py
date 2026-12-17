"""Can we collect this source, how, and how much work is it? Opens at most a few pages, slowly.

Rules decide. Chrome opens pages that are built by scripts, and Claude reads the pages to say who
is listed and which fields are there (see browser.py and reader.py). Both are optional.

It never logs in, solves a CAPTCHA or gets around a block. When robots.txt says no, it
stops; for a file it asks the server only for the file's details, not its contents.
"""

import ipaddress
import json
import re
import socket
import time
from collections import Counter
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import urljoin, urlsplit

import httpx

from ..mapping.engine import load_targets
from . import open_data, known, reader, robots
from .browser import Browser
from .packed import is_packed
from .sample import keep

USER_AGENT = "SourceReadyBot/0.1"
TIMEOUT = 15
MAX_BYTES = 3_000_000
PAUSE = 1.0  # seconds between requests, also counted in the effort
SAMPLE_PAGES = 3
FILE_TYPES = ("csv", "tsv", "xlsx", "xls", "json", "jsonl", "xml", "zip", "gz", "parquet")
DOCUMENT = re.compile(r"\.(pdf|docx?|pptx?|html?|png|jpe?g)(\?|#|$)", re.I)
FILE_LINK = re.compile(r"\.(csv|tsv|xlsx?|jsonl?|parquet)(\?|$)|\.(csv|xlsx?)\.(zip|gz)(\?|$)", re.I)
PERSON_PATH = re.compile(r"(people|person|profile|provider|doctor|physician|member|staff|faculty|expert|attorney|lawyer|solicitor|barrister|partner|professional|researcher|scholar|speaker|author|agent|team|bio)", re.I)
CHALLENGE = re.compile(r"just a moment\.\.\.|cf-challenge|challenge-platform|attention required! \| cloudflare|px-captcha|verify you are (a )?human", re.I)
LOGIN_PATH = re.compile(r"/(log-?in|sign-?in|auth|sso|authwall)(/|\?|$|\.)", re.I)
BLOCK_STATUS = {401: "It asks for a login", 403: "It refuses bots", 429: "It says we are asking too often", 999: "It refuses bots"}


class Unreachable(Exception):
    """The site could not be opened. That may be our network, so it is never called blocked."""


def _is_public(host: str) -> bool:
    """Keeps a pasted link from reaching this computer or the office network."""
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except (OSError, UnicodeError) as exc:
        raise Unreachable(f"{host} could not be found.") from exc
    return all(ipaddress.ip_address(a.split("%")[0]).is_global for a in addresses)


class Page:
    def __init__(self, url: str, status: int, headers: httpx.Headers, body: bytes, seconds: float):
        self.url, self.status, self.headers, self.seconds = url, status, headers, seconds
        self.html = body.decode("utf-8", errors="replace")

    @property
    def text(self) -> str:
        plain = re.sub(r"(?is)<(script|style|noscript|svg|head)\b.*?</\1>", " ", self.html)
        return re.sub(r"\s+", " ", unescape(re.sub(r"(?s)<[^>]+>", " ", plain))).strip()


class Site:
    """Fetches pages of one check: public addresses only, robots.txt first, with a pause."""

    def __init__(self, client: httpx.Client, is_public=_is_public, pause: float = PAUSE):
        self.client, self.is_public, self.pause = client, is_public, pause
        self.rules: dict[str, str] = {}
        self.hidden: set[str] = set()  # sites that refused to show their robots.txt
        self.last = 0.0
        self.max_bytes = MAX_BYTES
        self.max_seconds = 120  # some sites send a big file very slowly

    def _request(self, method: str, url: str) -> Page:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("Enter a full link that starts with http:// or https://.")
        if not self.is_public(parts.hostname):
            raise ValueError("This link points to a private address. Only public sites can be checked.")
        time.sleep(max(0.0, self.pause - (time.monotonic() - self.last)))
        start = time.monotonic()
        try:
            with self.client.stream(method, url) as res:
                body = bytearray()
                for chunk in res.iter_bytes():
                    body += chunk
                    if len(body) >= self.max_bytes:
                        break
                    if time.monotonic() - start > self.max_seconds:
                        raise Unreachable(f"{parts.hostname} sends this too slowly.")
                return Page(url, res.status_code, res.headers, bytes(body[:self.max_bytes]), time.monotonic() - start)
        except httpx.HTTPError as exc:
            raise Unreachable(f"{parts.hostname} did not answer ({type(exc).__name__}).") from exc
        finally:
            self.last = time.monotonic()

    def part(self, url: str, start: int, end: int) -> tuple[bytes, int]:
        """Only these bytes of a file, and the file's full size. The address must be the final one, already allowed."""
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not self.is_public(parts.hostname or ""):
            raise ValueError("This link points to a private address. Only public sites can be checked.")
        try:
            with self.client.stream("GET", url, headers={"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"}) as res:
                size = re.search(r"/(\d+)$", res.headers.get("content-range", ""))
                if res.status_code != 206 or not size:
                    raise Unreachable("This server can't give a part of the file.")
                body = bytearray()
                for chunk in res.iter_bytes():
                    body += chunk
                    if len(body) > end - start:
                        break
                return bytes(body[: end - start + 1]), int(size[1])
        except httpx.HTTPError as exc:
            raise Unreachable(f"{parts.hostname} did not answer ({type(exc).__name__}).") from exc

    def robots_text(self, url: str) -> str:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self.rules:
            page = self._request("GET", origin + "/robots.txt")
            for _ in range(3):
                if page.status in (301, 302, 307, 308) and page.headers.get("location"):
                    page = self._request("GET", urljoin(page.url, page.headers["location"]))
            if page.status >= 500:
                raise Unreachable(f"{parts.hostname} could not show its robots.txt (status {page.status}).")
            if page.status in BLOCK_STATUS:
                self.hidden.add(origin)
            self.rules[origin] = page.html if page.status == 200 and "<html" not in page.html[:500].lower() else ""
        return self.rules[origin]

    def render(self, browser: Browser | None, url: str, search=None) -> tuple["Page", list] | None:
        """The page as a real browser shows it, with the data it loaded on the way."""
        if not browser or self.blocked_by(url):
            return None
        time.sleep(max(0.0, self.pause - (time.monotonic() - self.last)))
        seen = browser.open(url, search, lambda u: not self.blocked_by(u)) if search else browser.open(url)
        self.last = time.monotonic()
        if not seen or not self.is_public(urlsplit(seen["url"]).hostname or "") or self.blocked_by(seen["url"]):
            return None
        return Page(seen["url"], seen["status"], httpx.Headers(), seen["html"].encode(), seen["seconds"]), seen["calls"]

    def blocked_by(self, url: str) -> str | None:
        parts = urlsplit(url)
        return robots.blocking_rule(self.robots_text(url), (parts.path or "/") + (f"?{parts.query}" if parts.query else ""))

    def open(self, url: str, method: str = "GET", ignore_rule: bool = False) -> Page:
        """Follows redirects, checking robots.txt again at every new address."""
        for _ in range(6):
            page = self._request(method, url)
            if page.status not in (301, 302, 303, 307, 308) or not page.headers.get("location"):
                return page
            url = urljoin(url, page.headers["location"])
            if not ignore_rule and self.blocked_by(url):
                raise PermissionError(url)
        raise Unreachable("The link keeps redirecting.")


CHECKS = ["File or API", "Allowed by robots.txt", "Opens without login", "Needs a browser", "Our key fields", "Kept up to date"]


class Report:
    def __init__(self, url: str):
        self.url = url
        self.checks = {name: {"name": name, "status": "not_checked", "detail": "Not checked"} for name in CHECKS}
        self.facts: list[dict] = []
        self.ai: dict | None = None
        self.fields: list[dict] = []
        self.route: dict | None = None
        self.alternatives: list[dict] = []

    def set(self, name: str, status: str, detail: str):
        self.checks[name] = {"name": name, "status": status, "detail": detail}

    def fact(self, label: str, value: str):
        self.facts.append({"label": label, "value": value})

    def done(self, result: str, reason: str, needs_approval: bool = False, kind: str = "page") -> dict:
        return {"url": self.url, "kind": kind, "result": result, "needs_approval": needs_approval, "reason": reason,
                "who": (self.ai or {}).get("who") or None, "people": (self.ai or {}).get("people", []), "fields": self.fields,
                "route": self.route, "alternatives": self.alternatives,
                "similar_to": None if (self.ai or {}).get("similar_to", "none") == "none" else self.ai["similar_to"],
                "read_by": "ai" if self.ai else "rules",
                "facts": self.facts, "checks": list(self.checks.values()),
                "checked_at": datetime.now(timezone.utc).isoformat()}


def _updated(value: str | None) -> datetime | None:
    try:
        day = parsedate_to_datetime(value) if value else None
    except (TypeError, ValueError):
        return None
    return day.replace(tzinfo=timezone.utc) if day and day.tzinfo is None else day


def _size(n: int) -> str:
    return f"{n / 1e6:,.0f} MB" if n >= 1e6 else f"{max(n / 1e3, 1):,.0f} KB"


def _duration(seconds: float) -> str:
    if seconds < 3600:
        return f"About {max(round(seconds / 60), 1)} min"
    hours = seconds / 3600
    return f"About {hours:,.0f} hours" if hours < 72 else f"About {hours / 24:,.0f} days"


def _fields(labels: list[str]) -> tuple[list[str], list[str]]:
    """Which of our key fields these column names or page labels cover."""
    keys = [re.sub(r"[^a-z0-9]+", "_", re.sub(r"([a-z])([A-Z])", r"\1_\2", x).lower()).strip("_") for x in labels]
    found, missing = [], []
    for t in (t for t in load_targets("profile")["targets"] if t.get("core")):
        hit = any(re.search(t["names"], k) and not (t.get("not_names") and re.search(t["not_names"], k)) for k in keys)
        (found if hit else missing).append(t["label"])
    return found, missing


def _set_fields(report: Report, labels: list[str]) -> list[str]:
    found, missing = _fields(labels)
    if not found:
        report.set("Our key fields", "warn", "None recognised. Look at a page to be sure.")
    elif missing:
        report.set("Our key fields", "warn", f"Found: {', '.join(found)}. Not seen: {', '.join(missing)}.")
    else:
        report.set("Our key fields", "pass", f"Found: {', '.join(found)}.")
    return found


def _page_labels(page: Page) -> list[str]:
    """Labels a page gives its values: structured Person data, table headers, field names."""
    labels: list[str] = []

    def walk(node):
        if isinstance(node, list):
            for x in node:
                walk(x)
        elif isinstance(node, dict):
            if "Person" in str(node.get("@type", "")):
                names = {"name": "name", "jobTitle": "job title", "worksFor": "company", "affiliation": "company",
                         "address": "location", "workLocation": "location", "homeLocation": "location"}
                labels.extend(v for k, v in names.items() if node.get(k))
            for x in node.values():
                walk(x)

    for block in re.findall(r'(?is)<script[^>]*application/ld\+json[^>]*>(.*?)</script>', page.html):
        try:
            walk(json.loads(block))
        except ValueError:
            continue
    for tag in re.findall(r"(?is)<(?:th|dt|label|strong|b)\b[^>]*>(.*?)</(?:th|dt|label|strong|b)>", page.html):
        label = unescape(re.sub(r"<[^>]+>", "", tag)).strip(" :\n\t")
        if 0 < len(label) < 30:
            labels.append(label)
    labels += re.findall(r'itemprop=["\']([\w]+)["\']', page.html)
    return labels


def _people_links(page: Page) -> list[str]:
    """Links on the page that look like one page per person: many that share a folder."""
    host = urlsplit(page.url).netloc
    links = {urljoin(page.url, unescape(h)).split("#")[0] for h in re.findall(r'(?i)<a\b[^>]*\bhref=["\']([^"\']+)', page.html)}
    same = sorted(u for u in links if urlsplit(u).netloc == host and u != page.url and not FILE_LINK.search(u))
    folders = Counter(urlsplit(u).path.rstrip("/").rsplit("/", 1)[0] for u in same)
    ranked = [f for f, n in folders.most_common() if n >= 3 and PERSON_PATH.search(f)]
    if not ranked:
        return []
    return [u for u in same if urlsplit(u).path.rstrip("/").rsplit("/", 1)[0] == ranked[0]]


def _wall(page: Page) -> str | None:
    """Why this page is not open to us, or None."""
    if page.status in BLOCK_STATUS:
        return f"{BLOCK_STATUS[page.status]} (status {page.status})."
    short = len(page.text) < 1500
    if short and CHALLENGE.search(page.html):
        return "It shows a bot check instead of the page."
    if LOGIN_PATH.search(urlsplit(page.url).path) or (short and re.search(r'type=["\']?password', page.html, re.I)):
        return "It shows a login page."
    return None


def _needs_browser(page: Page) -> bool:
    scripts = len(re.findall(r"(?i)<script\b", page.html))
    return len(page.text) < 500 and scripts >= 1


def _page_count(site: Site, page: Page, people: list[str]) -> int | None:
    """From "of 12,000 results" on the page, else from the sitemap's person pages."""
    stated = re.search(r"\bof\s+(?:about\s+)?([\d,]{2,})\s+(?:results|people|members|profiles|records|providers|doctors|lawyers|attorneys|entries)|"
                       r"\b([\d,]{2,})\s+(?:results|people|members|profiles|providers|doctors|lawyers|attorneys)\b", page.text, re.I)
    if stated:
        return int((stated[1] or stated[2]).replace(",", "") or 0) or None
    if not people:
        return None
    folder = urlsplit(people[0]).path.rstrip("/").rsplit("/", 1)[0] + "/"
    for address in robots.sitemaps(site.robots_text(page.url))[:2]:
        try:
            if site.blocked_by(address):
                continue
            count = sum(urlsplit(u).path.startswith(folder) for u in re.findall(r"<loc>\s*([^<\s]+)", site.open(address).html))
        except (Unreachable, PermissionError, ValueError):
            continue
        if count > len(people):
            return count
    return None


def _check_file(site: Site, report: Report, url: str, rule: str | None, head: Page, rows: int | None = None) -> dict:
    report.route = report.route or FILE_ROUTE
    length = head.headers.get("content-length", "")
    size = int(length) if length.isdigit() else 0
    extension = next((e for e in FILE_TYPES if urlsplit(url).path.lower().endswith("." + e)), "data")
    report.set("File or API", "pass", f"Direct {extension.upper()} download.")
    report.set("Needs a browser", "pass", "No, it is a file.")
    wall = _wall(head)
    if wall:
        report.set("Opens without login", "fail", wall)
        return report.done("blocked", f"The file is not open to us. {wall}", kind="file")
    if head.status >= 400:
        return report.done("unknown", f"The file could not be opened (status {head.status}). Check the link.", kind="file")
    report.set("Opens without login", "pass", f"Yes, status {head.status}.")
    keep(report.url, {"file": url})
    if rows:
        report.fact("Rows", f"{rows:,}")
    else:
        report.fact("Size", _size(size) if size else "Not given")
    report.fact("Effort", "One download")
    day = _updated(head.headers.get("last-modified"))
    if day:
        age = (datetime.now(timezone.utc) - day).days
        report.set("Kept up to date", "pass" if age <= 92 else "warn", f"Last updated {day.day} {day:%b %Y}.")
        report.fact("Updated", f"{day.day} {day:%b %Y}")
    else:
        report.set("Kept up to date", "not_checked", "The site gives no date.")
    if rule:
        report.set("Our key fields", "not_checked", "Not read, because bots may not fetch this file.")
        return report.done("easy", "One file holds the data, so no harvesting is needed. The site asks bots not to fetch it, "
                           "so a person must approve it first.", needs_approval=True, kind="file")
    if extension in ("csv", "tsv"):
        # Reading stops at MAX_BYTES, so a large file is never downloaded in full.
        header = site.open(url).html.lstrip("﻿").split("\n", 1)[0]
        found = _set_fields(report, [h.strip('" \r') for h in re.split(r'[,\t|;](?=(?:[^"]*"[^"]*")*[^"]*$)', header)])
        report.fields = [{"label": f, "example": None} for f in found]
    else:
        report.set("Our key fields", "not_checked", "Continue to column mapping to check.")
    return report.done("easy", "One file holds the data, so no harvesting is needed.", kind="file")


FILE_ROUTE = {"title": "Download the file", "owner": "Big data team",
              "steps": ["Download the file on a schedule. No harvesting is needed.",
                        "Continue to column mapping to see where each column goes."]}
PERMISSION_ROUTE = {"title": "Don't harvest it. Use another way in.", "owner": "Product manager",
                    "steps": ["Look at the other ways to get this data below.",
                              "If none fits, ask the site for written permission or a data licence."]}


def check_source(url: str, client: httpx.Client | None = None, is_public=_is_public, pause: float = PAUSE, read=None, browser=None) -> dict:
    """Give a client to test on made-up sites. The AI and the browser are then off unless given too."""
    url = url.strip()
    own = client is None
    if own:
        client = httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
        read, browser = read or reader.read, browser or Browser(USER_AGENT, is_public)
    report, site = Report(url), Site(client, is_public, pause)
    keep(url, {})  # checked, even if there is nothing to sample
    try:
        return known.apply(_check(site, report, url, read, browser), url)
    finally:
        if own:
            client.close()
            browser.close()


def _check(site: Site, report: Report, url: str, read, browser) -> dict:
    try:
        result = _run(site, report, url, read, browser)
    except Unreachable as exc:
        return report.done("unknown", f"{exc} This may be our network, so try again before deciding.")
    except httpx.InvalidURL as exc:
        raise ValueError("This link is not valid. Copy it again from the browser.") from exc
    except PermissionError:
        report.set("Allowed by robots.txt", "fail", "The link leads to a page that bots may not open.")
        result = report.done("blocked", "The link leads to a page the site does not allow bots to open.")
    if result["result"] != "blocked" or known.find(url):
        return result
    # A no is not the end: say what else gives the same people.
    if read and not report.ai:
        report.ai = read(url, result["reason"], [], [], [])
    _check_alternatives(site, report)
    report.route = PERMISSION_ROUTE if report.alternatives else {
        "title": "Don't harvest it. Ask for access.", "owner": "Product manager",
        "steps": ["Ask the site for written permission or a data licence.", "Or look for a vendor that sells this data."]}
    return report.done("blocked", result["reason"], kind=result["kind"])


def _check_alternatives(site: Site, report: Report):
    """Open each suggested link once. Drop dead ones, and say which ones we could not confirm."""
    for a in (report.ai or {}).get("alternatives", []):
        opens = False
        try:
            if not site.blocked_by(a["url"]):
                status = site.open(a["url"]).status
                if status in (404, 410):
                    continue
                opens = status == 200
        except (Unreachable, PermissionError, ValueError, httpx.InvalidURL):
            pass
        report.alternatives.append(a | {"opens": opens, "already_collected": known.find(a["url"]) is not None})


def _people_data(calls: list) -> dict | None:
    """The list of people among the data a page loaded, with how many there are."""
    best, totals = None, []

    def walk(address, node, depth=0):
        nonlocal best
        if depth > 6:
            return
        if isinstance(node, dict):
            for key, value in node.items():
                if re.fullmatch(r"(?i)(total|count|num_?found|total_?(count|results|hits|records))", str(key)) and type(value) is int:
                    totals.append((urlsplit(address).path, value))
                walk(address, value, depth + 1)
        elif isinstance(node, list):
            rows = [x for x in node if isinstance(x, dict)]
            if len(rows) >= 2:
                keys = {k for row in rows[:5] for k in row} | {k for row in rows[:5] for v in row.values() if isinstance(v, dict) for k in v}
                found, _ = _fields(sorted(map(str, keys)))
                if "Name" in found and len(found) >= 2 and (not best or len(found) > len(best["found"])):
                    best = {"url": address, "rows": rows, "found": found}
            for x in rows[:3]:
                walk(address, x, depth + 1)

    for address, data in calls:
        walk(address, data)
    if best:
        same = [n for path, n in totals if path == urlsplit(best["url"]).path and n >= len(best["rows"])]
        best["total"] = max(same, default=None)
    return best


def _links(page: Page) -> list[tuple[str, str]]:
    """(label, address) of the page's links to its own site and to files."""
    home = ".".join((urlsplit(page.url).hostname or "").split(".")[-2:])
    out = {}
    for href, label in re.findall(r'(?is)<a\b[^>]*\bhref=["\']([^"\']+)["\'][^>]*>(.*?)</a>', page.html):
        address = urljoin(page.url, unescape(href)).split("#")[0]
        if (urlsplit(address).hostname or "").endswith(home) and address != page.url:
            out.setdefault(address, re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", label))).strip())
    return [(label, address) for address, label in out.items()]


def _people_text(page: Page, people: list[str], links: list[tuple[str, str]]) -> str:
    """The page's text from where its people start, because long menus and filters can come first."""
    text, wanted = page.text, set(people)
    if len(text) < 8000:
        return text
    labels = Counter(label for label, u in links if u in wanted)
    names = [label for label, n in labels.items() if n == 1 and " " in label and len(label) < 60]  # not "Learn more"
    starts = [at for at in (text.rfind(n) for n in names) if at >= 0]
    start = min(starts, default=0) - 300
    return text if start < 2000 else text[:300] + " ... " + text[start:]


def _run(site: Site, report: Report, url: str, read, browser) -> dict:
    rule = site.blocked_by(url)
    looks_like_file = any(urlsplit(url).path.lower().endswith("." + e) for e in FILE_TYPES)
    if rule and (rule in ("/", "/*") or not looks_like_file):
        report.set("Allowed by robots.txt", "fail", f'The rule "Disallow: {rule}" covers this link.')
        for name in CHECKS:
            if report.checks[name]["status"] == "not_checked":
                report.set(name, "not_checked", "Not checked, because bots are not allowed.")
        return report.done("blocked", "The site asks bots not to open this page, so we stopped.")
    if rule:
        report.set("Allowed by robots.txt", "warn", f'The rule "Disallow: {rule}" covers this file.')
    else:
        text = site.robots_text(url)
        if f"{urlsplit(url).scheme}://{urlsplit(url).netloc}" in site.hidden:
            report.set("Allowed by robots.txt", "warn", "The site refused to show its robots.txt.")
        else:
            report.set("Allowed by robots.txt", "pass", "No rule blocks this link." if text else "The site has no robots.txt.")
    portal = None if rule else open_data.socrata_file(site, url)
    if portal:
        address, first, rows = portal
        report.route = FILE_ROUTE | {"link": address}
        return _check_file(site, report, address, None, first, rows)
    if looks_like_file:
        return _check_file(site, report, url, rule, site.open(url, "HEAD", ignore_rule=bool(rule)))

    page = site.open(url)
    kind = page.headers.get("content-type", "").lower()
    if page.status == 200 and kind and not re.search(r"html|text/plain", kind):
        return _check_file(site, report, page.url, None, page)
    wall = _wall(page)
    if wall:
        report.set("Opens without login", "fail", wall)
        return report.done("blocked", f"The page is not open to us. {wall} We do not try to get around it.")
    if page.status >= 400:
        return report.done("unknown", f"The page could not be opened (status {page.status}). Check the link.")

    seen = _look(site, report, page, read, browser)
    better = (report.ai or {}).get("list_url")
    if better and not seen["data"] and report.ai["page_type"] != "people_list" and not site.blocked_by(better):
        # A home page was given. Follow the link that leads to the list of people, once.
        try:
            page = site.open(better)
            if page.status == 200 and not _wall(page):
                first, report.ai = report.ai, None
                seen = _look(site, report, page, read, browser)
                report.ai = report.ai or first
                report.fact("List found at", page.url)
        except (Unreachable, PermissionError):
            pass
    if (browser and report.ai and report.ai["page_type"] not in ("not_about_people", "person_page") and not seen["data"]
            and len(report.ai["people"]) < 2 and not seen["people"]):  # one person is often just a highlight
        # People show only after a search, so make one, to see which fields there are.
        words = []

        def choose(boxes):
            picked = reader.pick_search(seen["page"].url, report.ai["who"], boxes)
            words.extend([picked[1]] if picked else [])
            return picked
        shown = site.render(browser, seen["page"].url, choose)
        if shown and words and shown[0].status == 200 and not _wall(shown[0]):
            first = report.ai
            found = _look(site, report, shown[0], read, browser, shown[1])
            if report.ai and (len(report.ai["people"]) > len(first["people"]) or found["data"]):
                report.ai["alternatives"] = first["alternatives"] or report.ai["alternatives"]
                report.ai["similar_to"], report.ai["who"] = first["similar_to"], first["who"]
                report.ai["total"] = None  # it counts one search, not the source
                seen = found | {"searched": True}
            else:
                report.ai = first
    return _decide(site, report, seen)


def _person_pages(site: Site, browser, links: list[str]) -> tuple[list[Page], str | None, bool]:
    """The pages about each person, why one was refused, and whether they needed a browser."""
    pages, refused, by_browser = [], None, False
    for link in links:
        if site.blocked_by(link):
            refused = "bots may not open the person pages"
            continue
        try:
            sample = site.open(link)
        except (Unreachable, PermissionError):
            continue
        refused = _wall(sample) or refused
        if sample.status == 200 and not _wall(sample):
            if _needs_browser(sample):
                by_browser = True
                shown = site.render(browser, sample.url)
                sample = shown[0] if shown and not _wall(shown[0]) else sample
            pages.append(sample)
    return pages, refused, by_browser


def _look(site: Site, report: Report, page: Page, read, browser, results: list | None = None) -> dict:
    """Open the page and up to two people on it, in a browser when needed, and have the AI read them."""
    calls, scripted = results or [], results is not None or _needs_browser(page)
    people = _people_links(page)
    if results is None and (scripted or not people):
        shown = site.render(browser, page.url)
        if shown and not _wall(shown[0]) and len(shown[0].text) >= len(page.text):
            before, (page, calls) = len(page.text), shown
            people = _people_links(page)
            scripted = scripted or len(page.text) > 2 * before + 500
    data = _people_data(calls)
    opened, refused, by_browser = _person_pages(site, browser, people[: SAMPLE_PAGES - 1])
    pages, scripted = [page, *opened], scripted or by_browser
    links = _links(page)
    texts = [(page.url, _people_text(page, people, links)), *((p.url, p.text) for p in pages[1:])]
    if read:
        report.ai = None
        report.ai = read(page.url, None, texts, links, data["rows"][:3] if data else [])
    if report.ai and not report.ai["data_is_people"]:
        data = None  # a list of states or job types, not people
    return {"page": page, "pages": pages, "people": people, "refused": refused, "data": data, "scripted": scripted, "links": links, "texts": texts, "searched": False}


def _decide(site: Site, report: Report, seen: dict) -> dict:
    page, pages, people, data, scripted = seen["page"], seen["pages"], seen["people"], seen["data"], seen["scripted"]
    ai = report.ai or {}
    on_page = ai.get("people", [])
    files = [u for _, u in seen["links"] if FILE_LINK.search(u)]
    if DOCUMENT.search(ai.get("file_url") or ""):
        ai["file_url"] = None  # a PDF or a Word file is not a table
    file_url = ai.get("file_url") or (files[0] if files else None)
    file_url = open_data.french_file(file_url or "") or file_url

    if data:
        report.set("File or API", "pass", f"The page loads its people from {data['url'].split('?')[0]}")
    elif file_url:
        report.set("File or API", "pass", f"The page links to a file: {file_url}")
    elif re.search(r'href=["\'][^"\']*(/api[/"\']|/developers?[/"\']|api-docs|swagger)', page.html, re.I):
        report.set("File or API", "warn", "The page links to an API. Ask about it before harvesting.")
    else:
        report.set("File or API", "warn", "None found on this page.")

    if people and len(pages) == 1 and seen["refused"] and not data:
        report.set("Opens without login", "fail", f"The list opens, but the person pages do not: {seen['refused']}")
        return report.done("blocked", "The list is open, but the pages about each person are not.")
    tried = 1 + len(people[: SAMPLE_PAGES - 1])
    report.set("Opens without login", "pass" if len(pages) == tried else "warn", f"{len(pages)} of {tried} pages opened.")
    report.set("Needs a browser", "warn" if scripted and not data else "pass",
               "The page needs one, but its data can be read without it." if scripted and data
               else "Yes, the text loads after the page opens." if scripted else "No, the text is in the page.")
    report.set("Kept up to date", "not_checked", "Pages do not give a reliable date.")

    # Fields: what the AI read on the page with a real value, else what the labels suggest.
    if ai:
        values = {reader.FIELDS[f]: example for f, example in ai["fields"].items()}
    else:
        values = dict.fromkeys(_fields([label for p in pages for label in _page_labels(p)])[0])
    for label in data["found"] if data else []:
        values.setdefault(label, None)
    core = [t["label"] for t in load_targets("profile")["targets"] if t.get("core")]
    found, missing = [f for f in core if f in values], [f for f in core if f not in values]
    report.fields = [{"label": f, "example": values[f]} for f in sorted(values, key=lambda f: core.index(f) if f in core else 99)]
    report.set("Our key fields", "pass" if not missing else "warn",
               (f"Found: {', '.join(found)}." if found else "None recognised. Look at a page to be sure.")
               + (f" Not seen: {', '.join(missing)}." if found and missing else ""))

    count = None if seen["searched"] else ai.get("total") or (data or {}).get("total") or _page_count(site, page, people)
    per_call = len(data["rows"]) if data else 1
    seconds = 1 + site.pause if data else sum(p.seconds for p in pages) / len(pages) + site.pause
    shown = len(data["rows"]) if data else max(len(people), len(on_page))
    report.fact("People", f"About {count:,}" if count else f"At least {shown}" if shown else "Not known")
    if shown:
        report.fact("Time per request" if data else "Time per page", f"{seconds:.1f} sec")
    effort = _duration((count or shown) / per_call * seconds) if shown else "Not known"
    report.fact("Effort", effort if count or not shown else effort.replace("About", "At least"))

    if ai.get("page_type") == "not_about_people" and not on_page and not data:
        report.facts = []
        ai["similar_to"] = "none"
        report.route = {"title": "Find the right page first", "owner": "Product manager",
                        "steps": ["Open the site and find the page that lists people.", "Check that link here."]}
        _check_alternatives(site, report)
        return report.done("wrong_page", "This page does not list people, so there is nothing to collect here.")
    # Remember what was opened, so the next steps use the same data.
    if ai.get("file_url") and (FILE_LINK.search(file_url) or is_packed(file_url) or "/datasets/r/" in file_url):
        keep(report.url, {"file": file_url})
    elif data:
        keep(report.url, {"data": data["rows"]})
    elif people or on_page:
        keep(report.url, {"pages": seen["texts"], "people": people, "scripted": scripted})
    if file_url and ai.get("file_url"):
        report.facts = [{"label": "Effort", "value": "One download"}]
        report.route = FILE_ROUTE | {"link": file_url}
        try:
            rule = site.blocked_by(file_url)
        except (Unreachable, ValueError):
            rule = None
        if rule:
            report.set("Allowed by robots.txt", "warn", f'The page is open to bots, but the rule "Disallow: {rule}" covers its file.')
            return report.done("easy", "The site offers the people as a file. It asks bots not to fetch that file, so a person must approve it first.",
                               needs_approval=True)
        return report.done("easy", "The site offers the people as a file, so no harvesting is needed.")
    if data and not seen["searched"]:
        report.route = {"title": "Read the data behind the page", "owner": "Harvester team", "link": data["url"],
                        "steps": ["Ask the site, or read its terms, to confirm we may use this data address.",
                                  f"Call it page by page. Each call gives {per_call} people or more.",
                                  "Continue to column mapping to see where each column goes."]}
        return report.done("easy", "The page loads its people from a data address. We can read that directly, which is faster and steadier than harvesting pages.")
    pages_route = {"title": "Harvest the pages with a browser" if scripted else "Harvest the pages", "owner": "Harvester team",
                   "steps": [f"Start from {page.url}", "Open each person's page." if people else "Read the people from the list itself.",
                             f"Take {', '.join(f.lower() for f in list(values)[:6]) or 'the fields'}."]}
    if seen["searched"] or (not people and len(on_page) < 2):
        report.facts = []
        report.route = {"title": "Harvest by searching", "owner": "Harvester team",
                        "steps": ["Make a list of words to search for, such as universities or cities. Our Google Scholar harvester searches by university.",
                                  "The harvester puts each word in the site's search link, and goes through every page of results.",
                                  "It saves the link of each person, then opens each person's page once."]}
        _check_alternatives(site, report)
        api = next((a for a in report.alternatives if a.get("opens") and "api" in a["name"].lower()), None)
        if api:
            report.route["title"] = "Use its API, or harvest by searching"
            report.route["steps"].insert(0, f"Try the {api['name']} first. It gives the data directly, so no pages need harvesting.")
        if seen["searched"]:
            return report.done("medium", "People appear only after a search. We made one search to see which fields there are.")
        return report.done("medium", "The page is open, but people appear only after a search." if ai.get("page_type") == "people_search"
                           else "The page is open, but we did not find a list of people on it. It may need a search first. A person should look.")
    report.route = pages_route
    if "Name" not in found or (len(found) < 2 and len(values) < 3):
        _check_alternatives(site, report)
        return report.done("medium", "The pages are open, but we could not recognise enough of our key fields. A person should look.")
    if scripted:
        return report.done("medium", "The pages are open and have the fields we need, but they need a browser to load, which is slower.")
    return report.done("easy", "The pages are open, and names and other key fields are in them.")
