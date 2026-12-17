"""Opens a page in a real browser, for sites that build the page with scripts.

It uses Chrome on this computer. Without it the check still works, but can't read those pages.
The browser says who we are (SourceReadyBot) and does nothing to look like a person.
"""

import logging
import time
from urllib.parse import urlsplit

log = logging.getLogger(__name__)
PATIENCE = 40000  # ms for a slow site to answer
WAIT = 4000  # ms for the page's own requests to finish
SKIP = {"image", "media", "font"}
MAX_CALLS = 25
LIST_BOXES = """() => {
  const shown = e => e.offsetParent !== null && !e.disabled && !e.readOnly
  const boxes = [...document.querySelectorAll('input, textarea')].filter(e => shown(e) && ['text', 'search', 'textarea'].includes(e.type)).slice(0, 25)
  return boxes.map((e, i) => {
    e.setAttribute('data-sr-box', i)
    let near = e.parentElement
    while (near && !near.innerText.trim() && near !== document.body) near = near.parentElement
    const words = [e.placeholder, e.getAttribute('aria-label'), e.title, ...[...(e.labels || [])].map(l => l.innerText), near ? near.innerText : '']
    return words.filter(Boolean).join(' | ').replace(/\\s+/g, ' ').slice(0, 160)
  })
}"""
# Presses the search button closest to the box. False when there is none.
PRESS = """i => {
  const says = e => e.offsetParent !== null && /^\\s*(search|find|go|submit|rechercher|suchen|buscar)/i.test(e.innerText || e.value || e.getAttribute('aria-label') || '')
  for (let at = document.querySelector(`[data-sr-box="${i}"]`); at; at = at.parentElement) {
    const button = [...at.querySelectorAll('button, input[type=submit], input[type=button], a[role=button]')].find(says)
    if (button) { button.click(); return true }
  }
  return false
}"""


class Browser:
    """One browser per check. Starts on first use."""

    def __init__(self, user_agent: str, is_public):
        self.user_agent, self.is_public = user_agent, is_public
        self.play = self.browser = None
        self.missing = False

    def _start(self) -> bool:
        if self.browser or self.missing:
            return not self.missing
        try:
            from playwright.sync_api import sync_playwright

            self.play = sync_playwright().start()
            self.browser = self.play.chromium.launch(channel="chrome", headless=True)
        except Exception as exc:  # not installed, or no Chrome
            log.warning("No browser for the harvestability check: %s", type(exc).__name__)
            self.missing = True
        return not self.missing

    def _allow(self, route):
        request = route.request
        parts = urlsplit(request.url)
        try:
            ok = request.resource_type not in SKIP and parts.scheme in ("http", "https") and self.is_public(parts.hostname or "")
        except Exception:
            ok = False
        route.continue_() if ok else route.abort()

    def open(self, url: str, search=None, may_open=None) -> dict | None:
        """Opens the page, and makes one search when `search` picks a box and a word. {"url", "status", "html", "seconds", "calls": [(address, data)]}, or None if it could not be opened."""
        for _ in range(2):  # a slow site often answers the second time
            seen = self._open(url, search, may_open)
            if seen or self.missing:
                break
        return seen

    def _open(self, url: str, search, may_open) -> dict | None:
        if not self._start():
            return None
        context = self.browser.new_context(user_agent=self.user_agent, service_workers="block", accept_downloads=False)
        answers = []
        try:
            page = context.new_page()
            page.route("**/*", self._allow)
            page.on("response", lambda r: answers.append(r) if "json" in r.headers.get("content-type", "") and r.status == 200 else None)
            start = time.monotonic()
            response = page.goto(url, wait_until="domcontentloaded", timeout=PATIENCE)
            page.wait_for_timeout(WAIT)
            seconds = time.monotonic() - start
            if search:
                answers.clear()
                if not self._search(page, search, may_open):
                    return None
            calls = []
            for answer in answers[:MAX_CALLS]:
                try:
                    calls.append((answer.url, answer.json()))
                except Exception:
                    continue
            return {"url": page.url, "status": response.status if response else 200, "html": page.content(), "seconds": seconds, "calls": calls}
        except Exception as exc:
            log.info("The browser could not open the page: %s", type(exc).__name__)
            return None
        finally:
            context.close()

    def _search(self, page, choose, may_open) -> bool:
        """One search, as a visitor would. Never where a login or a robot test is in the way."""
        if page.locator("input[type=password]:visible, iframe[src*=captcha], [class*=captcha], [id*=captcha]").count():
            return False
        boxes = page.evaluate(LIST_BOXES)
        picked = choose(boxes) if boxes else None
        if not picked:
            return False

        def check(route):  # the page of results must be allowed by robots.txt too
            request = route.request
            if request.is_navigation_request() and may_open and not may_open(request.url):
                route.abort()
            else:
                route.fallback()
        page.route("**/*", check)
        box, word = picked
        before = page.inner_text("body")
        page.locator(f'[data-sr-box="{box}"]').press_sequentially(word, delay=60)  # key by key, so the form notices
        if not page.evaluate(PRESS, box):
            page.press(f'[data-sr-box="{box}"]', "Enter")
        for _ in range(25):  # until the results are there, then a little longer for the rest of them
            page.wait_for_timeout(1000)
            if abs(len(page.inner_text("body")) - len(before)) > 300:
                page.wait_for_timeout(WAIT)
                return True
        return page.inner_text("body") != before

    def close(self):
        for thing, stop in ((self.browser, "close"), (self.play, "stop")):
            if thing:
                try:
                    getattr(thing, stop)()
                except Exception:
                    pass
