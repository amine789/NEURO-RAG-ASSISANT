import csv
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

OUT = Path(sys.argv[1])
TEI = "{http://www.tei-c.org/ns/1.0}"


def words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def pmc_words(path):
    root = ET.parse(path).getroot()
    parts = []
    for section in root.findall(".//abstract") + root.findall(".//body"):
        parts += section.iter("p")
        parts += section.iter("title")
    return words(" ".join("".join(p.itertext()) for p in parts))


def grobid_words(path):
    root = ET.parse(path).getroot()
    parts = []
    for section in root.iter(TEI + "abstract"):
        parts += section.iter(TEI + "p")
    for section in root.iter(TEI + "body"):
        parts += section.iter(TEI + "p")
        parts += section.iter(TEI + "head")
        parts += section.iter(TEI + "figDesc")
    return words(" ".join("".join(p.itertext()) for p in parts))


def grobid(pdf, out):
    boundary = "----grobid"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"input\"; filename=\"{pdf.name}\"\r\n"
            "Content-Type: application/pdf\r\n\r\n").encode() + pdf.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request("http://localhost:8070/api/processFulltextDocument", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    out.write_bytes(urllib.request.urlopen(req, timeout=600).read())


rows = []
for r in csv.DictReader(open("data/candidates.csv", encoding="utf-8")):
    if r["keep"].strip().lower() != "yes":
        continue
    pmcid = r["pmcid"]
    pmc, tei = OUT / f"{pmcid}.pmc.xml", OUT / f"{pmcid}.tei.xml"
    if not pmc.exists():
        urllib.request.urlretrieve(r["pdf_url"].rsplit(".pdf", 1)[0] + ".xml", pmc)
    if not tei.exists():
        grobid(Path("data/raw") / f"{pmcid}.pdf", tei)
    a, b = Counter(pmc_words(pmc)), Counter(grobid_words(tei))
    common = sum((a & b).values())
    rows.append((pmcid, sum(a.values()), sum(b.values()), common / max(sum(a.values()), 1), common / max(sum(b.values()), 1)))
    print(f"{pmcid} recall {rows[-1][3]:.1%} precision {rows[-1][4]:.1%}", flush=True)

with open(OUT / "results.csv", "w", newline="") as f:
    csv.writer(f).writerows([("pmcid", "pmc_words", "grobid_words", "recall", "precision")] + rows)
total_pmc = sum(r[1] for r in rows)
print(f"\nALL {len(rows)} papers: median recall {sorted(r[3] for r in rows)[len(rows)//2]:.1%}, "
      f"median precision {sorted(r[4] for r in rows)[len(rows)//2]:.1%}")
print("lowest recall:", [(r[0], f"{r[3]:.0%}") for r in sorted(rows, key=lambda r: r[3])[:5]])
print("lowest precision:", [(r[0], f"{r[4]:.0%}") for r in sorted(rows, key=lambda r: r[4])[:5]])
