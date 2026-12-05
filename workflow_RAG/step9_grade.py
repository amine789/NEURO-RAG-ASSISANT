"""Stage 8: grade: are the 5 chunks search found good enough to answer the question from?

A rebuild of jev_grader in src/neuro_rag/crag/graders.py (row 9), for understanding. The first state
of the corrective loop: a "good" grade goes straight to the answer; a "weak" one triggers a rewrite
and a new search, then the web (later stages).

The grader is Jev, a hosted DECISION model (TypeSafe's, served by OpenRouter): it doesn't write text,
it returns one probability, P(yes), for a yes/no question about a "state" (here: the question and the
5 chunks). Chosen in the project (choice 20) over Gemma 3 1B, Laya and Haiku 4.5: accuracy 0.86 against
a 3-model jury, 0.33 s a grade, about $0.00004 (Haiku: 0.84, 0.68 s, about 25x the price).
"""
import os                                           # OPENROUTER_API_KEY, read from the environment
import sys                                          # main(): the question from the command line
import time                                         # main(): how long the grade takes

import requests                                     # the one HTTP call to OpenRouter
from dotenv import load_dotenv                      # puts .env's keys into the environment
from fastembed import SparseTextEmbedding, TextEmbedding    # main(): the search's embedders
from fastembed.rerank.cross_encoder import TextCrossEncoder # main(): the reranker
from qdrant_client import QdrantClient                      # main(): the search's database

from step4_index import EMBED_MODEL, SPARSE_MODEL          # main(): the models the chunks were embedded with
from step5_search import QDRANT_URL, search                # main(): dense top 20
from step8_rerank import CANDIDATES, RERANK_MODEL, rerank  # main(): reranked top 5 (jina tiny)

load_dotenv()                                       # the key is only ever read from .env, never printed

# OpenRouter's endpoint for decision models: a TypeSafe-compatible API (not the chat API)
OPENROUTER_SYSTEMONE = "https://openrouter.ai/api/v1/systemone"
# pinned, not "~typesafe/jev-latest": the version measured (0.86) is the version used
JEV_MODEL = "typesafe/jev-1.14"
# the yes/no question Jev answers about the state, word for word the project's (LAYA_QUESTION)
GRADE_QUESTION = "Do these passages contain the information needed to answer the question?"
# good if P(yes) >= GRADE_CUT, else weak. Fixed at 0.5 before any result, never fitted on the eval
# questions (choice 2): a cut tuned on the test set would make the eval measure the tuning.
GRADE_CUT = 0.5
# (connect, read) seconds, as requests takes them. connect 5: a dead route fails fast and the next
# address is tried (an eval once stalled minutes when IPv6 to openrouter.ai was down: 60 s per
# address); read 60: room for a slow reply.
TIMEOUT = (5, 60)


def jev_grade(question: str, hits: list) -> float:
    """Asks Jev whether the hits contain what's needed to answer the question; returns P(yes).

    Steps:
      1. passages: the hits' texts numbered from 1, separated by a blank line:
           "[1] Ythdf1-KO mice show impaired ...\n\n[2] m6A is the most abundant ..."
      2. the request body (OpenRouter's /systemone, a TypeSafe-compatible API):
           {"model": "typesafe/jev-1.14",
            "state": "Question: <question>\n\nPassages:\n<passages>",
            "questions": {"good": {"type": "noul", "instructions": GRADE_QUESTION}}}
         "state" is what Jev looks at; "questions" is what it answers about it. "good" is just our
         name for the answer; "noul" is the answer type: a probability in [0, 1] that the answer is yes.
      3. requests.post with the header "Authorization: Bearer <OPENROUTER_API_KEY>" and
         timeout=TIMEOUT; raise_for_status() turns an HTTP error (401 bad key, 402 no credit, 5xx)
         into an exception instead of a reply we would misread.
      4. the reply: {"answers": {"good": {"type": "noul", "noul": 0.87}}, ...} -> 0.87.

    Worked example: "Does Ythdf1 affect memory?" with the reranked hits from PMC6226095 -> e.g. 0.97
      (>= GRADE_CUT: good, answer now); "What's a good recipe for sourdough bread?" with the same
      kind of hits -> close to 0 (weak). Illustrative values, not a measured run.

    Args:
      question: the user's question.
      hits: from step5_search.search (and step8_rerank.rerank); only .text is used.
    Returns: P(yes) in [0, 1]; the caller compares it with GRADE_CUT.
    Edge case: hits == [] still sends a request with no passages; Jev should answer close to 0.
    Raises: KeyError if OPENROUTER_API_KEY isn't in the environment; requests.RequestException for a
      network error, a timeout or an HTTP error. Not caught here: the loop (later stage) treats a
      failed grade as "weak", so a grader outage degrades the answer instead of crashing it.
    About $0.00004 a grade (~850 input tokens at $0.042 per million).
    """
    passages = "\n\n".join(f"[{i}] {hit.text}" for i, hit in enumerate(hits, start=1))
    body = {
        "model": JEV_MODEL,
        "state": f"Question: {question}\n\nPassages:\n{passages}",
        "questions": {"good": {"type": "noul", "instructions": GRADE_QUESTION}},
    }
    headers = {"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"}
    response = requests.post(OPENROUTER_SYSTEMONE, json=body, headers=headers, timeout=TIMEOUT)
    response.raise_for_status()                     # an HTTP error raises here, not later
    return response.json()["answers"]["good"]["noul"]


def main() -> None:
    """Grades one question's chunks and prints what the loop would do with them.

    Usage: python workflow_RAG/step9_grade.py "Does Ythdf1 affect memory?"
    Steps:
      1. search dense top CANDIDATES (20), rerank to 5 with RERANK_MODEL: the same chunks the
         loop will grade.
      2. print them (rank, chunk id, start of the text), so the grade can be judged by eye.
      3. jev_grade(), timed; print P(yes), the cut, and the verdict:
           good  -> the loop answers now;
           weak  -> the loop rewrites the question and searches again (later stage).
    Try a covered question, a casual one ("why do i forget stuff when im tired") and an off-topic
    one ("best sourdough recipe") to see the grade move.
    Exits with a usage message if no question is given.
    Needs: Qdrant with papers_workflow, OPENROUTER_API_KEY in .env. Costs about $0.00004.
    """
    if len(sys.argv) < 2:
        sys.exit('usage: python workflow_RAG/step9_grade.py "<question>"')
    question = sys.argv[1]

    client = QdrantClient(url=QDRANT_URL)
    hits = search(question, client, TextEmbedding(EMBED_MODEL).embed,
                  SparseTextEmbedding(SPARSE_MODEL).query_embed, k=CANDIDATES)
    hits = rerank(question, hits, TextCrossEncoder(RERANK_MODEL).rerank)

    print(f"question: {question}\n")
    print("chunks graded (reranked top 5)")
    for i, hit in enumerate(hits, start=1):
        print(f"  [{i}] {hit.chunk_id:<22}  {hit.text[:70]!r}")

    t0 = time.perf_counter()
    p_yes = jev_grade(question, hits)
    seconds = time.perf_counter() - t0

    verdict = "good -> answer now" if p_yes >= GRADE_CUT else "weak -> rewrite and search again"
    print(f"\nJev P(yes) = {p_yes:.3f}   (cut {GRADE_CUT})   {verdict}   [{seconds:.2f} s]")


if __name__ == "__main__":
    main()
