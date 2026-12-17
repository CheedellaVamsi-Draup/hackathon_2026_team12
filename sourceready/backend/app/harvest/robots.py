"""Read robots.txt, including the * and $ wildcards that Python's robotparser ignores."""

import re

BOT_NAME = "sourceready"


def _groups(text: str) -> list[tuple[list[str], list[tuple[bool, str]]]]:
    """[(bot names, [(allowed, path rule)])]. Bots listed one after another share the rules below."""
    groups: list[tuple[list[str], list[tuple[bool, str]]]] = []
    naming = False
    for line in text.splitlines():
        key, _, value = line.split("#", 1)[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if not naming:
                groups.append(([], []))
            groups[-1][0].append(value.lower())
            naming = True
        elif key in ("allow", "disallow"):
            naming = False
            if groups and value:
                groups[-1][1].append((key == "allow", value))
    return groups


def _matches(rule: str, path: str) -> bool:
    pattern = re.escape(rule).replace(r"\*", ".*")
    return re.match(pattern[:-2] + "$" if pattern.endswith(r"\$") else pattern, path) is not None


def blocking_rule(text: str, path: str) -> str | None:
    """The rule that forbids this path, or None. The longest matching rule wins; a tie allows."""
    groups = _groups(text)
    mine = [g for g in groups if BOT_NAME in g[0]] or [g for g in groups if "*" in g[0]]
    hits = [(len(rule), allowed, rule) for _, rules in mine for allowed, rule in rules if _matches(rule, path)]
    if not hits:
        return None
    _, allowed, rule = max(hits)
    return None if allowed else rule


def sitemaps(text: str) -> list[str]:
    return re.findall(r"(?im)^\s*sitemap:\s*(\S+)", text)
