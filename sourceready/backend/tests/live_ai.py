"""Checks what the live AI mapping needs, then runs it once on the invented Texas data.

Run with `make test-ai`. It never prints a key.
"""
import os
import sys
from pathlib import Path

import app.ai_mapping  # noqa: F401  (loads backend/.env)
from app.ai_mapping.adapter import map_with_ai_or_rules
from app.mapping.profiler import read_table

SAMPLE = Path(__file__).parents[1] / "app" / "samples" / "tdlr_sample.csv"


def main() -> int:
    ready = True
    keys = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY")
    if all(os.getenv(k) for k in keys):
        print("ok       AWS keys are filled in")
    elif os.getenv("AWS_PROFILE"):
        print("ok       using AWS profile", os.environ["AWS_PROFILE"])
    else:
        print("MISSING  AWS keys in backend/.env")
        ready = False

    if not ready:
        print("\nNot run. Fix what is missing, then try again.")
        return 1

    print("\nAsking the AI. This can take up to two minutes.")
    result = map_with_ai_or_rules(read_table(SAMPLE.read_text(encoding="utf-8")), "Texas licences")
    print(result["method_note"])
    for c in result["columns"]:
        print(f"{c['decision']:14} {c['confidence']:6} {c['source_column'][:38]:38} {', '.join(c['targets'])}")
    print("\nLIVE AI WORKS" if result["method"] == "ai" else "\nThe AI did not run, so these are the fallback rules.")
    return 0 if result["method"] == "ai" else 1


if __name__ == "__main__":
    sys.exit(main())
