"""python -m tests.run_gaps : Step 0 of Find a source, with a made-up Trino, so no tunnel is needed."""
from app.discover import gaps
from app.value import draup

D = gaps.data()

# The saved figures (17 Dec 2026) give the numbers Chetan's Step 0 page quotes.
us = gaps.country_view("USA", True, query=lambda _: (_ for _ in ()).throw(draup.NotConnected("no tunnel")))
assert us["source"] == "saved" and "Trino isn't connected" in us["note"]
assert round(us["totals"]["coverage_pct"]) == 43 and round(us["totals"]["missing"] / 1e6, 1) == 38.4, us["totals"]
assert [f["missing"] for f in us["families"]] == sorted((f["missing"] for f in us["families"]), reverse=True), "largest gap first"
assert all(f["frontline"] for f in us["families"])
assert "Agricultural Quality & Inspection" in " ".join(gaps.country_view("India", True, query=lambda _: [])["hidden"]), "implausible estimates are hidden"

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

ranked = gaps.countries(True)["countries"]
assert len(ranked) == len(D["countries"]) and ranked[0]["missing"] >= ranked[-1]["missing"]
print(f"US frontline {us['totals']['coverage_pct']}% covered, {us['totals']['missing']:,} missing; search: {fam['need']}")
print("gaps: all right")
