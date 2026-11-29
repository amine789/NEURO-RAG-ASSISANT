"""Stage 1, checked: is step2_parse.py's text really the paper's text?

A rebuild of scripts/check_grobid.py, for understanding the workflow.

The idea: PMC publishes every open-access paper twice, as a PDF and as XML written by the
publisher (JATS format). The XML has the exact text, with no layout guessing. So we parse the PDF
our way (GROBID, step2_parse.py) and compare the words with the publisher's XML for the same paper:
  - recall    = share of the publisher's words that we have      -> low means text was LOST
  - precision = share of our words that are in the publisher's   -> low means JUNK was added

    python workflow_RAG/step2_check.py                 # every kept paper: recall and precision, then medians

The publisher's XML is read from the project's data/pmc_xml/ (all 52 papers, saved when the check
was first run), as is GROBID's output (data/tei/).
"""
import csv
import re                                   # splitting text into words
import xml.etree.ElementTree as ET          # both XML formats: GROBID's TEI and the publisher's JATS
from collections import Counter             # word counts, compared like bags of words
from pathlib import Path

HERE = Path(__file__).parent
PROJECT = HERE.parent
CATALOG = PROJECT / "data" / "candidates.csv"          # the 52 kept papers, with their PDF links
TEI_DIR = PROJECT / "data" / "tei"                     # GROBID's output (what step2_parse.py reads)
PMC_DIR = PROJECT / "data" / "pmc_xml"                 # the publisher's XML for the 52 papers (read-only)
TEI = "{http://www.tei-c.org/ns/1.0}"

# the project's own measurements (2026-11-03, ingest spec choice 2), to compare with this script's
PROJECT_MEDIANS = {"recall": 0.978, "precision": 0.959, "both": 37}


def words(text: str) -> list[str]:
    """Splits text into lowercase words and numbers, dropping punctuation and spacing.

    Comparing words, not raw strings, makes the check blind to what doesn't matter for search:
    capitals, line breaks, extra spaces, punctuation, hyphenation marks.
    e.g. words("Ythdf1-KO mice, n = 12.") -> ["ythdf1", "ko", "mice", "n", "12"].
    """
    return re.findall(r"[a-z0-9]+", text.lower())


def score(truth: str, ours: str) -> tuple[float, float]:
    """Recall and precision of our text against the publisher's, word by word, counting repeats.

    Both texts become bags of words (Counter: word -> how many times). The shared part is, for each
    word, the smaller of its two counts (Counter's & operator): if the publisher has "hippocampus"
    40 times and we have it 38 times, 38 are shared.
      recall    = shared / words in the publisher's text
      precision = shared / words in our text
    e.g. truth "the cat sat on the mat" (6 words), ours "the cat sat mat page 3" (6 words):
      shared: the, cat, sat, mat = 4 -> recall 4/6 = 0.67 (lost "on", one "the"),
      precision 4/6 = 0.67 (added "page", "3").
    Word order is ignored: shuffled text would score 100%. So this catches lost and added text,
    not scrambled text or wrong page numbers.

    Returns: (recall, precision), each between 0 and 1; an empty text counts as 1 word to avoid
      dividing by zero.
    """
    a, b = Counter(words(truth)), Counter(words(ours))
    shared = sum((a & b).values())
    return shared / max(sum(a.values()), 1), shared / max(sum(b.values()), 1)


def pmc_xml(pmcid: str) -> ET.Element:
    """The publisher's XML for one paper (the reference), from the project's data/pmc_xml/.

    The project saved all 52 when the check was first run (PMC keeps each paper's XML next to its
    PDF in the open-access bucket, same name with .xml). Read-only here.

    Args: pmcid, e.g. "PMC6226095".
    Returns: the parsed XML's root element (JATS format: <article><front><abstract>, <body>, <back>).
    Raises: FileNotFoundError if the project has no XML for that paper.
    """
    return ET.parse(PMC_DIR / f"{pmcid}.pmc.xml").getroot()


def text_of(elements) -> str:
    """All the text inside a list of XML elements, joined with spaces (nested tags included)."""
    return " ".join("".join(e.itertext()) for e in elements)


