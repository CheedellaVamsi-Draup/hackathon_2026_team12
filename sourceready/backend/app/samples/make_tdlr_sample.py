"""Writes tdlr_sample.csv: INVENTED people in the exact layout of the Texas licence file.

The header, licence types, formats and quirks are the real file's. No real person is in it.
"""
import csv
import random
from pathlib import Path

HEADER = ["LICENSE TYPE", "LICENSE NUMBER", "LICENSE EXPIRATION DATE", "COUNTY", "NAME", "MAILING ADDRESS LINE1",
          "MAILING ADDRESS LINE2", "MAILING ADDRESS CITY, STATE ZIP", "PHONE NUMBER", "BUSINESS NAME",
          "BUSINESS ADDRESS-LINE1", "BUSINESS ADDRESS-LINE2", "BUSINESS CITY, STATE ZIP", "BUSINESS COUNTY CODE",
          "BUSINESS COUNTY", "BUSINESS ZIP", "BUSINESS PHONE", "LICENSE SUBTYPE", "CONTINUING EDUCATION FLAG",
          "Same Address or not", "Business Address that mentions BOX", "Mailing address that mentions BOX",
          "Phone-same or not"]
TYPES = [("Apprentice Electrician", "AE", 24), ("Cosmetology Operator", "OP", 22), ("Journeyman Electrician", "JE", 10),
         ("Cosmetology Manicurist", "MA", 9), ("A/C Technician", "REG", 8), ("Class A Barber", "BA", 6),
         ("Master Electrician", "ME", 4), ("A/C Contractor", "BE", 5), ("Cosmetology Esthetician", "ES", 4),
         ("Tow Truck Operator (Incident Management)", "IM", 3), ("Boiler Inspectors", "BI", 1), ("Cosmetology Establishment", "CE", 4)]
FIRST = "MARIA JAMES LINH OMAR GRACE DEREK PRIYA TOMAS ELENA CALVIN RUTH HUGO".split()
LAST = "ALVARADO BENNETT CASTRO DELGADO ELLISON FOWLER GRANGER HOLLIS IBARRA JENSEN KEATING LOZANO".split()
COUNTIES = ["HARRIS", "DALLAS", "TRAVIS", "FORT BEND", "EL PASO", "HIDALGO", "OUT OF STATE"]
r = random.Random(12)
next_number = dict.fromkeys((t[0] for t in TYPES), 1000)  # each type numbers its own licences
with open(Path(__file__).parent / "tdlr_sample.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(HEADER)
    for i in range(600):
        kind, sub, _ = r.choices(TYPES, [t[2] for t in TYPES])[0]
        name = f"{r.choice(LAST)}, {r.choice(FIRST)} {r.choice('ABCDEJLMRT')}"
        shop = f"{r.choice(LAST)} {'HEATING & AIR LLC' if 'A/C' in kind else 'SALON'}"
        if kind == "Cosmetology Establishment":
            name = shop
        business = shop if kind == "A/C Contractor" else name
        county = r.choice(COUNTIES)
        tow = "Tow" in kind
        next_number[kind] += 1
        row = [kind, str(next_number[kind]), f" {r.randint(1, 12):02}/{r.randint(1, 28):02}/{r.choice([2026, 2027])}",
               county if r.random() > 0.05 else r.choice(COUNTIES), name, "", "", "", "", business, "", "",
               "AUSTIN TX 78701" if tow else "", str(COUNTIES.index(county) + 1), county,
               "78701" if tow else "", "", sub, r.choice("YN"), "N", "N", "N", "N"]
        if kind == "Boiler Inspectors":
            row.insert(19, "Y")  # the real file gives these rows one extra value
        w.writerow(row)
