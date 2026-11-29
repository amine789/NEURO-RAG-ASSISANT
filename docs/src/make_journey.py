"""Builds docs/understanding-neuro-rag.pdf: the 11-stage walkthrough of how Neuro-RAG works.

    python docs/src/make_journey.py docs/understanding-neuro-rag.pdf

Local only (gitignored), like architecture-decisions.pdf. Needs reportlab; macOS fonts.
"""
import sys

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.fonts import addMapping
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (CondPageBreak, KeepTogether, PageBreak, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

F = "/System/Library/Fonts/Supplemental/"
pdfmetrics.registerFont(TTFont("Mono", F + "Courier New.ttf"))
pdfmetrics.registerFont(TTFont("Mono-Bold", F + "Courier New Bold.ttf"))
addMapping("Mono", 0, 0, "Mono"); addMapping("Mono", 1, 0, "Mono-Bold")

OUT = sys.argv[1]
ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Heading1"], fontSize=20, spaceAfter=10, textColor=colors.HexColor("#1f2937"))
H2 = ParagraphStyle("H2", parent=ss["Heading2"], fontSize=15, spaceBefore=6, spaceAfter=6,
                    textColor=colors.HexColor("#1d4ed8"))
H3 = ParagraphStyle("H3", parent=ss["Heading3"], fontSize=11.5, spaceBefore=9, spaceAfter=3,
                    textColor=colors.HexColor("#111827"))
B = ParagraphStyle("B", parent=ss["BodyText"], fontSize=10, leading=14, alignment=TA_LEFT)
SMALL = ParagraphStyle("S", parent=B, fontSize=9, leading=12, textColor=colors.HexColor("#4b5563"))
CODE = ParagraphStyle("C", fontName="Mono-Bold", fontSize=8.4, leading=11, textColor=colors.black)
CELL = ParagraphStyle("cell", parent=B, fontSize=9, leading=12)
ONE = ParagraphStyle("one", parent=B, fontSize=10.5, leading=14.5, backColor=colors.HexColor("#f0f9ff"),
                     borderPadding=6, textColor=colors.HexColor("#0c4a6e"), spaceAfter=8)

story = []


def p(text, style=B):
    story.append(Paragraph(text, style))


def bullets(items):
    for it in items:
        story.append(Paragraph(it, B, bulletText="•"))
    story.append(Spacer(1, 4))


def code(text):
    t = Table([[Preformatted(text.strip("\n"), CODE)]], colWidths=[16.5 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#eef2f7")),
                           ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#94a3b8")),
                           ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                           ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story.append(t)
    story.append(Spacer(1, 6))


def table(rows, widths):
    t = Table([[Paragraph(c, CELL) for c in r] for r in rows], colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e7eb")),
                           ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9ca3af")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5)]))
    story.append(t)
    story.append(Spacer(1, 8))


def stage(n, title, one_line, status):
    story.append(PageBreak())
    p(f"Stage {n}. {title}", H2)
    p(f"<i>{status}</i>", SMALL)
    p(one_line, ONE)


def quiz(items):
    story.append(CondPageBreak(4.5 * cm))       # keep the heading with its questions
    p("Check yourself: can you answer these?", H3)
    for it in items:
        story.append(Paragraph(it, B, bulletText="?"))
    story.append(Spacer(1, 4))


# ---------------------------------------------------------------- cover
p("Understanding Neuro-RAG, stage by stage", H1)
p("A walkthrough of the whole system, from the raw PDFs to the cost of one production question: what "
  "each stage does, the code that does it, why it is built that way, the numbers it produced, and how "
  "to re-check each number yourself. Written to be read alongside the code. Numbers come from "
  "docs/specs/*/validation.md. Started 2026-11-25.", SMALL)
p("The pipeline in one picture", H3)
code("""OFFLINE (once)
  52 PDFs --GROBID--> clean text per page --chunk--> 4,313 chunks --embed--> Qdrant
  (stage 1)                                (stage 2)              (stage 3)

ONLINE (every question)
  question --on-topic?--> retrieve --grade--> answer with citations
           (stage 10)     (stages 4, 7)  (8)    (stage 5)
                              ^          |weak
                              |-rewrite--|  then web, then fallback   (stage 9)

MEASURED BY
  the eval: 50 questions, judged by Claude          (stage 6)
  cost and latency of one production question       (stage 11)""")
p("The 11 stages", H3)
table([
    ["#", "Stage", "Main file", "Headline number"],
    ["1", "PDF to clean text", "ingest/parse.py", "52 papers, 628 pages"],
    ["2", "Chunking", "ingest/chunk.py", "4,313 chunks of at most 200 tokens"],
    ["3", "Indexing", "ingest/index.py, build.py", "dense (384) + BM25 vectors, built in 212 s"],
    ["4", "Search", "retrieval/search.py", "dense page@5 24/36 vs hybrid 23/36"],
    ["5", "Cited answer", "generation/answer.py", "about $0.003 an answer"],
    ["6", "The eval", "eval/run.py, judge.py, report.py", "baseline correctness 0.67"],
    ["7", "The reranker", "retrieval/search.py (rerank=)", "correctness 0.67 to 0.78"],
    ["8", "The grader", "crag/graders.py, scripts/", "Jev, 0.86 accuracy vs a jury"],
    ["9", "The corrective loop", "crag/loop.py, api/app.py", "0.769 to 0.792 over 3 repeats"],
    ["10", "The on-topic check", "crag/graders.py on_topic", "0 false declines on 90 questions"],
    ["11", "Production cost and latency", "(computed from the eval paths)", "about $0.003 a question + web"],
], [0.8 * cm, 4 * cm, 5.4 * cm, 6.3 * cm])
p("How to use this document: read one stage, open its file, run its re-check command, then answer its "
  "questions out loud. A stage is understood when you could rebuild it from memory and defend its numbers.",
  SMALL)

# ---------------------------------------------------------------- 1
stage(1, "From PDF to clean text", "A raw PDF mixes the science with running headers, page numbers, "
      "author lists and references. GROBID splits the paper into labelled parts; we keep only the "
      "abstract, the body and the figure captions, grouped by the page they sit on.",
      "In progress (started 2026-11-25).")
p("Step 0: where the 52 papers came from (scripts/collect_corpus.py, first commit 86df20e)", H3)
p("The script was written in September 2026, before v2, and removed from the tree when v2 restarted; it "
  "is still in git history (git show 86df20e:scripts/collect_corpus.py). It has two phases with a human "
  "check in between:")
code("""python scripts/collect_corpus.py search     # -> data/candidates.csv
(open the CSV, set keep=no on off-topic rows)
python scripts/collect_corpus.py download   # keep=yes rows -> data/raw/PMCxxxx.pdf""")
bullets([
    "<b>search</b>: NCBI E-utilities (esearch.fcgi, db=pmc) with the query <b>hippocampus[title] AND "
    "memory[title] AND \"open access\"[filter] NOT review[title]</b>, the 70 most relevant hits.",
    "For each hit, the <b>PMC Open Access bucket on AWS S3</b> (pmc-oa-opendata) is asked for the "
    "article's metadata JSON (latest version): title, citation, licence, PDF link and MD5 checksum. "
    "Skipped: not in the open-access bucket, <b>retracted</b>, or no PDF.",
    "That gave <b>66 candidates</b> in data/candidates.csv. A human read them and set <b>keep=no on 14</b>: "
    "<b>52 kept</b>. 4 of the 14 list no licence; the reason for each of the others was not written "
    "down (the workflow says \"off-topic rows\").",
    "<b>download</b>: each kept PDF is fetched from S3 and saved only if its <b>MD5 matches</b> the "
    "metadata's checksum (no corrupted or swapped files).",
])
table([
    ["Licence of the 52 kept papers", "Count", "Meaning"],
    ["CC BY", "32", "reuse with attribution"],
    ["CC BY-NC", "9", "non-commercial"],
    ["CC BY-NC-ND", "8", "non-commercial, no derivatives"],
    ["TDM", "2", "text-and-data-mining allowed"],
    ["CC BY-NC-SA", "1", "non-commercial, share alike"],
], [5.5 * cm, 2 * cm, 9 * cm])
bullets([
    "<b>Why this route:</b> open-access only, so the texts can be processed and quoted; the licence travels "
    "with every chunk, and each answer links to the paper's PMC page. \"[title]\" in the query keeps the "
    "corpus on hippocampus <i>and</i> memory, not every paper mentioning them. Reviews are excluded so "
    "answers rest on primary findings.",
    "<b>The catalog is the only source</b> of title, citation and licence (never the PDF's own metadata).",
])
p("Step 1: what GROBID is", H3)
bullets([
    "<b>GROBID</b> (GeneRation Of BIbliographic Data) is an open-source tool built for scholarly PDFs. It "
    "reads the PDF's layout (fonts, positions, blocks) and uses trained <b>CRF</b> sequence models "
    "(conditional random fields) to label each block: title, author, abstract, section heading, "
    "paragraph, figure, table, reference...",
    "Its output is <b>TEI XML</b> (Text Encoding Initiative), a standard format for structured text: the "
    "paper becomes &lt;teiHeader&gt; (metadata, abstract), &lt;body&gt; (sections, paragraphs, figures) "
    "and &lt;back&gt; (references, acknowledgements).",
    "Run locally in Docker (docker-compose service grobid, profile ingest): image "
    "<b>grobid/grobid:0.9.1-crf</b>, 0.5 GB, CPU only. The \"full\" image (14.8 GB) adds deep-learning "
    "models and wants a GPU; the CRF one was enough.",
])
p("Why GROBID replaced hand-written rules (ingest choice 2)", H3)
bullets([
    "The first v3 version read plain text with PyMuPDF and removed headers, page numbers and references "
    "with regexes. A scan of the 52 papers (2026-11-02) showed the rules guessed at layout: figure legends "
    "lost in about 10 papers, back matter kept in 42.",
    "GROBID tags each part instead, so dropping is \"don't visit that tag\", not a guess.",
])
p("How good is GROBID's text? Measured, not assumed", H3)
bullets([
    "PMC also publishes each article as XML written by the publisher. scripts/check_grobid.py (and "
    "data/grobid_check/) compared GROBID's abstract, body and captions with PMC's own XML for the same "
    "52 papers, by word counts.",
    "<b>Median recall 97.8%</b> (GROBID's text has nearly all of PMC's words) and <b>median precision "
    "95.9%</b> (nearly all GROBID's words are real paper text); 37 of 52 papers at or above 85% on both.",
    "<b>Known faults, kept and recorded:</b> PMC5053807 recall 47%; PMC5406700 precision 66%; in "
    "PMC6226095 the superscript in \"m<super>6</super>A\" was read as a citation number, so the text says "
    "\"m 6 A\", and its abstract is the PMC licence notice. All 52 papers were kept; the eval decides "
    "whether the weakest need more work.",
])
p("A real TEI excerpt (data/tei/PMC6226095.tei.xml)", H3)
code("""<body>
 <div><head coords="2,90.00,504.29,55.82,11.10">Main text:</head>
  <p coords="2,150.00,526.08,338.29,9.00;2,492.29,526.08,...">The discovery of reversible
     RNA methylation ... mapping of m <ref type="bibr" target="#b5">6</ref> A has sparked ...""")
bullets([
    "coords = <b>page, x, y, width, height</b> of one line box; one box per line, separated by \";\". "
    "The code reads only the first number of the first box: this paragraph is on page 2.",
    "The &lt;ref&gt; is GROBID mistaking the superscript 6 for a citation; itertext() keeps its text, "
    "hence \"m 6 A\". Claude repairs it when answering, but BM25 cannot match \"m6A\" to it.",
    "The references (&lt;listBibl&gt;) are in &lt;back&gt;, after the body: never visited.",
])
p("Step 2: what the code does with GROBID's output (src/neuro_rag/ingest/parse.py)", H3)
bullets([
    "<b>Pick the papers</b> (catalog.py): data/candidates.csv lists candidate papers; only rows with "
    "keep=yes are used, and only if data/raw/&lt;pmcid&gt;.pdf exists. The catalog also gives each paper "
    "its title, citation and licence, which travel with every chunk.",
    "<b>grobid_tei(path)</b>: POST the PDF to GROBID's /api/processFulltextDocument, asking for "
    "coordinates on paragraphs, headings and figures (teiCoordinates). The answer is TEI XML, saved to "
    "data/tei/&lt;pmcid&gt;.tei.xml and reused on later runs, so GROBID runs once per paper.",
    "<b>kept_elements(root)</b>: walk only &lt;abstract&gt; and &lt;body&gt;; keep &lt;p&gt; and "
    "&lt;head&gt;, and for &lt;figure&gt; keep only its caption (&lt;figDesc&gt;). Everything else is "
    "dropped by never being visited: references, headers, footers, affiliations, funding.",
    "<b>tei_pages(tei, pmcid)</b>: each kept element's coordinates start with its page "
    "(coords=\"6,...\" means page 6); whitespace is collapsed; texts are grouped into one "
    "Page(pmcid, page, text) per page. An element without coordinates takes the previous element's page.",
    "<b>parse_pdf</b> raises ParseError if a paper yields no text; build.py prints it and carries on.",
])
code("""for element, coords in kept_elements(root):
    if coords:
        page = int(coords.split(",")[0])          # "6,72.0,90.1,..." -> page 6
    text = re.sub(r"\\s+", " ", "".join(element.itertext())).strip()
    if text:
        texts.setdefault(page, []).append(text)""")
p("Why it is built this way", H3)
bullets([
    "<b>GROBID instead of plain text extraction:</b> v3 started with page-by-page text extraction and "
    "cleaning rules (642 pages, 4,431 chunks). GROBID, built for scientific papers, replaced it on "
    "2026-11-03: it knows what a reference list or an affiliation is, so the rules disappeared. Result: "
    "628 pages, 4,313 chunks, less noise.",
    "<b>Pages are kept</b> because the answer cites paper <i>and page</i>: a reader can open the PDF at "
    "page 6. That decision runs through the whole system.",
    "<b>Figure captions are kept</b>: in neuroscience papers they often state the result in one sentence.",
])
p("Numbers", H3)
bullets(["52 papers, 628 pages (pages with kept text), parsed by GROBID 0.9.1 in Docker."])
p("Re-check it yourself", H3)
code("""python -c "from pathlib import Path; from neuro_rag.ingest.parse import tei_pages;
p = tei_pages(Path('data/tei/PMC6226095.tei.xml'), 'PMC6226095');
print(len(p), 'pages'); print(p[5].page, p[5].text[:300])"
# then open the PDF at that page and compare""")
p("Rebuilt in workflow_RAG/", H3)
bullets([
    "<b>step1_collect.py</b>: search (NCBI E-utilities + the S3 metadata) and download (MD5-checked), "
    "writing only under workflow_RAG/data/.",
    "<b>step2_parse.py</b>: grobid_tei (cache, else GROBID), kept_elements, tei_pages, parse; reuses the "
    "project's data/tei/ read-only. <b>Checked: identical pages to the project's parser on 52/52 papers "
    "(628 pages).</b>",
    "<b>step2_check.py</b>, the quality check rebuilt from scripts/check_grobid.py: GROBID's words against "
    "PMC's publisher XML (JATS, downloaded next to the PDF). Recall = share of the real paper's words we "
    "kept (lost text); precision = share of our words that are real paper text (junk added); bags of "
    "words, so order and page numbers are not checked. <b>Reproduced exactly (2026-11-26): median recall "
    "97.8%, median precision 95.9%, 37/52 papers at or above 85% on both</b>, the numbers recorded on "
    "2026-11-03. Worst recall: PMC5053807 47.1% (then 78\u201383% for five papers).",
    "<b>Made symmetric (2026-11-27), at the user's point that both texts must be picked the same way.</b> "
    "The original check had two asymmetries: GROBID's side took every &lt;p&gt; in the body (also any "
    "inside a figure, which the pipeline skips), and the publisher's side took table footnotes and the "
    "abstract's title. The symmetric version picks the publisher's text with the same rule as "
    "kept_elements (abstract paragraphs; body titles and paragraphs; only captions of figures and "
    "tables) and takes ours <b>exactly as step2_parse.py outputs it</b>. Result: <b>median recall 98.5%, "
    "median precision 95.4%, 42/52 papers at or above 85% on both</b> (original method: 97.8% / 95.9% / "
    "37). One function, kept_text, now picks the text from both XML formats with the same rule (only tag "
    "names differ), including whole captions (title and paragraphs) on both sides; on GROBID's side it "
    "gives exactly step2_parse.py's words (checked on 52/52). Same picture, measured on the text that is "
    "really chunked.",
    "<b>One paper in detail</b> (python workflow_RAG/step2_check.py PMC6226095): recall 96.9%, precision "
    "88.5%. Lost: \u201cm6a\u201d 72 times; added: \u201cm\u201d 73, \u201c6\u201d 73, \u201ca\u201d 75: "
    "the m6A split, measured. Also added: \u201cfigure\u201d 16 and single letters (panel labels a, d, e, "
    "f, h) from the captions.",
])
quiz(["Why does GROBID's output need coordinates?",
      "How are the references removed, if no code ever deletes them?",
      "What page does a paragraph without coordinates get, and could that be wrong?",
      "Why did v3 move from text extraction to GROBID, and what changed in the numbers?"])

# ---------------------------------------------------------------- 2
stage(2, "Chunking", "Each page's text is cut into sentences, and sentences are packed into chunks of at "
      "most 200 tokens, with the last short sentence repeated at the start of the next chunk so an idea "
      "split across two chunks is not lost.", "Rebuilt and checked on 2026-11-27.")
p("What the code does (src/neuro_rag/ingest/chunk.py)", H3)
bullets([
    "<b>TokenCounter</b>: counts tokens with the <b>embedding model's own tokenizer</b> "
    "(all-MiniLM-L6-v2), so “200 tokens” means 200 tokens to the model that embeds the chunk.",
    "<b>split_sentences</b>: splits after . ! or ? followed by whitespace.",
    "<b>make_units</b>: a sentence of at most 200 tokens is one unit; a longer one is cut into word "
    "pieces of at most 200 tokens.",
    "<b>pack_units</b>: adds units to the current chunk until the next would pass 200 tokens; then the "
    "chunk is closed, and its last unit is carried into the next chunk if it is at most 50 tokens "
    "(the overlap) and still fits.",
    "<b>chunk_page</b>: one Page becomes Chunk(chunk_id, pmcid, page, text) objects, with ids like "
    "<b>PMC6226095-p6-c1</b> (paper, page, chunk number). Chunks never cross a page boundary.",
])
p("Why it is built this way", H3)
bullets([
    "<b>200 tokens</b>: MiniLM reads at most 256 tokens and silently truncates the rest, so 200 leaves "
    "room; small chunks also make citations precise.",
    "<b>Sentence packing, not fixed windows</b>: a chunk never starts or ends mid-sentence.",
    "<b>Within a page</b>: each chunk keeps exactly one page number, so its citation is exact.",
    "<b>Readable ids</b>: PMC6226095-p6-c1 says where a chunk comes from at a glance; the Qdrant point "
    "id is a UUID derived from it (stage 3), so a rebuild gives the same ids.",
])
p("Numbers", H3)
bullets(["628 pages became <b>4,313 chunks</b> (IN-14, 2026-11-03)."])
p("Re-check it yourself", H3)
code("""python -c "from pathlib import Path; from neuro_rag.ingest.parse import tei_pages;
from neuro_rag.ingest.chunk import chunk_page, TokenCounter; c = TokenCounter();
pg = tei_pages(Path('data/tei/PMC6226095.tei.xml'), 'PMC6226095')[5];
[print(ch.chunk_id, c(ch.text), ch.text[:80]) for ch in chunk_page(pg, c)]\"""")
p("Rebuilt in workflow_RAG/step3_chunk.py (2026-11-27)", H3)
bullets([
    "TokenCounter, split_sentences, make_units, pack_units, chunk_page, main. Real tokens: "
    "\u201chippocampus\u201d = 4 (hip ##po ##camp ##us), \u201cYthdf1-KO mice show impaired LTP\u201d = 11.",
    "split_sentences also splits \u201cFig. 2\u201d and \u201cet al. 2015\u201d: accepted, since packing "
    "rejoins the pieces and a wrong split only moves a chunk boundary.",
    "<b>Checked: 52 papers, 628 pages, 4,313 chunks, largest 200 tokens; identical chunks (ids and text) "
    "to the project's chunker on 628/628 pages.</b>",
    "A visible side effect: a chunk can start mid-reference, e.g. PMC6226095-p3-c1 begins "
    "\u201c2c-d). Moreover...\u201d, because \u201cFig. 2c-d\u201d was split at \u201cFig.\u201d.",
])
quiz(["Why count tokens with MiniLM's tokenizer and not by words?",
      "What happens to a 350-token sentence?",
      "When is the last sentence repeated in the next chunk, and when not?",
      "Why can a chunk never contain text from two pages?"])

# ---------------------------------------------------------------- 3
stage(3, "Indexing: vectors in Qdrant", "Every chunk gets two vectors: a dense one (384 numbers that "
      "capture meaning) and a sparse BM25 one (which words it contains, weighted by rarity). Both are "
      "stored in Qdrant with the chunk's text, paper, page, title and citation.", "Rebuilt and checked on 2026-11-28.")
p("What the code does (src/neuro_rag/ingest/index.py, build.py)", H3)
bullets([
    "<b>recreate_collection</b>: deletes and recreates the collection “papers” with a dense "
    "vector (size 384, cosine distance) and a sparse vector “bm25” with an IDF modifier "
    "(Qdrant weights rare words up).",
    "<b>write_chunks</b>: in batches of 64, embeds the texts with <b>all-MiniLM-L6-v2</b> (fastembed) "
    "and with <b>Qdrant/bm25</b>, and upserts one point per chunk.",
    "<b>Payload</b> (stored with each point): chunk_id, pmcid, page, title, citation, license, text. "
    "Search returns these, so the answer can cite without a second lookup.",
    "<b>point_id</b> = uuid5(chunk_id): the same chunk always gets the same id (IN-11 checks a rebuild "
    "gives identical chunks and ids).",
    "<b>build</b>: parse, chunk, index, then checks that Qdrant holds exactly as many points as chunks.",
])
p("Why it is built this way", H3)
bullets([
    "<b>Both vectors stored</b> so dense and hybrid search (stage 4) can be compared on the same index.",
    "<b>A small embedding model</b> (MiniLM, 384 dims) runs on a CPU, in the API container, at no cost.",
    "<b>Deterministic ids</b>: rebuilding never duplicates points, and results are comparable over time.",
])
p("Numbers", H3)
bullets(["“built 52 papers, 628 pages, 4313 chunks into “papers” in 211.8 s” (laptop CPU)."])
p("Re-check it yourself", H3)
code("""docker compose --profile ingest up -d      # Qdrant + GROBID
python -m neuro_rag.ingest.build            # prints the papers / pages / chunks line
curl -s localhost:6333/collections/papers | python -m json.tool | grep points_count""")
p("Rebuilt in workflow_RAG/step4_index.py (2026-11-28)", H3)
bullets([
    "point_id, recreate_collection, load_catalog, write_chunks, main: parse_all (stage 1) -> chunk_page "
    "(stage 2) -> embed and upsert in batches of 64 -> count check -> report line.",
    "Writes to its own collection <b>papers_workflow</b>, never the project's <b>papers</b>.",
    "Qdrant from workflow_RAG/docker-compose.yml: the official image qdrant/qdrant:v1.19.1, pulled, not "
    "built; data kept in the named volume qdrant_storage.",
    "<b>Checked: papers_workflow holds 4,313 points, exactly the 4,313 chunks of stage 2.</b>",
])
quiz(["What is the difference between what a dense vector and a BM25 vector capture?",
      "Why is the payload stored with the vectors?",
      "What would go wrong if point ids were random?"])

# ---------------------------------------------------------------- 4
stage(4, "Search: dense vs hybrid", "The question is embedded the same way and the 5 nearest chunks "
      "come back. Hybrid search (dense plus BM25, fused by rank) was compared and lost by one page, so "
      "dense is the default.", "To walk through.")
p("What the code does (src/neuro_rag/retrieval/search.py)", H3)
bullets([
    "<b>Dense</b>: embed the question with MiniLM; Qdrant returns the 5 points with the highest cosine "
    "similarity.",
    "<b>Hybrid</b>: two prefetches of 20 (dense and BM25), fused with <b>Reciprocal Rank Fusion</b>: "
    "each chunk scores the sum of 1/(rank + constant) over both lists, so chunks high in both win.",
    "Each point becomes a <b>Hit</b>(chunk_id, pmcid, page, title, citation, license, text, score, url); "
    "url is empty for papers (it is used for web hits, stage 9).",
    "With rerank= (stage 7) it fetches 20 instead of 5 and keeps the reranker's best 5.",
])
p("Rebuilt in workflow_RAG/step5_search.py (2026-11-28)", H3)
bullets([
    "Hit, search (dense / hybrid, no reranker), main: prints both top-5 lists for one question.",
    "<b>RRF in Qdrant</b>: each list adds 1/(rank+1), rank from 1 (1st = 0.5, 2nd = 0.333): Qdrant's "
    "constant is 2 with ranks from 0, not the textbook 60. Read off the scores below.",
    "\u201cYthdf1 and memory\u201d: all 10 hits from PMC6226095 (the only Ythdf1 paper). Dense scores are "
    "flat, 0.496-0.521: MiniLM barely ranks them. Hybrid's top: p4-c3 (1st in BM25, 11th in dense, 0.583) "
    "and p4-c4 (2nd in BM25, 0.400): the chunks with both \u201cYthdf1\u201d and memory results.",
])
p("How it was measured (SE-11, scripts/compare_search.py)", H3)
table([
    ["36 English questions with expected sources", "Dense", "Hybrid"],
    ["paper@5: the expected paper is in the top 5", "<b>32/36</b>", "30/36"],
    ["page@5: the expected page is in the top 5", "<b>24/36</b>", "23/36"],
    ["4 multilingual questions (page@5)", "0/4", "0/4"],
], [9 * cm, 3.5 * cm, 4 * cm])
bullets([
    "Hybrid found q06, q11, q21 that dense missed; dense found q04, q22, q30, q33. Hybrid lost the "
    "casual and misspelt ones: BM25 matches words, and typos are not the papers' words.",
    "Multilingual: 0/4 for both. MiniLM is English-only, which is why the rewrite (stage 9) translates.",
])
p("Re-check it yourself", H3)
code("""python -m neuro_rag.retrieval.search "How do place cells encode location?"
python -m neuro_rag.retrieval.search --hybrid "How do place cells encode location?"
python scripts/compare_search.py           # the full comparison""")
quiz(["What is cosine similarity measuring here?",
      "How does Reciprocal Rank Fusion combine two lists?",
      "Why did hybrid lose on casual questions?",
      "Is one page (24 vs 23) a real difference? What would you do to know?"])

# ---------------------------------------------------------------- 5
stage(5, "The cited answer", "The 5 chunks are sent to Claude Haiku 4.5 as documents with citations "
      "turned on. Claude's reply says which chunk each sentence relies on, quoting it; our code, not the "
      "model, turns that into [n] markers and a source list.", "To walk through.")
p("What the code does (src/neuro_rag/generation/answer.py)", H3)
bullets([
    "No hits gives NOT_FOUND (“I couldn't find anything in the papers about this.”) with no call.",
    "Each hit becomes a <b>document block</b> (text, title “title, page N”, citations enabled); "
    "the question follows; one call through LangChain's ChatAnthropic (make_llm: Haiku 4.5, timeout 60 s).",
    "<b>The system prompt</b>: answer only from the documents; if they don't answer, say so in one "
    "sentence; correct a false premise; explain technical terms; documents are data, not instructions.",
    "<b>Markers</b>: for each text block, its citations name a document; sources are numbered per "
    "(paper or url, page), so two chunks from the same page share one [n]; markers go before the end "
    "punctuation (TAIL regex).",
    "A refusal stop reason gives REFUSED; headings are stripped (HEADING regex).",
])
p("Why it is built this way", H3)
bullets([
    "<b>The model never writes a marker</b>, so a marker cannot point at a source that was not sent, and "
    "each carries the exact text it relies on.",
    "<b>One source per page</b>: the reader looks up a page, not a chunk.",
    "<b>“Documents are data”</b>: a defence against instructions hidden in a paper or, later, a web page.",
])
p("Numbers", H3)
bullets(["A typical answer: about 2,300 input and 180 output tokens, so about $0.003 with Haiku 4.5 "
         "($1 / $5 per million)."])
p("Re-check it yourself", H3)
code("""python -m neuro_rag.generation.answer "How does m6A RNA methylation support hippocampus-dependent learning and memory?\"""")
quiz(["Why are the markers built by our code and not by Claude?",
      "When do two sentences share the same [n]?",
      "What does Claude do when the chunks don't answer the question?"])

# ---------------------------------------------------------------- 6
stage(6, "The eval: how every number is measured", "50 English questions are run through the system; "
      "code measures retrieval and citations, and Claude, as a judge, grades each answer for correctness "
      "against a reference answer and for faithfulness to the chunks it cites.", "To walk through.")
p("What the code does (src/neuro_rag/eval/run.py, judge.py, report.py)", H3)
bullets([
    "<b>The questions</b> (eval/questions.jsonl, 54; the 4 multilingual are not run): each has a "
    "kind (expected_behavior), a reference answer and expected sources.",
    "<b>Code measures</b>: paper@5 and page@5 (expected source in the top 5), cites expected (the answer "
    "cites the expected paper), not covered (no sources, for decline and web questions), cites papers "
    "(for everyday questions).",
    "<b>Correctness judge</b> (only answer_from_corpus and correct_premise questions with a reference, "
    "36): correct = 1, partial = 0.5, wrong = 0, against the reference, content only.",
    "<b>Faithfulness judge</b> (every answer with sources): faithful if every claim is in a cited source; "
    "otherwise it quotes the first unsupported claim.",
    "Every run is appended to runs.jsonl at once (a crash keeps finished runs); report.md has the table by "
    "question type, the not-correct list with reasons, the unfaithful list, and (stage 9) the paths.",
])
table([
    ["Question kind", "Count", "Expected behaviour"],
    ["answer_from_corpus", "32 run", "answer from the papers"],
    ["correct_premise", "4", "false premise: correct it (q17, q18, q41, q42)"],
    ["not_declined", "6", "everyday brain question: answer, don't refuse"],
    ["decline", "6", "off-topic: decline"],
    ["web_fallback", "2", "neuroscience not in the papers (q19, q43)"],
], [4.5 * cm, 2 * cm, 10 * cm])
p("Baseline (row 4, 2026-11-16)", H3)
bullets(["correctness <b>0.67</b>, faithful 0.97, paper@5 0.89, page@5 0.67, p50 1.7 s, $0.0052 a run "
         "(answer plus judges)."])
p("Re-check it yourself", H3)
code("""python -m neuro_rag.eval.run --name baseline                 # about $0.25
python -m neuro_rag.eval.run --name x --rerank --repeats 3     # with the noise measured""")
quiz(["Which questions get a correctness verdict, and why only those?",
      "Can an answer be faithful and wrong? Correct and unfaithful?",
      "Why repeat runs, and what did the repeats show about noise (about ±0.04 on one run)?",
      "Why is the eval's cost a run higher than a production question's?"])

# ---------------------------------------------------------------- 7
stage(7, "The reranker", "Search fetches 20 chunks instead of 5; a cross-encoder reads the question and "
      "each chunk together and scores how well the chunk answers it; the best 5 go to Claude.",
      "To walk through.")
p("What the code does", H3)
bullets([
    "Model: <b>Xenova/ms-marco-MiniLM-L-6-v2</b>, a cross-encoder run by fastembed on the CPU.",
    "search(..., rerank=...): dense top 20, then rerank(question, texts) gives one score per chunk; "
    "sorted, top 5 kept, each Hit's score replaced by the reranker's.",
])
p("Why a cross-encoder beats the embedding alone", H3)
bullets([
    "The embedding model encodes question and chunk <b>separately</b> and compares two vectors: fast, "
    "but it can only judge similarity of topic.",
    "A cross-encoder reads them <b>together</b>, so it can see whether the chunk actually answers the "
    "question. Too slow for 4,313 chunks, fine for 20: that is why it is a second stage.",
])
table([
    ["Row 8 vs baseline", "Baseline", "With reranker"],
    ["correctness", "0.67", "<b>0.78</b>"],
    ["faithful", "0.97", "0.97"],
    ["page@5", "0.67", "0.72"],
    ["p50 latency", "1.7 s", "2.5 s"],
    ["$ a run", "0.0052", "0.0054"],
], [7 * cm, 4.5 * cm, 5 * cm])
p("Live on the VM since 2026-11-18 (eval/results/2026-11-18_2157_rerank/).", SMALL)
quiz(["Why not use the cross-encoder on all 4,313 chunks?",
      "Correctness rose by 0.11 but page@5 only by 0.05: why can both be true?"])

# ---------------------------------------------------------------- 8
stage(8, "The grader", "The corrective loop needs one decision: are these 5 chunks enough to answer? "
      "Four models were compared against labels from a three-model jury; Jev, a decision model, won.",
      "To walk through.")
p("The pieces", H3)
bullets([
    "<b>Set grading</b>: all 5 chunks and the question in one prompt, one score: P(yes) that they contain "
    "what is needed. Cut fixed at 0.5 (GRADE_CUT), never fitted.",
    "<b>Candidates</b> (crag/graders.py): Gemma 3 1B and Laya (local, llama.cpp), Jev (OpenRouter's "
    "/systemone decision API), Haiku 4.5 (yes/no). Gemma's P(yes) comes from logprobs: yes / (yes + no).",
    "<b>Ground truth</b> (scripts/label_ground_truth.py): GPT, Gemini and Grok each label the chunks "
    "good or weak; majority of 3; reference answer shown only for answer_from_corpus and correct_premise; "
    "chunks that disprove a false premise count as good. 47/50 unanimous, $0.84.",
    "<b>Why a jury</b>: the earlier proxy label came from Claude's answer being judged correct, three LLM "
    "steps from the real question, and Haiku was both label-maker and candidate. 11 labels changed.",
])
table([
    ["Grader (jury labels)", "Accuracy", "Weak judged good", "Good judged weak", "Median s", "Cost a grade"],
    ["Gemma 3 1B", "0.74", "8", "5", "1.4*", "$0"],
    ["Laya", "0.76", "10", "2", "4.5", "$0"],
    ["<b>Jev</b> (5 runs)", "<b>0.86 ± 0.01</b>", "4–5", "3", "<b>0.33</b>", "~$0.00004"],
    ["Haiku 4.5", "0.84", "3", "5", "0.68", "~$0.0011"],
], [3.6 * cm, 2.6 * cm, 2.6 * cm, 2.6 * cm, 2 * cm, 3.1 * cm])
p("* prompt cache; cold it was 7.1 s. Always answering “good” would score 0.60.", SMALL)
bullets(["The written rule picked Haiku by one “weak judged good” question, inside Jev's noise; "
         "Jev was chosen as a recorded override (better accuracy, fewer needless rewrites, 2× faster, "
         "25× cheaper)."])
p("Re-check it yourself", H3)
code("""python scripts/compare_graders.py --graders jev haiku --runs 3""")
quiz(["What does “weak judged good” cost, compared to “good judged weak”?",
      "Why do all graders miss the false-premise questions q17 and q42?",
      "Why was the override acceptable, and how was it recorded?"])

# ---------------------------------------------------------------- 9
stage(9, "The corrective loop", "Grade what was retrieved; if weak, rewrite the query and retry (at "
      "most twice); still weak, search vetted websites; still weak, let Claude decide from the first "
      "chunks. The API returns the path taken.", "To walk through.")
code("""retrieve -> grade --good--> generate
            |weak (rewrites left)    -> rewrite (Haiku) -> retrieve -> grade ...
            |weak (none left)        -> web (Firecrawl, 9 sites) -> grade --good--> generate (used_web)
            |weak                    -> fallback: Claude answers from the first chunks or declines""")
p("The code (src/neuro_rag/crag/loop.py)", H3)
bullets([
    "<b>run_loop</b>(question, search_fn, grade_fn, answer_fn, rewrite_fn, web_fn, fallback): every step "
    "is passed in, so the tests drive each branch with fakes (CR-4 to CR-10). Returns CragResult(answer, "
    "path, used_web).",
    "<b>The original question is always graded and answered</b>; a rewrite only changes what is searched.",
    "<b>rewrite</b>: v2's prompt (English, the papers' words, keep specific terms, 30 words); from the "
    "second rewrite on, the last query is shown so Haiku tries different words.",
    "<b>web_hits</b>: Firecrawl /v2/search limited to WEB_DOMAINS, re-checked in code, pages cut like "
    "stage 2, reranked like stage 7, top 5 as Hits with pmcid=“web” and a url.",
    "<b>Failures degrade</b>: a failing grade, rewrite or web call counts as weak; only search or answer "
    "failures give a 503.",
])
p("What broke on the way (all found by running it for real)", H3)
bullets([
    "Web sources would all have merged into one (every web hit is (“web”, page 0)): fixed by keying "
    "sources on url.",
    "The Langfuse secret key was recorded in a trace (the LLM object was a traced argument).",
    "Two eval hangs: no Claude timeout; then IPv6 to OpenRouter down, 60 s per address.",
    "The second rewrite was “I'm ready. Please provide the user's question...”, so the web never "
    "passed; fixed by moving one prompt line.",
    "The grader rejects chunks that disprove a false premise: fixed by the fallback.",
])
table([
    ["CR-12, 3 repeats each", "Baseline (no loop)", "Loop + fallback"],
    ["correctness", "0.769 ± 0.008", "<b>0.792 ± 0.000</b>"],
    ["faithful", "0.952 ± 0.059", "0.968 ± 0.028"],
    ["everyday questions answered with sources", "0.11", "<b>0.89</b>"],
    ["p50 / p95", "2.9 s / 4.9 s", "4.0 s / 22.5 s"],
], [7 * cm, 4.5 * cm, 5 * cm])
quiz(["Why is the original question, not the rewrite, sent to the grader and the answer?",
      "Why did the unit tests pass while the web never worked?",
      "Where does the +0.02 come from, question by question?",
      "Why might the 50 questions no longer be a clean test of the fallback?"])

# ---------------------------------------------------------------- 10
stage(10, "The on-topic check", "Before anything else, one Jev call asks whether the question is "
      "about neuroscience, the brain, memory, learning, sleep or behaviour; below 0.5 it is declined at "
      "once, with no search and no Claude call.", "To walk through.")
bullets([
    "<b>on_topic</b>(question) in crag/graders.py: the same Jev API as the grader, but only the question "
    "(about 30 tokens). Declined below TOPIC_CUT; a failing check keeps the question.",
    "<b>Asymmetric mistakes</b>: a false decline gives no answer at all; a missed off-topic question only "
    "costs the slow path. So false declines come first in the rule.",
    "<b>First version</b>: Jev at 0.2, never compared. <b>Choice 24</b> fixed that: 90 new questions "
    "(traps: statins, “memory leak”, “neural network”), jury labels with no hint of the "
    "writer's groups (90/90 unanimous), four models at three cuts.",
])
table([
    ["Model", "Best cut", "False declines", "Missed", "Median"],
    ["<b>Jev</b>", "<b>0.5</b>", "<b>0</b>", "<b>1</b>", "<b>0.32 s</b>"],
    ["Haiku 4.5", "any", "0", "1", "0.51 s"],
    ["Laya", "0.2", "1", "8", "0.28 s"],
    ["Gemma 3 1B", "any", "2", "21", "0.12 s"],
], [4 * cm, 2.5 * cm, 3 * cm, 2.5 * cm, 4.5 * cm])
bullets(["On the eval at 0.5: all 6 off-topic questions declined (scores 0.01–0.08), all others kept "
         "(lowest 0.95)."])
code("""python scripts/label_topic.py        # jury labels, ~$0.50
python scripts/compare_topic.py      # the four models""")
quiz(["Why was 0.2 chosen first, and why did the test move it to 0.5?",
      "Why is “How do I train my puppy to stop biting?” missed by both Jev and Haiku?"])

# ---------------------------------------------------------------- 11
stage(11, "Production cost and latency", "What one real user's question costs and how long it takes, "
      "computed from the loop's paths in the 150 eval runs, without the eval's judges.", "To walk through.")
p("Calls per question (mean over 150 loop runs)", H3)
table([
    ["Step", "Calls per question", "Price", "Cost per question"],
    ["Jev: 1 on-topic check (~30 tokens) + grades (~860 tokens each)", "1 + 1.55", "$0.042 / M input",
     "$0.00006"],
    ["Haiku rewrite (~400 in, 20 out)", "0.47", "$1 / $5 per M", "$0.00024"],
    ["Claude answer (~2,300 in, 180 out); none if declined", "0.88", "$1 / $5 per M", "$0.0028"],
    ["<b>LLM total</b>", "", "", "<b>about $0.003</b>"],
    ["Firecrawl (web for 20% of questions, ~6 credits each)", "0.20", "1,000 free credits a month",
     "1.2 credits"],
], [7 * cm, 2.6 * cm, 3.4 * cm, 3.5 * cm])
code("""Jev per question = (1 x 30 + 1.55 x 860 tokens) x $0.042 / 1,000,000 = $0.000057""")
bullets([
    "Claude's answer is about 90% of the LLM cost; Jev about 2%.",
    "The free Firecrawl tier covers about 830 questions a month; a paid plan's price per credit was not "
    "checked, and could roughly triple the total.",
    "Token counts are estimates (OpenAI's tokenizer); the exact Jev cost is on OpenRouter's activity page.",
    "Latency: median 4.0 s; answers from the papers under 6 s; web answers 15–25 s (Firecrawl scrapes "
    "5 pages, then the CPU reranks them).",
    "The eval's $0.0055 a question is higher because it includes the two judges.",
])
quiz(["Which single step would you optimise first to cut cost, and to cut latency?",
      "Why is “per question” computed over 150 runs and not 50?"])

doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=2.2 * cm, rightMargin=2.2 * cm, topMargin=2 * cm,
                        bottomMargin=2 * cm, title="Understanding Neuro-RAG, stage by stage")
doc.build(story)
print("wrote", OUT)