# The two XML formats name the same parts of a paper differently. One rule (kept_text) is applied
# to both; only these tag names change. TEI is GROBID's output (namespaced), JATS the publisher's.
FORMATS = {
    "tei": {"abstract": TEI + "abstract", "body": TEI + "body",
            "para": TEI + "p",                                  # a paragraph
            "keep": {TEI + "p", TEI + "head"},                  # paragraphs, section titles
            "figure": {TEI + "figure"},                         # figures and tables
            "caption": TEI + "figDesc"},                        # a figure's whole caption
    "jats": {"abstract": "abstract", "body": "body",
             "para": "p",
             "keep": {"p", "title"},
             "figure": {"fig", "table-wrap"},
             "caption": "caption"},                             # whole caption: its <title> and <p>s
}


def kept_text(root: ET.Element, fmt: str) -> str:
    """The text worth searching in a paper, picked by ONE rule for both formats (step2_parse.py's rule).

    The rule, as kept_elements in step2_parse.py:
      1. abstract: its paragraphs only (TEI <p>, JATS <p>; a JATS abstract's "Background" titles
         are left out, as GROBID's abstract has none);
      2. body, walked depth-first in reading order:
         - a figure or table: only its whole caption (TEI <figDesc>, JATS <caption> with its title
           and paragraphs); labels like "Figure 1", graphics and table cells are left out;
         - a paragraph or a section title (TEI <p>/<head>, JATS <p>/<title>): kept as it is;
         - anything else (a section, a list...): look inside it.
    Everything else (title page, authors, references, acknowledgements) is never visited.
    Applied to GROBID's TEI it gives the same words as step2_parse.py's pages; applied to the
    publisher's JATS it gives the reference. So any difference is GROBID's, not the picking's.

    Args: root, the parsed XML; fmt, "tei" or "jats" (a key of FORMATS).
    Returns: the kept text, pieces joined with spaces.
    """
    tags = FORMATS[fmt]
    kept = []
    for abstract in root.iter(tags["abstract"]):
        kept += abstract.iter(tags["para"])

    def walk(element):
        for child in element:
            if child.tag in tags["figure"]:
                kept.extend(child.iter(tags["caption"]))
            elif child.tag in tags["keep"]:
                kept.append(child)
            else:
                walk(child)

    for body in root.iter(tags["body"]):
        walk(body)
    return text_of(kept)


def kept_papers() -> list[dict]:
    """The catalog's keep=yes rows (pmcid, pdf_url, ...), from the project's data/candidates.csv."""
    with CATALOG.open(newline="", encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r["keep"].strip().lower() == "yes"]


def median(values: list[float]) -> float:
    """The middle value once sorted (for an even count, the upper of the two middle ones)."""
    return sorted(values)[len(values) // 2]


def check_all() -> None:
    """Scores every kept paper: the publisher's text against GROBID's, both picked by kept_text.

    One line per paper, worst recall first; then the medians and the number of papers at or above
    85% on both, next to the numbers recorded on 2026-11-03 (measured with the original, slightly
    asymmetric check, so they are not expected to be identical).
    """
    rows = []
    for row in kept_papers():
        pmcid = row["pmcid"]
        truth = kept_text(pmc_xml(pmcid), "jats")
        ours = kept_text(ET.parse(TEI_DIR / f"{pmcid}.tei.xml").getroot(), "tei")
        rows.append((pmcid, *score(truth, ours)))
    for pmcid, recall, precision in sorted(rows, key=lambda r: r[1]):
        print(f"{pmcid:12} recall {recall:6.1%}  precision {precision:6.1%}")
    med_r, med_p = median([r[1] for r in rows]), median([r[2] for r in rows])
    both = sum(r[1] >= 0.85 and r[2] >= 0.85 for r in rows)
    print(f"\n{len(rows)} papers: median recall {med_r:.1%}, median precision {med_p:.1%}, both >= 85%: {both}")
    print(f"recorded 2026-11-03 (original check): median recall {PROJECT_MEDIANS['recall']:.1%}, "
          f"median precision {PROJECT_MEDIANS['precision']:.1%}, both >= 85%: {PROJECT_MEDIANS['both']}")


if __name__ == "__main__":
    check_all()
