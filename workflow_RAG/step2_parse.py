"""Stage 1: turn each PDF into clean text, one entry per page, with GROBID.

A rebuild of src/neuro_rag/ingest/parse.py, for understanding the workflow.

GROBID is an open-source tool for scholarly PDFs: it reads the layout and labels every block
(title, abstract, heading, paragraph, figure, reference...), returning TEI XML. We keep only the
abstract, the body's headings and paragraphs, and the figure captions, grouped by page, so later
answers can cite "paper X, page 6".

    docker compose --profile ingest up -d grobid       # only needed for PDFs not parsed before
    python workflow_RAG/step2_parse.py PMC6226095          # parse one paper, print its pages
    python workflow_RAG/step2_parse.py                     # parse every kept paper, as build.py does

Where things are:
  - PDFs: workflow_RAG/data/raw/<pmcid>.pdf (from step1_collect.py), else the project's data/raw/;
  - TEI cache: GROBID's answer is saved to workflow_RAG/data/tei/<pmcid>.tei.xml and reused. The
    project's own GROBID output (data/tei/, all 52 papers) is reused too, read-only, so GROBID
    doesn't have to run again for papers already parsed.
"""
import csv                                  # the catalog of kept papers, for parse_all
import os
import re                                 # collapsing whitespace in the extracted text
import sys
import xml.etree.ElementTree as ET          # reading GROBID's TEI XML
from dataclasses import dataclass           # Page: one page of clean text
from pathlib import Path

import requests                             # the HTTP call to GROBID

HERE = Path(__file__).parent
PROJECT = HERE.parent
RAW_DIRS = [HERE / "data" / "raw", PROJECT / "data" / "raw"]      # where PDFs are looked for, in order
TEI_DIR = HERE / "data" / "tei"                                   # GROBID answers saved by this script
PROJECT_TEI_DIR = PROJECT / "data" / "tei"                        # the project's, reused read-only

GROBID_URL = os.environ.get("GROBID_URL", "http://localhost:8070")   # docker-compose service "grobid"
GROBID_TIMEOUT = 600        # seconds: a long paper on the CRF image can take a minute or more

# TEI elements live in this XML namespace: ElementTree names them "{namespace}tag", e.g. TEI + "p"
TEI = "{http://www.tei-c.org/ns/1.0}"


@dataclass(frozen=True)
class Page:
    """One page of a paper, as clean text.

    pmcid: the paper, e.g. "PMC6226095"; page: the PDF page number, from GROBID's coordinates;
    text: everything kept on that page (abstract, headings, paragraphs, captions), joined with
    single spaces, e.g. "The discovery of reversible RNA methylation ...".
    frozen=True: a page is never changed after it is made.
    """
    pmcid: str
    page: int
    text: str


