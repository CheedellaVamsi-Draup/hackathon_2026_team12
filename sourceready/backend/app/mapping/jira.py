"""Create the Jira ticket for an approved mapping.

With a Jira token in backend/.env the ticket is created at once, as the owner of that token. Without one, the person
gets Jira's own "Create" page with everything filled in, and presses Create there.
"""

import logging
from pathlib import Path
from urllib.parse import quote

import httpx
from dotenv import dotenv_values

log = logging.getLogger(__name__)
ENV = Path(__file__).parents[2] / ".env"
LONGEST_LINK = 7000
LONGEST_TEXT = 30_000


class TicketProblem(Exception):
    """The message is for the person."""


def _short(text: str, most: int) -> str:
    """Cut at a whole line, so a half column is never shown."""
    if len(text) <= most:
        return text
    return text[:most].rsplit("\n", 1)[0] + "\n\n(The rest of the mapping is saved in SourceReady.)"


def _form(site: str, conf: dict, title: str, text: str) -> str:
    start = (f"{site}/secure/CreateIssueDetails!init.jspa?pid={quote(conf['JIRA_PROJECT_ID'])}"
             f"&issuetype={quote(conf['JIRA_ISSUE_TYPE_ID'])}&summary={quote(title)}&description=")
    most = len(text)
    while len(start + quote(_short(text, most))) > LONGEST_LINK:
        most -= 200
    return start + quote(_short(text, most))


def create(title: str, text: str, conf: dict | None = None, client: httpx.Client | None = None) -> dict:
    """{"key", "url"} of the new ticket, or {"key": None, "url"} of the filled-in form."""
    conf = {k: (v or "").strip() for k, v in (dotenv_values(ENV) if conf is None else conf).items()}
    site = conf.get("JIRA_SITE", "").rstrip("/")
    if not (site.startswith("https://") and conf.get("JIRA_PROJECT_ID") and conf.get("JIRA_ISSUE_TYPE_ID")):
        raise TicketProblem("Jira isn't set up here yet. Fill in JIRA_SITE, JIRA_PROJECT_ID and JIRA_ISSUE_TYPE_ID in backend/.env.")
    title = " ".join(title.split())[:250]
    if not (conf.get("JIRA_EMAIL") and conf.get("JIRA_API_TOKEN")):
        return {"key": None, "url": _form(site, conf, title, text)}
    body = {"fields": {"project": {"id": conf["JIRA_PROJECT_ID"]}, "issuetype": {"id": conf["JIRA_ISSUE_TYPE_ID"]},
                       "summary": title, "description": _short(text, LONGEST_TEXT)}}
    try:
        res = (client or httpx).post(f"{site}/rest/api/2/issue", json=body, auth=(conf["JIRA_EMAIL"], conf["JIRA_API_TOKEN"]), timeout=30)
    except httpx.HTTPError as exc:
        raise TicketProblem("Jira did not answer. Look in Jira before you try again, so there is only one ticket.") from exc
    if res.status_code in (401, 403):
        raise TicketProblem("Jira refused the token in backend/.env. Make a new one, or check that it may create tickets.")
    if res.status_code != 201:
        log.warning("Jira answered %s", res.status_code)
        raise TicketProblem("Jira did not accept the ticket. Nothing was created.")
    key = res.json()["key"]
    return {"key": key, "url": f"{site}/browse/{key}"}
