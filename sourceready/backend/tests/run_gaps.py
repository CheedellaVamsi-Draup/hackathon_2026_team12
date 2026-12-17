"""python -m tests.run_gaps : Step 0 of Find a source, with a made-up Trino, so no tunnel is needed."""
import csv
import tempfile
from pathlib import Path

from app.discover import gaps
from app.value import draup
from tools.build_gap_files import build

D = gaps.data()
REAL_STORE = gaps.STORE
gaps.STORE = Path(tempfile.mkdtemp())  # no stored country files, for the live and fallback checks below

# The saved data (17 Dec 2026) gives the numbers Chetan's Step 0 page quotes.
saved = gaps._totals(gaps._rows(gaps._saved(gaps.country_index("USA")), True)[0])
assert round(saved["coverage_pct"]) == 43 and round(saved["missing"] / 1e6, 1) == 38.4, saved

# Without Trino the page gets the families only: every number is 0, in name order.
us = gaps.country_view("USA", True, query=lambda _: (_ for _ in ()).throw(draup.NotConnected("no tunnel")))
assert us["source"] == "saved" and "Trino isn't connected" in us["note"] and "show 0" in us["note"]
assert us["families"] and all(f["frontline"] for f in us["families"])
assert all(f["workforce"] == f["profiles"] == f["missing"] == 0 for f in us["families"]) and us["totals"]["missing"] == 0
assert [f["name"] for f in us["families"]] == sorted(f["name"] for f in us["families"])
assert "Agricultural Quality & Inspection" in gaps.country_view("India", True, query=lambda _: [])["hidden"], "implausible estimates are hidden"
assert all(c["missing"] == 0 for c in gaps.countries(True)["countries"])

# Live: a made-up Trino answer for Japan. Junk titles come off; owner-type ones only in frontline families.
hvac, legal = "HVAC Service & Maintenance", next(f["n"] for f in D["fam"] if not f["f"])  # a frontline and an office family
asked = []


def trino(sql):
    asked.append(sql)
    if "talent_size" in sql:
        return [[hvac, 1000], [legal, 500], ["Not a family", 7]]
    return [[hvac, 300, 10, 20], [legal, 200, 5, 50], ["(no family)", 40, 0, 0]]


live = gaps.analyse("Japan", query=trino, today="2026-12-17-test")
i, j = gaps.family_index(hvac), gaps.family_index(legal)
assert live["source"] == "trino" and live["W"][i] == 1000 and live["W"][j] == 500
assert live["P"][i] == 300 - 10 - 20, "frontline: both kinds of junk come off"
assert live["P"][j] == 200 - 5, "office family: an owner is a real title"
assert live["no_family"] == 40 and live["PR"][i] == 300
assert "mc.country_name = 'Japan'" in asked[0] and "is_delete = 0" in asked[0] and "country = 'Japan'" in asked[1]
gaps.analyse("Japan", query=trino, today="2026-12-17-test")
assert len(asked) == 2, "a country's live result is kept for the day"
assert "O''Brien" in gaps.workforce_sql("O'Brien"), "a quote in a name can't break the query"

# Trino answering with nothing for the country falls back to the saved figures, and says why.
empty = gaps.analyse("Mexico", query=lambda _: [], today="2026-12-17-test")
assert empty["source"] == "saved" and "Trino failed" in empty["note"]

# Stored: two Trino exports become one file per country (tools/build_gap_files.py), used before Trino.
exports = Path(tempfile.mkdtemp())
with open(exports / "w.csv", "w", encoding="utf-8-sig", newline="") as f:
    csv.writer(f).writerows([["country", "job_family", "workforce"], ["Japan", hvac, 1000], ["Japan", legal, 500],
                             ["Japan", "Not a family", 7], ["Atlantis", hvac, 9], ["Mexico", "Not a family", 3]])
with open(exports / "p.csv", "w", encoding="utf-8-sig", newline="") as f:
    csv.writer(f).writerows([["country", "job_family", "profiles", "junk_a", "junk_b"], ["Japan", hvac, 300, 10, 20],
                             ["Japan", legal, 200, 5, 50], ["Japan", "(no family)", 40, 0, 0]])
assert build(str(exports / "w.csv"), str(exports / "p.csv"), "2026-12-17T18:45", store=gaps.STORE) == ["Japan"], \
    "a country not in Step 0's list, or with no workforce estimate, gets no file"


def no_trino(_):
    raise AssertionError("a stored country must not ask Trino")


kept = gaps.analyse("Japan", query=no_trino, today="2026-12-17-stored")
assert kept["source"] == "stored" and kept["as_of"] == "2026-12-17" and "18:45" in kept["note"]
assert (kept["W"], kept["P"], kept["PR"], kept["no_family"]) == (live["W"], live["P"], live["PR"], live["no_family"]), \
    "a stored country and a live one give the same numbers"
shown = gaps.country_view("Japan", False, query=no_trino)
assert shown["source"] == "stored" and shown["families"][0]["missing"] > 0 and shown["totals"]["coverage_pct"] is not None
assert gaps.family_view("Japan", hvac, query=no_trino)["rank"] >= 1, "stored numbers rank the families"

# The committed files: the USA, measured 17 Dec 2026, matches the saved workforce exactly.
us_file = gaps.stored("United States of America", REAL_STORE)
assert us_file and us_file["source"] == "stored" and sum(us_file["W"]) == sum(gaps._saved(gaps.country_index("USA"))["W"])
import json  # noqa: E402

for path in REAL_STORE.glob("*.json"):
    country = json.loads(path.read_text())["country"]
    assert country in D["countries"] and path.stem == gaps.slug(country), path
    assert gaps.stored(country, REAL_STORE)["source"] == "stored", f"{path.name} does not load"
print(f"stored country files: {len(list(REAL_STORE.glob('*.json')))}")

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
fam = gaps.family_view("USA", hvac, query=lambda _: [])
assert fam["place"] == "United States of America" and hvac in fam["need"] and len(fam["need"]) <= 200
assert fam["known"] and {k["kind"] for k in fam["known"]} <= {"loaded", "lead", "dead", "commercial", "not_people"}
assert all(len(gaps.search_text(k)) <= 200 for k in range(len(D["fam"])))
drivers = "Transportation & Fleet Management"
assert "CDL" in gaps.family_view("USA", drivers, query=lambda _: [])["need"]
assert "CDL" not in gaps.family_view("Mexico", drivers, query=lambda _: [])["need"], "a CDL is a US licence"

ranked = gaps.countries(True)["countries"]
assert len(ranked) == len(D["countries"]) and [c["country"] for c in ranked] == sorted(D["countries"])
print(f"saved US frontline {saved['coverage_pct']}% covered, {saved['missing']:,} missing; without Trino the page shows 0; search: {fam['need']}")
print("gaps: all right")
