"""One agent turn = one Claude call with the server-side web_search and web_fetch tools (Chetan's llm.py).

Claude runs the searches and fetches itself, with no budget; we continue while a long turn pauses (finishing
from what was found before Claude's 1M-token limit), read the final JSON reply and add up usage for the cost line. The key is Draup's Claude on AWS key from SSM, the same
one the mapper uses (ai_mapping.llm_mapper), in the bigdata workspace.
"""

import json
import logging
import re
import threading

from . import config, prompts

log = logging.getLogger(__name__)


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
        """web_search and web_fetch with no max_uses: no search or page budget (config.py)."""
        return [{"type": config.WEB_SEARCH_TOOL, "name": "web_search"},
                {"type": config.WEB_FETCH_TOOL, "name": "web_fetch", "max_content_tokens": config.FETCH_MAX_CONTENT_TOKENS}]

    def _stream(self, role: str, system: str, messages: list, model: str):
        with self.client.messages.stream(model=model, max_tokens=config.MAX_TOKENS[role], system=system,
                                         messages=messages, tools=self.tools(role)) as stream:
            for event in stream:  # count each search and page as it starts, for the live counters
                block = getattr(event, "content_block", None) if getattr(event, "type", "") == "content_block_start" else None
                if getattr(block, "type", "") == "server_tool_use":
                    self.usage.started("fetches" if getattr(block, "name", "") == "web_fetch" else "searches")
            return stream.get_final_message()

    def run(self, role: str, system: str, user: str, model: str) -> dict:
        """One agent turn, as long as the agent needs. Claude pauses a long tool turn and we send it back to
        go on. Each continuation resends everything found so far, so when the next request would come near
        Claude's 1M-token limit (config.FINISH_AT) the agent is asked to answer from what it has instead.
        Every part's cost is counted, even when the call fails. Returns the parsed JSON reply."""
        messages, usages = [{"role": "user", "content": user}], []
        try:
            msg = self._stream(role, system, messages, model)
            usages.append(msg.usage)
            while msg.stop_reason == "pause_turn":
                grown = messages + [{"role": "assistant", "content": msg.content}]
                if approx_tokens(system, grown) >= config.FINISH_AT:
                    msg = self._finish(role, system, grown, model, usages)
                    break
                try:
                    msg = self._stream(role, system, grown, model)
                except Exception as exc:  # noqa: BLE001 - only Claude's size limit is handled here
                    if "prompt is too long" not in str(exc):
                        raise
                    msg = self._finish(role, system, messages, model, usages)  # one step back: that size was accepted
                    break
                usages.append(msg.usage)
                messages = grown
            text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
            data = extract_json(text)
            if data is None:  # one repair call, without tools
                fix = self.client.messages.create(model=config.MODEL_REPAIR, max_tokens=config.MAX_TOKENS[role],
                                                  messages=[{"role": "user", "content": prompts.repair() + "\n\n" + text}])
                usages.append(fix.usage)
                data = extract_json("".join(b.text for b in fix.content if getattr(b, "type", "") == "text"))
        finally:
            self.usage.add(role, model, usages)
        if data is None:
            raise ValueError(f"The {role}'s reply was not valid JSON")
        return data

    def _finish(self, role: str, system: str, messages: list, model: str, usages: list):
        """The agent's final answer from what it has found, with no more searching or reading. Tools stay
        defined (the conversation holds their results) but switched off; if Claude won't take that, the
        found material goes in as plain text."""
        log.warning("%s conversation near Claude's limit (~%s tokens): finishing from what it found", role,
                    f"{approx_tokens(system, messages):,}")
        note = {"role": "user", "content": FINISH_NOTE}
        settled = [settle(m) for m in messages] + [note]
        tries = [dict(tools=self.tools(role), tool_choice={"type": "none"}), {}]
        for extra in tries:
            try:
                fin = self.client.messages.create(model=model, max_tokens=config.MAX_TOKENS[role], system=system,
                                                  messages=settled, **extra)
                usages.append(fin.usage)
                return fin
            except Exception as exc:  # noqa: BLE001 - the next form is tried
                log.warning("%s finish attempt failed: %s", role, str(exc)[:200])
        fin = self.client.messages.create(model=model, max_tokens=config.MAX_TOKENS[role], system=system,
                                          messages=[{"role": "user", "content": digest(messages) + "\n\n" + FINISH_NOTE}])
        usages.append(fin.usage)
        return fin


FINISH_NOTE = ("Stop searching and opening pages now. Using only what you have found so far, give your final answer "
               "in the required JSON. Say in notes that you stopped because the material grew too large.")


def _dump(block) -> dict:
    return block.model_dump() if hasattr(block, "model_dump") else block if isinstance(block, dict) else {"text": str(block)}


def approx_tokens(system: str, messages: list) -> int:
    """A cautious estimate of a request's size: about 2 characters a token (web results carry encoded
    page content, which takes more tokens per character than prose), so it errs on the large side."""
    chars = len(system)
    for m in messages:
        c = m["content"]
        chars += len(c) if isinstance(c, str) else sum(len(json.dumps(_dump(b), default=str)) for b in c)
    return chars // 2


def settle(message: dict) -> dict:
    """A message as it can be sent back before a new user turn: a tool call paused before its result
    came back is dropped (an answer without its question would be refused)."""
    if message["role"] != "assistant" or isinstance(message["content"], str):
        return message
    blocks = [_dump(b) for b in message["content"]]
    answered = {b.get("tool_use_id") for b in blocks if str(b.get("type", "")).endswith("_tool_result")}
    return {"role": "assistant", "content": [b for b in blocks if b.get("type") != "server_tool_use" or b.get("id") in answered]}


def digest(messages: list) -> str:
    """What an agent found, as plain text: its own notes and the pages it saw (title and address)."""
    out = [messages[0]["content"] if isinstance(messages[0]["content"], str) else "", "\nWhat you found so far:"]
    for m in messages[1:]:
        for b in ([] if isinstance(m["content"], str) else [_dump(x) for x in m["content"]]):
            if b.get("type") == "text":
                out.append(b.get("text", ""))
            elif str(b.get("type", "")).endswith("_tool_result"):
                content = b.get("content")
                items = content if isinstance(content, list) else [content] if isinstance(content, dict) else []
                out += [f"- {i.get('title') or ''} {i.get('url') or ''}".strip() for i in items if isinstance(i, dict) and i.get("url")]
    return "\n".join(x for x in out if x)