def grobid_tei(pmcid: str) -> Path:
    """Returns the path of the paper's TEI XML, calling GROBID only if no saved copy exists.

    Steps, stopping at the first that works:
      1. workflow_RAG/data/tei/<pmcid>.tei.xml exists and isn't empty -> reuse it;
      2. the project's data/tei/<pmcid>.tei.xml exists and isn't empty -> reuse it (read-only);
      3. otherwise find <pmcid>.pdf in RAW_DIRS and POST it to GROBID's
         /api/processFulltextDocument as a multipart upload (the file in the field "input"), with
         teiCoordinates = p, head, figure: GROBID then adds coords="page,x,y,w,h;..." to every
         paragraph, heading and figure, which is how each piece of text gets its page.
         The reply (TEI XML text) is saved to workflow_RAG/data/tei/<pmcid>.tei.xml and its path
         returned, so the next run skips GROBID.
    Why cache: GROBID is the slowest step (seconds to a minute per paper on the CPU image), and
    re-parsing would give the same text anyway.

    Args: pmcid, e.g. "PMC6226095".
    Returns: e.g. Path("data/tei/PMC6226095.tei.xml").
    Raises: FileNotFoundError if there is no saved TEI and no PDF; RuntimeError if GROBID answers
      with anything but 200 (e.g. a PDF it can't read), with its status and the start of its reply;
      requests.RequestException if GROBID isn't running (connection refused) or times out.
    """
    for tei in (TEI_DIR / f"{pmcid}.tei.xml", PROJECT_TEI_DIR / f"{pmcid}.tei.xml"):
        if tei.exists() and tei.stat().st_size > 0:
            return tei

    pdf = next((d / f"{pmcid}.pdf" for d in RAW_DIRS if (d / f"{pmcid}.pdf").exists()), None)
    if pdf is None:
        raise FileNotFoundError(f"no TEI and no PDF for {pmcid} in {[str(d) for d in RAW_DIRS]}")
    with open(pdf, "rb") as f:
        response = requests.post(
            f"{GROBID_URL}/api/processFulltextDocument",
            files={"input": f},
            data={"teiCoordinates": ["p", "head", "figure"]},
            timeout=GROBID_TIMEOUT,
        )
    if response.status_code != 200:
        raise RuntimeError(f"GROBID returned {response.status_code} for {pdf.name}: {response.text[:100]}")
    TEI_DIR.mkdir(parents=True, exist_ok=True)
    tei = TEI_DIR / f"{pmcid}.tei.xml"
    tei.write_text(response.text, encoding="utf-8")
    return tei


def kept_elements(root: ET.Element) -> list[tuple[ET.Element, str | None]]:
    """Picks the pieces of the paper worth searching, in reading order, each with its coordinates.

    A TEI document is <teiHeader> (title, authors, affiliations, abstract), <text><body> (the paper)
    and <text><back> (references, acknowledgements, funding). Kept:
      1. every <p> inside <abstract> (abstracts are in the header);
      2. walking <body> depth-first, in order:
         - <head> (a section heading, e.g. "Results") and <p> (a paragraph): kept as they are;
         - <figure>: only its caption, <figDesc>, kept, with the figure's coordinates (figDesc has
           none of its own); the figure's label and graphic reference are not text worth searching;
         - anything else (a <div> section, possibly nested): look inside it.
    Dropped by never being visited: the title page, authors, affiliations, the reference list, the
    acknowledgements, funding statements: everything in <teiHeader> except the abstract, and all of
    <back>. No rule deletes anything.

    Args: root, the parsed TEI document (ET.parse(path).getroot()).
    Returns: (element, coords) pairs in reading order; coords is the element's "coords" attribute,
      e.g. "2,150.00,526.08,338.29,9.00;2,492.29,...", or None when GROBID gave none.
    """
    kept = []
    for abstract in root.iter(TEI + "abstract"):
        kept += [(p, p.get("coords")) for p in abstract.iter(TEI + "p")]

    def walk(element):
        for child in element:
            if child.tag == TEI + "figure":
                kept.extend((caption, child.get("coords")) for caption in child.iter(TEI + "figDesc"))
            elif child.tag in (TEI + "p", TEI + "head"):
                kept.append((child, child.get("coords")))
            else:
                walk(child)                              # a <div> or other container: go inside

    for body in root.iter(TEI + "body"):
        walk(body)
    return kept


