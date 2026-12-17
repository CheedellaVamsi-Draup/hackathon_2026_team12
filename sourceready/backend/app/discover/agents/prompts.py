"""Loads the agents' instructions from prompts/ (edit the .md files, not this code). Read on every call."""

from pathlib import Path

DIR = Path(__file__).parent / "prompts"
ANGLES = sorted(p.stem for p in (DIR / "angles").glob("*.md"))


def _read(name: str) -> str:
    return (DIR / name).read_text(encoding="utf-8").strip()


def _fill(text: str, **values) -> str:
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", str(value))
    return text


def rules() -> str:
    return _read("rules.md")


def scout(angle: str = "main", prefix: str = "c") -> str:
    extra = _read(f"angles/{angle}.md") if angle in ANGLES else ""
    return rules() + "\n\n" + _fill(_read("scout.md"), ANGLE=extra, PREFIX=prefix)


def analyst() -> str:
    return rules() + "\n\n" + _read("analyst.md")


def lead() -> str:
    return rules() + "\n\n" + _read("team_lead.md")


def harvester() -> str:
    return rules() + "\n\n" + _read("harvester.md")


def repair() -> str:
    return _read("repair.md")
