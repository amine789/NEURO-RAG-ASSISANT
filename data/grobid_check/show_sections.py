# Print random matched sections side by side: the heading, then the start of
# the text under it in PMC's XML and in GROBID's TEI, so you can read them.
# Usage: python3 data/grobid_check/show_sections.py [how many] [seed]
import random
import sys

sys.argv += [] if len(sys.argv) > 1 else ["5"]
exec(open("data/grobid_check/compare_sections.py").read().split("rows = []")[0])

n = int(sys.argv[1])
random.seed(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
pairs = []
for r in csv.DictReader(open("data/candidates.csv", encoding="utf-8")):
    if r["keep"].strip().lower() != "yes":
        continue
    pmc = pmc_sections(f"data/pmc_xml/{r['pmcid']}.pmc.xml")
    grobid = grobid_sections(f"data/tei/{r['pmcid']}.tei.xml")
    pairs += [(r["pmcid"], title, pmc[title], grobid[title]) for title in set(pmc) & set(grobid)]

for pmcid, title, a, b in random.sample(pairs, n):
    recall, precision = score(a, b)
    print(f"=== {pmcid} | {title} | recall {recall:.0%} precision {precision:.0%}")
    print("PMC:   ", " ".join(a.split())[:300])
    print("GROBID:", " ".join(b.split())[:300])
    print()
