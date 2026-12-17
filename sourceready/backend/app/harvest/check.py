"""Can we collect this source, and how much work is it? Opens at most a few pages, slowly.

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
from . import known, robots

USER_AGENT = "SourceReadyBot/0.1"
TIMEOUT = 15
MAX_BYTES = 3_000_000
PAUSE = 1.0  # seconds between requests, also counted in the effort
SAMPLE_PAGES = 3
FILE_TYPES = ("csv", "tsv", "xlsx", "xls", "json", "jsonl", "xml", "zip", "gz", "parquet")
FILE_LINK = re.compile(r"\.(csv|tsv|xlsx?|jsonl?|parquet)(\?|$)|\.(csv|xlsx?)\.(zip|gz)(\?|$)", re.I)
PERSON_PATH = re.compile(r"(people|person|profile|provider|doctor|physician|member|staff|faculty|expert|attorney|agent|team|bio)", re.I)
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
        self.last = 0.0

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
                    if len(body) >= MAX_BYTES:
                        break
                return Page(url, res.status_code, res.headers, bytes(body[:MAX_BYTES]), time.monotonic() - start)
        except httpx.HTTPError as exc:
            raise Unreachable(f"{parts.hostname} did not answer ({type(exc).__name__}).") from exc
        finally:
            self.last = time.monotonic()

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
            self.rules[origin] = page.html if page.status == 200 and "<html" not in page.html[:500].lower() else ""
        return self.rules[origin]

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

    def set(self, name: str, status: str, detail: str):
        self.checks[name] = {"name": name, "status": status, "detail": detail}

    def fact(self, label: str, value: str):
        self.facts.append({"label": label, "value": value})

    def done(self, result: str, reason: str, needs_approval: bool = False, kind: str = "page") -> dict:
        return {"url": self.url, "kind": kind, "result": result, "needs_approval": needs_approval, "reason": reason,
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
    stated = re.search(r"\bof\s+(?:about\s+)?([\d,]{2,})\s+(?:results|people|members|profiles|records|providers|doctors|entries)|"
                       r"\b([\d,]{2,})\s+(?:results|people|members|profiles|providers|doctors)\b", page.text, re.I)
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


def _check_file(site: Site, report: Report, url: str, rule: str | None, head: Page) -> dict:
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
        report.set("Our key fields", "not_checked", "Not read, because bots may not fetch this file. Upload a sample in column mapping.")
        return report.done("easy", "One file holds the data, so no harvesting is needed. The site asks bots not to fetch it, "
                           "so a person must approve it first.", needs_approval=True, kind="file")
    if extension in ("csv", "tsv"):
        # Reading stops at MAX_BYTES, so a large file is never downloaded in full.
        header = site.open(url).html.lstrip("﻿").split("\n", 1)[0]
        _set_fields(report, [h.strip('" \r') for h in re.split(r'[,\t|;](?=(?:[^"]*"[^"]*")*[^"]*$)', header)])
    else:
        report.set("Our key fields", "not_checked", "Upload a sample in column mapping to check.")
    return report.done("easy", "One file holds the data, so no harvesting is needed.", kind="file")


def check_source(url: str, client: httpx.Client | None = None, is_public=_is_public, pause: float = PAUSE) -> dict:
    return known.apply(_check(url, client, is_public, pause), url)


def _check(url: str, client: httpx.Client | None, is_public, pause: float) -> dict:
    url = url.strip()
    report = Report(url)
    own = client is None
    client = client or httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
    try:
        return _run(Site(client, is_public, pause), report, url)
    except Unreachable as exc:
        return report.done("unknown", f"{exc} This may be our network, so try again before deciding.")
    except httpx.InvalidURL as exc:
        raise ValueError("This link is not valid. Copy it again from the browser.") from exc
    except PermissionError:
        report.set("Allowed by robots.txt", "fail", "The link leads to a page that bots may not open.")
        return report.done("blocked", "The link leads to a page the site does not allow bots to open.")
    finally:
        if own:
            client.close()


def _run(site: Site, report: Report, url: str) -> dict:
    rule = site.blocked_by(url)
    looks_like_file = any(urlsplit(url).path.lower().endswith("." + e) for e in FILE_TYPES)
    if rule and (rule in ("/", "/*") or not looks_like_file):
        report.set("Allowed by robots.txt", "fail", f'The rule "Disallow: {rule}" covers this link.')
        for name in CHECKS:
            if report.checks[name]["status"] == "not_checked":
                report.set(name, "not_checked", "Not checked, because bots are not allowed.")
        return report.done("blocked", "The site does not allow bots here, so we stopped. Only a written permission changes this.")
    if rule:
        report.set("Allowed by robots.txt", "warn", f'The rule "Disallow: {rule}" covers this file.')
    else:
        text = site.robots_text(url)
        report.set("Allowed by robots.txt", "pass", "No rule blocks this link." if text else "The site has no robots.txt.")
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

    files = [h for h in re.findall(r'(?i)<a\b[^>]*\bhref=["\']([^"\']+)', page.html) if FILE_LINK.search(h)]
    if files:
        report.set("File or API", "pass", f"The page links to a file: {urljoin(page.url, unescape(files[0]))}. Check that link first.")
    elif re.search(r'href=["\'][^"\']*(/api[/"\']|/developers?[/"\']|api-docs|swagger)', page.html, re.I):
        report.set("File or API", "warn", "The page links to an API. Ask about it before harvesting.")
    else:
        report.set("File or API", "warn", "None found on this page.")

    people = _people_links(page)
    opened, pages, refused = 1, [page], None
    for link in people[: SAMPLE_PAGES - 1]:
        if site.blocked_by(link):
            refused = "bots may not open the person pages"
            continue
        try:
            sample = site.open(link)
        except (Unreachable, PermissionError):
            continue
        refused = _wall(sample) or refused
        if sample.status == 200 and not _wall(sample):
            opened += 1
            pages.append(sample)
    if people and opened == 1 and refused:
        report.set("Opens without login", "fail", f"The list opens, but the person pages do not: {refused}")
        return report.done("blocked", "The list is open, but the pages about each person are not.")
    tried = 1 + len(people[: SAMPLE_PAGES - 1])
    report.set("Opens without login", "pass" if opened == tried else "warn", f"{opened} of {tried} pages opened.")

    browser = _needs_browser(page) or any(_needs_browser(p) for p in pages[1:])
    report.set("Needs a browser", "warn" if browser else "pass",
               "Yes, the text loads after the page opens." if browser else "No, the text is in the page.")
    found = _set_fields(report, [label for p in pages for label in _page_labels(p)])
    report.set("Kept up to date", "not_checked", "Pages do not give a reliable date.")

    count = _page_count(site, page, people)
    seconds = sum(p.seconds for p in pages) / len(pages) + site.pause + (3 if browser else 0)
    report.fact("People", f"About {count:,}" if count else f"At least {len(people)}" if people else "Not known")
    report.fact("Time per page", f"About {seconds:.0f} sec" if browser else f"{seconds:.1f} sec")
    report.fact("Effort", _duration(count * seconds) if count else "Not known")
    if browser:
        return report.done("medium", "The pages are open, but they need a browser to load, which is slower.")
    if not people:
        return report.done("medium", "The page is open, but we did not find a list of people on it. It may need a search first. A person should look.")
    if "Name" not in found or len(found) < 2:
        return report.done("medium", "The pages are open, but we could not recognise enough of our key fields. A person should look.")
    return report.done("easy", "The pages are open, and names and other key fields are in them.")
