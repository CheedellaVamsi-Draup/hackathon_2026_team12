"""Save a mapping the product manager approved, and write the Jira ticket for it."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from ..schemas import Approval
from ..ai_mapping.adapter import all_targets
from .engine import filled

APPROVED_DIR = Path(__file__).parents[2] / "data" / "approved"


def ticket_title(approval: Approval) -> str:
    return f"{approval.source_type.capitalize()}s | {approval.source_name} | Load this new source"


def ticket_text(approval: Approval, about: list[str] = ()) -> str:
    labels = {t["id"]: t["label"] for t in all_targets()}
    mapped = [c for c in approval.columns if c.targets]
    added = [c for c in approval.columns if not c.targets and c.new_column]
    unmapped = [c for c in approval.columns if not c.targets and not c.new_column]
    unknown = {t for c in mapped for t in c.targets} - labels.keys()
    if unknown:
        raise ValueError(f"Not one of our columns: {', '.join(sorted(unknown))}.")
    lines = [*about, *([""] if about else []),
             f"Checked on {approval.rows_checked:,} sample rows. {len(mapped)} columns to load, "
             f"{len(added)} new DPD columns to add, {len(unmapped)} not mapped.", "", "Columns to load"]
    for c in mapped:
        goes_to = " and ".join(f"{labels[t]} ({t})" for t in c.targets)
        lines.append(f"- {c.source_column} -> {goes_to}" + (f". {c.how}" if c.how else ""))
        lines += [f"    Note: {w}" for w in c.warnings]
    if added:
        lines += ["", "New DPD columns to add (then load these columns into them)"]
        for c in added:
            n = c.new_column
            full = f"{n.parent}.{n.name}" if n.parent else n.name
            lines.append(f"- {full} ({n.type}) <- {c.source_column}" + (f". {n.description}" if n.description else ""))
    missing = [t["label"] for t in all_targets()
               if t["core"] and not any(t["id"] in filled(c.targets) for c in mapped)]
    if missing:
        lines += ["", f"Missing from this source: {', '.join(missing)}"]
    if approval.warnings:
        lines += ["", "Check before loading", *(f"- {w}" for w in approval.warnings)]
    if unmapped:
        lines += ["", "Not mapped (not loaded)", "; ".join(c.source_column for c in unmapped)]
    return "\n".join(lines)


def save(approval: Approval) -> None:
    APPROVED_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    slug = re.sub(r"[^a-z0-9]+", "-", approval.source_name.lower()).strip("-")[:60] or "source"
    record = {"approved_at": now.isoformat(), **approval.model_dump()}
    (APPROVED_DIR / f"{slug}-{now:%Y%m%d-%H%M%S-%f}.json").write_text(json.dumps(record, indent=2))
