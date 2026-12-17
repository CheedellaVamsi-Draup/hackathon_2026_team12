"""One agent turn = one Claude call with the server-side web_search and web_fetch tools (Chetan's llm.py).

Claude runs the searches and fetches itself; we only continue while a long turn pauses, read the final
JSON reply and add up usage for the cost line. The key is Draup's Claude on AWS key from SSM, the same
one the mapper uses (ai_mapping.llm_mapper), in the bigdata workspace.
"""

import json
import re
import threading

from . import config, prompts


def extract_json(text: str):
    """The JSON object in a reply, tolerating stray prose or ```json fences."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip())
    try:
        return json.loads(text)
    except ValueError:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except ValueError:
            return None
    return None


class Usage:
    """Tokens, searches, fetches and dollars, per agent call. A call still running counts its
    searches and pages as Claude starts them (started()), so the page's counters climb during a
    stage; its exact numbers and its cost come when it finishes (add()). on_change(summary) is
    called after every change, to publish progress."""

    def __init__(self):
        self.calls: list[dict] = []
        self._lock = threading.Lock()
        self._live: dict[int, dict] = {}  # running calls, by thread: searches and fetches started so far
        self.on_change = None

    def started(self, kind: str) -> None:
        """A search ("searches") or a page ("fetches") the running call has just started."""
        with self._lock:
            live = self._live.setdefault(threading.get_ident(), {"searches": 0, "fetches": 0})
            live[kind] += 1
        self._changed()

    def _changed(self) -> None:
        if self.on_change:
            try:
                self.on_change(self.summary())
            except Exception:  # noqa: BLE001 - progress is best effort, never the run's failure
                pass

    def add(self, role: str, model: str, usages: list) -> dict:
        row = {"role": role, "model": model, "input_tokens": 0, "output_tokens": 0, "cache_read": 0, "cache_write": 0, "searches": 0, "fetches": 0}
        for u in usages:
            row["input_tokens"] += getattr(u, "input_tokens", 0) or 0
            row["output_tokens"] += getattr(u, "output_tokens", 0) or 0
            row["cache_read"] += getattr(u, "cache_read_input_tokens", 0) or 0
            row["cache_write"] += getattr(u, "cache_creation_input_tokens", 0) or 0
            tools = getattr(u, "server_tool_use", None)
            if tools:
                row["searches"] += getattr(tools, "web_search_requests", 0) or 0
                row["fetches"] += getattr(tools, "web_fetch_requests", 0) or 0
        pin, pout = config.PRICE.get(model, (0, 0))
        row["usd"] = round((row["input_tokens"] + row["cache_write"] * 1.25 + row["cache_read"] * 0.1) / 1e6 * pin
                           + row["output_tokens"] / 1e6 * pout + row["searches"] * config.PRICE_PER_SEARCH, 4)
        with self._lock:
            self.calls.append(row)
            self._live.pop(threading.get_ident(), None)  # its exact numbers are in the row now
        self._changed()
        return row

    def summary(self) -> dict:
        with self._lock:
            calls, live = list(self.calls), list(self._live.values())
        total = {k: sum(c[k] for c in calls) for k in ("searches", "fetches", "usd")}
        return {"usd": round(total["usd"], 2), "calls": len(calls),
                "searches": total["searches"] + sum(x["searches"] for x in live),
                "fetches": total["fetches"] + sum(x["fetches"] for x in live)}


class ClaudeClient:
    def __init__(self, client=None):
        if client is None:
            import anthropic

            from ...ai_mapping.llm_mapper import AWS_REGION, WORKSPACE_ID, anthropic_key
            client = anthropic.AnthropicAWS(api_key=anthropic_key(), aws_region=AWS_REGION, workspace_id=WORKSPACE_ID,
                                            timeout=config.TIMEOUT, max_retries=2)
        self.client = client
        self.usage = Usage()

    @staticmethod
    def tools(role: str) -> list[dict]:
        b = config.BUDGET[role]
        return [{"type": config.WEB_SEARCH_TOOL, "name": "web_search", "max_uses": b["search"]},
                {"type": config.WEB_FETCH_TOOL, "name": "web_fetch", "max_uses": b["fetch"],
                 "max_content_tokens": config.FETCH_MAX_CONTENT_TOKENS}]

    def run(self, role: str, system: str, user: str, model: str) -> dict:
        """One agent turn. Returns the parsed JSON reply."""
        messages, usages = [{"role": "user", "content": user}], []
        for _ in range(12):  # Claude pauses a long tool turn; send it back to go on
            with self.client.messages.stream(model=model, max_tokens=config.MAX_TOKENS[role], system=system,
                                             messages=messages, tools=self.tools(role)) as stream:
                for event in stream:  # count each search and page as it starts, for the live counters
                    block = getattr(event, "content_block", None) if getattr(event, "type", "") == "content_block_start" else None
                    if getattr(block, "type", "") == "server_tool_use":
                        self.usage.started("fetches" if getattr(block, "name", "") == "web_fetch" else "searches")
                msg = stream.get_final_message()
            usages.append(msg.usage)
            if msg.stop_reason != "pause_turn":
                break
            messages = messages + [{"role": "assistant", "content": msg.content}]
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        data = extract_json(text)
        if data is None:  # one repair call, without tools
            fix = self.client.messages.create(model=config.MODEL_REPAIR, max_tokens=config.MAX_TOKENS[role],
                                              messages=[{"role": "user", "content": prompts.repair() + "\n\n" + text}])
            usages.append(fix.usage)
            data = extract_json("".join(b.text for b in fix.content if getattr(b, "type", "") == "text"))
        self.usage.add(role, model, usages)
        if data is None:
            raise ValueError(f"The {role}'s reply was not valid JSON")
        return data
