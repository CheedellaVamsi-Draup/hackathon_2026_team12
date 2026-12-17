"""Vamsi's DPD source mapper: one Claude call proposes where each source column goes.

Copied from CheedellaVamsi-Draup/hackathon_2026_team12 at commit 3a6051b, with
llm_mapper.py from d181bde. `adapter.py` is ours:
it feeds the mapper from a CSV and turns its answer into what the dashboard shows.
Changes to the copied files: imports, the place of dpd_columns.yaml, certification start and end
dates added to it, and a timeout on the AI call.
"""

from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).parents[2] / ".env", override=False)
except ImportError:  # only needed for the AI step
    pass