def tei_pages(tei: Path, pmcid: str) -> list[Page]:
    """Reads a TEI file and returns its kept text grouped by PDF page, in page order.

    Steps:
      1. Parse the XML and take kept_elements (abstract, headings, paragraphs, captions).
      2. For each piece, in reading order:
         - its page: the first number of its coordinates, "2,150.00,526.08,..." -> 2. A paragraph
           has one box per line ("...;3,90.0,72.4,..."), but only the first box is read, so a
           paragraph running from page 2 to page 3 is filed under page 2, where it starts;
         - no coordinates: it keeps the page of the piece before it (page 1 at the very start);
         - its text: all text inside, including nested tags such as <ref> (so a superscript GROBID
           mistook for a citation stays in: "m 6 A"), whitespace collapsed to single spaces;
         - empty text is skipped.
      3. Pieces on the same page are joined with spaces into one Page; pages with no kept text
         don't appear at all (a page of only references or a full-page image has none).

    Args: tei, the TEI file (from grobid_tei); pmcid, the paper id to put on every page.
    Returns: e.g. [Page("PMC6226095", 1, "Users may view, print ..."), Page("PMC6226095", 2,
      "Main text: The discovery of reversible RNA methylation ..."), ...], sorted by page.
    Raises: xml.etree.ElementTree.ParseError if the file is not valid XML.
    """
    texts = {}                                            # page number -> list of texts, in order
    page = 1
    for element, coords in kept_elements(ET.parse(tei).getroot()):
        if coords:
            page = int(coords.split(",")[0])
        text = re.sub(r"\s+", " ", "".join(element.itertext())).strip()
        if text:
            texts.setdefault(page, []).append(text)
    return [Page(pmcid, number, " ".join(parts)) for number, parts in sorted(texts.items())]


def parse(pmcid: str) -> list[Page]:
    """The whole stage for one paper: GROBID's TEI (cached or fresh), then its pages of clean text.

    Raises: ValueError if the paper yields no text at all (GROBID couldn't read it), plus anything
      grobid_tei raises. A caller building many papers can catch these, print them and go on.
    """
    pages = tei_pages(grobid_tei(pmcid), pmcid)
    if not pages:
        raise ValueError(f"no text in {pmcid}")
    return pages


def kept_ids() -> list[str]:
    """The pmcids to parse: keep=yes rows of workflow_RAG/data/candidates.csv if step1_collect.py made one,
    else of the project's data/candidates.csv (the 52 papers). In file order."""
    catalog = HERE / "data" / "candidates.csv"
    if not catalog.exists():
        catalog = PROJECT / "data" / "candidates.csv"
    with catalog.open(newline="", encoding="utf-8") as f:
        return [r["pmcid"] for r in csv.DictReader(f) if r["keep"].strip().lower() == "yes"]


def parse_all() -> list[Page]:
    """Parses every kept paper, one after another, as the project's build.py does.

    Each paper goes through parse() (cached TEI, else GROBID). A paper that fails (no PDF, GROBID
    refuses it, no text) is printed and skipped, so one bad file doesn't stop the run. Sequential:
    GROBID gets one PDF at a time.
    Returns: all pages of all papers, e.g. 628 pages for the project's 52 papers.
    """
    ids = kept_ids()
    pages, failed = [], []
    for i, pmcid in enumerate(ids, start=1):
        try:
            paper = parse(pmcid)
        except (FileNotFoundError, RuntimeError, ValueError, requests.RequestException) as e:
            failed.append(pmcid)
            print(f"[{i}/{len(ids)}] {pmcid}: skipped, {e}")
            continue
        pages += paper
        print(f"[{i}/{len(ids)}] {pmcid}: {len(paper)} pages")
    print(f"parsed {len(ids) - len(failed)} papers, {len(pages)} pages; skipped {len(failed)}: {failed or '-'}")
    return pages


def main() -> None:
    """With a pmcid, parses that paper and prints each page; with none, parses every kept paper.

    e.g. python workflow_RAG/step2_parse.py PMC6226095 prints the number of pages with text, then one
    line per page: its number, its length in characters, and its first 80 characters;
    python workflow_RAG/step2_parse.py prints one line per paper and the totals.
    """
    if len(sys.argv) == 1:
        parse_all()
        return
    pages = parse(sys.argv[1])
    print(f"{sys.argv[1]}: {len(pages)} pages with text, {sum(len(p.text) for p in pages):,} characters")
    for p in pages:
        print(f"  page {p.page:>3}  {len(p.text):>6} chars  {p.text[:80]}")


if __name__ == "__main__":
    main()
