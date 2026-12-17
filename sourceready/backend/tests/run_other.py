"""python -m tests.run_other : layouts the rules were not built on, with invented values."""
import csv, io
from app.mapping.engine import map_table
from app.mapping.profiler import read_table
from tests.run_tdlr import show

def table(header, rows):
    b = io.StringIO(); w = csv.writer(b); w.writerow(header); w.writerows(rows); return read_table(b.getvalue())

print("== CMS style")
cms = ["NPI","Ind_PAC_ID","Ind_enrl_ID","Provider Last Name","Provider First Name","Provider Middle Name","suff","gndr","Cred","Med_sch","Grd_yr","pri_spec","sec_spec_1","Telehlth","Facility Name","org_pac_id","num_org_mem","adr_ln_1","City/Town","State","ZIP Code","Telephone Number"]
first, last, city = ["MARIA","OMAR","LINH","RUTH"], ["CASTRO","HOLLIS","JENSEN"], ["DENVER","AUSTIN","TUCSON","BOISE","SALEM"]
rows = [[str(1000000000+i), str(4000000+i), f"I2020{i:06}", last[i%3], first[i%4], "A", "JR" if i%9==0 else "", "MF"[i%2], "MD" if i%2 else "NP", "OTHER" if i%3 else "BAYLOR COLLEGE OF MEDICINE", str(1980+i%40), "FAMILY PRACTICE" if i%2 else "CARDIOLOGY", "", "Y", f"{city[i%5]} MEDICAL GROUP", str(7000+i%20), "25", f"{i} MAIN ST", city[i%5], "TX", f"{78701+i%50}", "5550100100"] for i in range(200)]
show(map_table(table(cms, rows)), {"NPI":{"npi"},"Provider Last Name":{"fullName"},"Provider First Name":{"fullName"},"Provider Middle Name":{"fullName"},"suff":{"fullName"},"gndr":{"gender"},"Cred":{"certification.name"},"Med_sch":{"education.university"},"Grd_yr":{"education.endDate"},"pri_spec":{"specialty","title"},"Facility Name":{"currentPositions.companyName"},"City/Town":{"location"},"State":{"location"},"ZIP Code":{"zip"}})
print("\n== Misleading names")
odd = ["id","name","title","employer","hq_city","work_city","fld_17","profile_link"]
rows = [[str(i), f"2026-01-{i%28+1:02}", "Nurse" if i%2 else "Welder", "Acme Corp" if i%2 else "Borden Clinic", "Boston", city[i%5], f"{first[i%4].title()} {last[i%3].title()}", f"https://x.test/in/{i}"] for i in range(100)]
show(map_table(table(odd, rows)), {"title":{"title"},"employer":{"currentPositions.companyName"},"work_city":{"location"},"fld_17":{"fullName"}})
