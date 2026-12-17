"""Opens a page in a real browser, for sites that build the page with scripts.

It uses Chrome on this computer. Without it the check still works, but can't read those pages.
The browser says who we are (SourceReadyBot) and does nothing to look like a person.
"""

import logging
import time
from urllib.parse import urlsplit

log = logging.getLogger(__name__)
WAIT = 4000  # ms for the page's own requests to finish
SKIP = {"image", "media", "font"}
MAX_CALLS = 25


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

    def open(self, url: str) -> dict | None:
        """{"url", "status", "html", "seconds", "calls": [(address, data)]}, or None if it could not be opened."""
        if not self._start():
            return None
        context = self.browser.new_context(user_agent=self.user_agent, service_workers="block", accept_downloads=False)
        answers = []
        try:
            page = context.new_page()
            page.route("**/*", self._allow)
            page.on("response", lambda r: answers.append(r) if "json" in r.headers.get("content-type", "") and r.status == 200 else None)
            start = time.monotonic()
            response = page.goto(url, wait_until="domcontentloaded", timeout=20000)
            page.wait_for_timeout(WAIT)
            seconds = time.monotonic() - start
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

    def close(self):
        for thing, stop in ((self.browser, "close"), (self.play, "stop")):
            if thing:
                try:
                    getattr(thing, stop)()
                except Exception:
                    pass
