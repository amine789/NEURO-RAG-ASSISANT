import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter


def words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def pmc_words(path):
    root = ET.parse(path).getroot()
    parts = root.findall(".//abstract") + root.findall(".//body")
    return words(" ".join("".join(p.itertext()) for p in parts))


def grobid_words(path):
    ns = {"t": "http://www.tei-c.org/ns/1.0"}
    root = ET.parse(path).getroot()
    parts = root.findall(".//t:abstract", ns) + root.findall(".//t:body", ns)
    return words(" ".join("".join(p.itertext()) for p in parts))


pmc, grobid = Counter(pmc_words(sys.argv[1])), Counter(grobid_words(sys.argv[2]))
common = sum((pmc & grobid).values())
print(f"PMC words: {sum(pmc.values())}, GROBID words: {sum(grobid.values())}")
print(f"recall (PMC words GROBID found): {common / sum(pmc.values()):.1%}")
print(f"precision (GROBID words that are in PMC): {common / sum(grobid.values()):.1%}")
print("most missed:", (pmc - grobid).most_common(8))
print("most extra:", (grobid - pmc).most_common(8))
