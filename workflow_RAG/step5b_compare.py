"""Stage 4b: dense vs hybrid search on the eval questions, to reproduce the project's SE-11 result.

A rebuild of scripts/compare_search.py (without the reranker), for understanding. It runs both
search modes of step5_search.py on the "papers_workflow" collection and checks whether the expected
paper and page are in the top 5. Target (eval/results/search_compare_2026-11-04.csv), 36 English
questions: dense paper@5 32/36, page@5 24/36; hybrid 30/36, 23/36.

    python workflow_RAG/step5b_compare.py
"""
import json
from pathlib import Path

from fastembed import SparseTextEmbedding, TextEmbedding   # same dense and BM25 embedders as indexing
from qdrant_client import QdrantClient                     # talks to the Qdrant server over HTTP

from step4_index import EMBED_MODEL, SPARSE_MODEL          # the model names the chunks were embedded with
from step5_search import QDRANT_URL, search                # the server's URL (from .env or localhost:6333), stage 4

ROOT = Path(__file__).parents[1]                        # the project folder (workflow_RAG/..)
QUESTIONS = ROOT / "eval" / "questions.jsonl"           # the 54 eval questions, one JSON object a line
MODES = ("dense", "hybrid")                             # the two modes of step5_search.search


def load_questions(path: Path = QUESTIONS) -> list[dict]:
    """Returns the eval questions that name the paper and page search should find.

    Steps:
      1. open the file (UTF-8: one question is in Arabic) and read it line by line; each line is one
         JSON object, e.g.
           {"id": "q01", "type": "direct",
            "question": "How does m6A RNA methylation support hippocampus-dependent learning and memory?",
            "expected_sources": [{"pmcid": "PMC6226095", "page": 2}], ...}
      2. json.loads turns the line into a dict.
      3. keep it only if "expected_sources" is a non-empty list. The 14 others (borderline,
         off-domain, out-of-corpus) have [] there: no right chunk exists, so search can't be scored
         on them.

    Args:
      path: the questions file; default eval/questions.jsonl.
    Returns: the kept questions in file order, e.g. [{"id": "q01", ...}, {"id": "q02", ...}, ...];
      40 for the current file (36 English + 4 multilingual, told apart later by "type" starting
      with "multilingual_").
    Edge cases: a blank line (e.g. a trailing newline at the end) is skipped, not parsed.
    Raises: FileNotFoundError if the file is missing; json.JSONDecodeError if a line isn't valid
      JSON; KeyError if a question has no "expected_sources" field. None is caught here: a broken
      question file should stop the comparison, not silently shrink it.
    """
    questions = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():                        # blank line: nothing to parse
                continue
            q = json.loads(line)
            if q["expected_sources"]:                   # [] -> no right answer to look for
                questions.append(q)
    return questions


def check(question: dict, hits: list) -> tuple[bool, bool]:
    """Says whether the top hits found an expected paper, and an expected page of it.

    Steps:
      1. papers = the set of expected pmcids, e.g. {"PMC6226095"}.
      2. pages = the set of expected (pmcid, page) pairs, e.g. {("PMC6226095", 2)}. A pair, not the
         page alone: page 2 of another paper is not a hit.
      3. paper_hit: True if ANY hit's pmcid is in papers. page_hit: True if ANY hit's (pmcid, page)
         is in pages. One match is enough; a question with two expected sources (multi_paper) does
         not need both. This is the "@5" in paper@5 and page@5: anywhere in the top 5 counts.

    Worked example, q01 dense (from search_compare_2026-11-04.csv): expected PMC6226095 page 2.
      hits: PMC6226095-p6-c1, PMC11319347-p1-c0, PMC13144532-p3-c4, PMC11319347-p9-c5,
      PMC11319347-p1-c3 -> the right paper (PMC6226095) is there, but on page 6, and no hit is
      page 2 -> (True, False): right paper, wrong page. Had any hit been PMC6226095 page 2
      -> (True, True).

    Args:
      question: one dict from load_questions(), with "expected_sources" = [{"pmcid": ..., "page": ...}, ...].
      hits: what step5_search.search() returned, a list of Hit with .pmcid (str) and .page (int).
    Returns: (paper_hit, page_hit), e.g. (True, False). page_hit True always means paper_hit True.
    Edge cases: hits == [] -> (False, False). The page in questions.jsonl and in Hit must both be
      int: "6" vs 6 would never match (both are int today: JSON numbers and the indexed payload).
    Raises: KeyError if an expected source lacks "pmcid" or "page"; not caught (a broken question).
    """
    papers = {s["pmcid"] for s in question["expected_sources"]}
    pages = {(s["pmcid"], s["page"]) for s in question["expected_sources"]}
    paper_hit = any(h.pmcid in papers for h in hits)
    page_hit = any((h.pmcid, h.page) in pages for h in hits)
    return paper_hit, page_hit


def main() -> None:
    """Runs dense and hybrid search on the 40 scorable questions and prints paper@5 and page@5.

    Steps:
      1. load the 40 questions; connect to Qdrant; load both embedders once (loading takes seconds,
         a search milliseconds, so not once per question).
      2. for each question, for each mode: search the top 5 and check() them; add the two results
         to that mode's counts, English and multilingual kept apart ("type" starting with
         "multilingual_"), as the project's SE-11 did.
      3. print one table per group, e.g. (the project's numbers, 2026-11-04):
           36 English questions
           mode     paper@5   page@5
           dense    32/36     24/36
           hybrid   30/36     23/36

    Needs: Qdrant running with the "papers_workflow" collection (step4_index.py).
    Raises: qdrant_client errors if Qdrant is down or the collection is missing; not caught.
    """
    questions_catalogue = load_questions(QUESTIONS)
    client = QdrantClient(url=QDRANT_URL)
    embed = TextEmbedding(EMBED_MODEL).embed
    sparse_embed = SparseTextEmbedding(SPARSE_MODEL).query_embed

    # counts[group][mode] = [paper hits, page hits, questions]
    counts = {g: {m: [0, 0, 0] for m in MODES} for g in ("English", "multilingual")}
    for q in questions_catalogue:
        group = "multilingual" if q["type"].startswith("multilingual_") else "English"
        for mode in MODES:
            hits = search(q["question"], client, embed, sparse_embed, mode=mode)
            paper_hit, page_hit = check(q, hits)
            c = counts[group][mode]
            c[0] += paper_hit                           # True counts as 1
            c[1] += page_hit
            c[2] += 1

    for group, by_mode in counts.items():
        total = by_mode["dense"][2]
        print(f"\n{total} {group} questions")
        print("mode     paper@5   page@5")
        for mode, (papers, pages, n) in by_mode.items():
            print(f"{mode:<8} {papers:>2}/{n:<6} {pages:>2}/{n}")


if __name__ == "__main__":
    main()
