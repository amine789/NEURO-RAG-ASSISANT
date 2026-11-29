# For each paper, match section headings between PMC's XML (answer key) and
# GROBID's TEI, pick up to 3 matched sections at random (fixed seed), and
# compare the text directly under each heading.
import csv
import random
import re
import xml.etree.ElementTree as ET
from collections import Counter

TEI = "{http://www.tei-c.org/ns/1.0}"
random.seed(0)


def words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def key(title):
    return " ".join(words(re.sub(r"^[\d.\s]+", "", title)))


def pmc_sections(path):
    sections = {}
    for sec in ET.parse(path).getroot().iter("sec"):
        title = sec.find("title")
        if title is None:
            continue
        text = " ".join("".join(p.itertext()) for p in sec.findall("p"))
        if text.strip():
            sections.setdefault(key("".join(title.itertext())), text)
    return sections


def grobid_sections(path):
    sections = {}
    for body in ET.parse(path).getroot().iter(TEI + "body"):
        for div in body.iter(TEI + "div"):
            head = div.find(TEI + "head")
            if head is None:
                continue
            text = " ".join("".join(p.itertext()) for p in div.findall(TEI + "p"))
            if text.strip():
                sections.setdefault(key("".join(head.itertext())), text)
    return sections


def score(a, b):
    a, b = Counter(words(a)), Counter(words(b))
    common = sum((a & b).values())
    return common / max(sum(a.values()), 1), common / max(sum(b.values()), 1)


rows = []
matched_total = pmc_total = 0
for r in csv.DictReader(open("data/candidates.csv", encoding="utf-8")):
    if r["keep"].strip().lower() != "yes":
        continue
    pmcid = r["pmcid"]
    pmc = pmc_sections(f"data/pmc_xml/{pmcid}.pmc.xml")
    grobid = grobid_sections(f"data/tei/{pmcid}.tei.xml")
    matched = sorted(set(pmc) & set(grobid))
    matched_total += len(matched)
    pmc_total += len(pmc)
    for title in random.sample(matched, min(3, len(matched))):
        recall, precision = score(pmc[title], grobid[title])
        rows.append((pmcid, title, recall, precision))
        print(f"{pmcid}  {title[:40]:40}  recall {recall:6.1%}  precision {precision:6.1%}")

print(f"\nheadings found in both: {matched_total} of {pmc_total} PMC headings ({matched_total / pmc_total:.0%})")
print(f"sampled sections: {len(rows)}; recall >= 90%: {sum(r[2] >= 0.9 for r in rows)}; precision >= 90%: {sum(r[3] >= 0.9 for r in rows)}")
print(f"median recall {sorted(r[2] for r in rows)[len(rows) // 2]:.1%}, median precision {sorted(r[3] for r in rows)[len(rows) // 2]:.1%}")
