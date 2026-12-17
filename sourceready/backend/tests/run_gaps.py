"""python -m tests.run_gaps : Step 0 of Find a source, from stored files only. No Trino, no tunnel."""
import csv
import json
import tempfile
from pathlib import Path

from app.discover import gaps
from tools.build_gap_files import build

D = gaps.data()
EMPTY = Path(tempfile.mkdtemp())  # a store with no country files, for the fallback

# Step 0 never talks to Trino: it doesn't even import the Trino client.
assert "draup" not in vars(gaps) and "import draup" not in Path(gaps.__file__).read_text()

# The saved data (17 Dec 2026) gives the numbers Chetan's Step 0 page quotes.
saved = gaps._totals(gaps._rows(gaps._saved(gaps.country_index("USA")), True)[0])
assert round(saved["coverage_pct"]) == 43 and round(saved["missing"] / 1e6, 1) == 38.4, saved

# A country without a stored file gets its families only: every number is 0, in name order, and it says why.
us = gaps.country_view("USA", True, store=EMPTY)
assert us["source"] == "saved" and "no saved measurement" in us["note"] and "show 0" in us["note"]
assert us["families"] and all(f["frontline"] for f in us["families"])
assert all(f["workforce"] == f["profiles"] == f["missing"] == 0 for f in us["families"]) and us["totals"]["missing"] == 0
assert [f["name"] for f in us["families"]] == sorted(f["name"] for f in us["families"])

# The numbers from the two queries' rows. Junk titles come off; owner-type ones only in frontline families.
hvac, legal = "HVAC Service & Maintenance", next(f["n"] for f in D["fam"] if not f["f"])  # a frontline and an office family
i, j = gaps.family_index(hvac), gaps.family_index(legal)
made = gaps.numbers("Japan", [[hvac, 1000], [legal, 500], ["Not a family", 7]],
                    [[hvac, 300, 10, 20], [legal, 200, 5, 50], ["(no family)", 40, 0, 0]])
assert made["W"][i] == 1000 and made["W"][j] == 500
assert made["P"][i] == 300 - 10 - 20, "frontline: both kinds of junk come off"
assert made["P"][j] == 200 - 5, "office family: an owner is a real title"
assert made["no_family"] == 40 and made["PR"][i] == 300
assert "O''Brien" in gaps.workforce_sql("O'Brien"), "a quote in a name can't break the query"
assert "mc.country_name = 'Japan'" in gaps.workforce_sql("Japan") and "country = 'Japan'" in gaps.profiles_sql("Japan")

# Two Trino exports become one file per country (tools/build_gap_files.py), and Step 0 reads them.
exports, store = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
with open(exports / "w.csv", "w", encoding="utf-8-sig", newline="") as f:
    csv.writer(f).writerows([["country", "job_family", "workforce"], ["Japan", hvac, 1000], ["Japan", legal, 500],
                             ["Japan", "Not a family", 7], ["Atlantis", hvac, 9], ["Mexico", "Not a family", 3]])
with open(exports / "p.csv", "w", encoding="utf-8-sig", newline="") as f:
    csv.writer(f).writerows([["country", "job_family", "profiles", "junk_a", "junk_b"], ["Japan", hvac, 300, 10, 20],
                             ["Japan", legal, 200, 5, 50], ["Japan", "(no family)", 40, 0, 0]])
assert build(str(exports / "w.csv"), str(exports / "p.csv"), "2026-12-17T18:45", store=store) == ["Japan"], \
    "a country not in Step 0's list, or with no workforce estimate, gets no file"
kept = gaps.analyse("Japan", store)
assert kept["source"] == "stored" and kept["as_of"] == "2026-12-17" and "18:45" in kept["note"]
assert (kept["W"], kept["P"], kept["PR"], kept["no_family"]) == (made["W"], made["P"], made["PR"], made["no_family"]), \
    "a stored file gives the numbers of its query rows"
shown = gaps.country_view("Japan", False, store=store)
assert shown["source"] == "stored" and shown["families"][0]["missing"] > 0 and shown["totals"]["coverage_pct"] is not None
assert gaps.family_view("Japan", hvac, store=store)["rank"] >= 1, "stored numbers rank the families"

# The committed files: all 70 countries, each one loads; the USA matches the saved workforce exactly.
files = sorted(gaps.STORE.glob("*.json"))
assert len(files) == len(D["countries"]), f"{len(files)} stored files for {len(D['countries'])} countries"
for path in files:
    country = json.loads(path.read_text())["country"]
    assert country in D["countries"] and path.stem == gaps.slug(country), path
    assert gaps.stored(country)["source"] == "stored", f"{path.name} does not load"
assert sum(gaps.stored("United States of America")["W"]) == sum(gaps._saved(gaps.country_index("USA"))["W"])
assert any(h.startswith("Agricultural Quality & Inspection (") for h in gaps.country_view("India", True)["hidden"]), \
    "implausible estimates are hidden, with their workforce"
listed = gaps.countries(True)["countries"]
assert all(c["workforce"] > 0 and c["coverage_pct"] is not None for c in listed), "the country list has every stored total"

# Countries: aliases, typos and countries with no estimate.
assert D["countries"][gaps.country_index("usa")] == "United States of America"
assert D["countries"][gaps.country_index("Phil")] == "Philippines"
for bad, words in (("Atlantis", "No country called"), ("China", "no workforce estimate")):
    try:
        gaps.country_index(bad)
        raise SystemExit(f"BAD: {bad} was accepted")
    except gaps.UnknownCountry as exc:
        assert words in str(exc), exc

# A family becomes the search: its roles and the country.
fam = gaps.family_view("USA", hvac)
assert fam["place"] == "United States of America" and hvac in fam["need"] and len(fam["need"]) <= 200
assert fam["known"] and {k["kind"] for k in fam["known"]} <= {"loaded", "lead", "dead", "commercial", "not_people"}
assert all(len(gaps.search_text(k)) <= 200 for k in range(len(D["fam"])))
drivers = "Transportation & Fleet Management"
assert "CDL" in gaps.family_view("USA", drivers)["need"]
assert "CDL" not in gaps.family_view("Mexico", drivers)["need"], "a CDL is a US licence"

ranked = gaps.countries(True)["countries"]
assert len(ranked) == len(D["countries"]) and [c["country"] for c in ranked] == sorted(D["countries"])
print(f"{len(files)} stored countries; US frontline {saved['coverage_pct']}% covered, {saved['missing']:,} missing; search: {fam['need']}")
print("gaps: all right")
