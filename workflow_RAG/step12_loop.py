"""Stage 11: the corrective loop: retrieve -> grade -> (rewrite and retry | web) -> generate.

A rebuild of run_loop() in src/neuro_rag/crag/loop.py (row 9), for understanding: the project's core.
It wires stages 4-10 together as explicit states, and returns the path each question took, so the
decision is inspectable instead of an opaque chain.
"""
import logging                                      # failed grades / rewrites / web calls are logged, not raised
import sys                                          # main(): the question from the command line
from dataclasses import dataclass                   # CragResult

from fastembed import SparseTextEmbedding, TextEmbedding    # main(): the search's embedders
from fastembed.rerank.cross_encoder import TextCrossEncoder # main(): the reranker
from qdrant_client import QdrantClient                      # main(): the search's database

from step3_chunk import TokenCounter                # main(): web pages are cut like the papers
from step4_index import EMBED_MODEL, SPARSE_MODEL   # main(): the models the chunks were embedded with
from step5_search import QDRANT_URL, Hit, search    # retrieve: dense top 20
from step6_answer import answer, make_llm          # generate: the cited answer (Haiku 4.5)
from step8_rerank import CANDIDATES, RERANK_MODEL, rerank      # retrieve: reranked top 5 (jina tiny)
from step9_grade import GRADE_CUT, jev_grade        # grade: Jev's P(yes) against the 0.5 cut
from step10_rewrite import rewrite                  # rewrite: a new search query (Haiku 4.5)
from step11_web import web_hits                     # web: Firecrawl on the 9 vetted sites
from step13_on_topic import DECLINED, TOPIC_CUT, on_topic   # before the loop: decline off-topic questions

log = logging.getLogger(__name__)

MAX_REWRITES = 2    # weak -> rewrite and retry at most twice (3 searches on the papers), then the web
# weak everywhere -> always the fallback: Claude answers from the first search's hits, or says they don't
# cover it. No switch and no "not_covered" path (unlike the project): search always returns 5 chunks, so the
# fallback always has something to give Claude, and a not_covered branch could never run (decided 2026-12-05).


@dataclass(frozen=True)
class CragResult:
    """What run_loop returns: the answer, the states it went through, and whether the web was used.

    answer: the cited Answer from answer_fn (step6_answer's shape: text, sources, citations, tokens).
    path: the states in the order they ran, one string each:
        "retrieve"                   a search of the papers, with the question or a rewrite
        "grade:good" / "grade:weak"  Jev's decision on those hits (GRADE_CUT)
        "rewrite"                    a new search query written by Haiku
        "web"                        the Firecrawl search on the 9 vetted sites
        "fallback"                   weak everywhere: Claude gets the first search's hits
        "generate"                   answer_fn wrote the answer (always the last state)
      e.g. good at once:  ["retrieve", "grade:good", "generate"]
           one rewrite:   ["retrieve", "grade:weak", "rewrite", "retrieve", "grade:good", "generate"]
    used_web: True only when the answer was written from web hits; False for answers from the papers,
      the fallback included, even if the web was searched (that shows in path as "web").
    hits: the chunks answer_fn was given, i.e. the ones the answer was written from: the good search's
      (the question's or a rewrite's), the web's, or, for the fallback, the first search's. The eval
      needs them for page@5 and the faithfulness judge; they're hidden inside the loop otherwise.
    frozen=True: a result is never changed after the loop returns it.
    """
    answer: object          # an Answer from step6_answer
    path: list
    used_web: bool
    hits: list              # the Hits the answer was written from


def grade(grade_fn, question: str, hits: list, path: list) -> bool:
    """Grades the hits once, records the decision in path, and returns True if they are good.

    Steps:
      1. no hits (e.g. the web search failed or found nothing) -> weak; grade_fn isn't called,
         there is nothing to grade.
      2. otherwise P(yes) = grade_fn(question, hits); good if P(yes) >= GRADE_CUT (0.5).
         The ORIGINAL question is graded, never a rewrite: the chunks must answer what the user asked.
      3. any exception from grade_fn (network, timeout, a 402 from OpenRouter, a missing key) is
         logged and counts as weak: the loop moves on (rewrite, then the web) instead of crashing.
      4. appends "grade:good" or "grade:weak" to path (the list is changed in place, so run_loop's
         path grows as the loop runs).
    e.g. grade(lambda q, h: 0.91, question, hits, path) -> True, path ends with "grade:good"
         grade(lambda q, h: 0.12, ...)                   -> False, "grade:weak"
         grade(a grader that raises, ...)                -> False, "grade:weak", and a warning
    Args: grade_fn, (question, hits) -> P(yes) (jev_grade in main); question, as asked; hits, the
      Hits to grade (papers or web); path, run_loop's path so far.
    Returns: True for good, False for weak.
    """
    good = False
    if hits:
        try:
            good = grade_fn(question, hits) >= GRADE_CUT
        except Exception as e:                      # any grader failure is weak, never a crash
            log.warning("grader failed, treated as weak: %s", e)
    path.append("grade:good" if good else "grade:weak")
    return good


def run_loop(question, search_fn, grade_fn, answer_fn, rewrite_fn, web_fn) -> CragResult:
    """The corrective loop for one question: answer from good hits, else rewrite and retry, then the web.

    Steps:
      1. up to MAX_REWRITES + 1 = 3 tries on the papers. Each try:
           "retrieve": hits = search_fn(query); the first query is the question itself;
           grade() on the ORIGINAL question: good -> answer_fn(question, hits), "generate", return;
           weak and rewrites left -> "rewrite": query = rewrite_fn(question, query); None (a failed
             rewrite) keeps the last query.
         The first search's hits are kept for the fallback.
      2. weak after the 3rd try -> "web": hits = web_fn(query), with the last query (the cleanest
         wording so far); [] if the web call failed.
      3. grade() the web hits: good -> answer_fn(question, web hits), "generate", used_web True.
      4. weak again -> "fallback": answer_fn(question, the FIRST search's hits), "generate". Claude
         answers from them or says the papers don't cover it (its system prompt). Always taken
         (no switch, unlike the project): search always returns 5 chunks, so a "not covered"
         branch could never run.
    The question answered is always the user's own; a rewrite only changes what is searched.

    Every step is passed in, so main() and the eval plug in the real ones:
      search_fn(query) -> list[Hit]                    dense top 20, reranked to 5
      grade_fn(question, hits) -> float                Jev's P(yes)
      answer_fn(question, hits) -> Answer              the cited answer (one Claude call)
      rewrite_fn(question, last_query) -> str | None   one Haiku call; None on failure
      web_fn(query) -> list[Hit]                       Firecrawl; [] on failure
    Failures: grade_fn errors are caught in grade(); rewrite_fn and web_fn errors are caught here, so
      any of them degrades instead of crashing. search_fn and answer_fn errors are NOT caught: without
      a search or an answer there is nothing to return, so they propagate to the caller.
    It always ends: at most 3 searches, 2 rewrites, 1 web search, 1 answer.
    Returns: CragResult(answer, path, used_web, hits), e.g. path ["retrieve", "grade:good", "generate"].
    """
    path, query, first_hits = [], question, None
    for attempt in range(MAX_REWRITES + 1):          # 3 tries: the question, rewrite 1, rewrite 2
        path.append("retrieve")
        hits = search_fn(query)                      # dense top 20 -> reranked top 5
        if first_hits is None:
            first_hits = hits                        # kept for the fallback
        if grade(grade_fn, question, hits, path):
            return CragResult(answer_fn(question, hits), path + ["generate"], False, hits)
        if attempt < MAX_REWRITES:                   # no rewrite after the 3rd try: the web is next
            path.append("rewrite")
            try:
                query = rewrite_fn(question, query) or query   # None (failed rewrite) keeps the last query
            except Exception as e:                   # any rewriter, not only ours, degrades
                log.warning("rewrite failed, last query kept: %s", e)
    path.append("web")
    try:
        hits = web_fn(query)                         # [] if the web found nothing
    except Exception as e:                           # a failed web call is weak, never a crash
        log.warning("web search failed, treated as weak: %s", e)
        hits = []
    if grade(grade_fn, question, hits, path):
        return CragResult(answer_fn(question, hits), path + ["generate"], True, hits)
    # weak everywhere: the fallback. Claude answers from the first search's hits (the user's own
    # wording), or says in one sentence that the papers don't cover it (its system prompt)
    return CragResult(answer_fn(question, first_hits), path + ["fallback", "generate"], False, first_hits)


def main() -> None:
    """Runs the loop on one question and prints the path it took, the answer and its sources.

    Usage: python workflow_RAG/step12_loop.py "why do i forget stuff when im tired"
    Steps:
      0. the on-topic check (step13): P(on topic) < TOPIC_CUT -> print DECLINED with path "declined"
         and stop: no model loaded, no search, no Claude call. A failed check keeps the question.
      1. set everything up ONCE: Qdrant, the embedders, the reranker, the token counter, Haiku.
      2. wrap each step as a small function that fills in that setup, so run_loop only passes
         what changes (the query, the question, the hits).
      3. run_loop, then print the path (joined with arrows), whether the web was used, the answer
         and its numbered sources (a web source shows its page url).
    Try one question of each kind: covered ("Does Ythdf1 affect memory?"), casual ("why do i forget
    stuff when im tired"), outside the papers ("How does dopamine loss in the substantia nigra cause
    Parkinson's motor symptoms?").
    Exits with a usage message if no question is given.
    Needs: Qdrant with papers_workflow; ANTHROPIC_API_KEY, OPENROUTER_API_KEY, FIRECRAWL_API_KEY in .env.
    Costs: about $0.003 on the short path, up to about $0.005 + 6 Firecrawl credits on the web path.
    """
    if len(sys.argv) < 2:
        sys.exit('usage: python workflow_RAG/step12_loop.py "<question>"')
    question = sys.argv[1]
    logging.basicConfig(level=logging.WARNING)      # show the loop's warnings (a failed grade, rewrite, web)

    # on-topic check first (step13): an off-topic question is declined before any model is loaded or any
    # search runs. If the check itself fails (network, key), the question is KEPT: never decline
    # because a service is down; the loop then answers or says the papers don't cover it.
    try:
        declined = on_topic(question) < TOPIC_CUT
    except Exception as e:
        log.warning("on-topic check failed, question kept: %s", e)
        declined = False
    if declined:
        print(f"\nquestion: {question}\npath:     declined\nused web: False\n\n{DECLINED}")
        return

    client = QdrantClient(url=QDRANT_URL)
    embed = TextEmbedding(EMBED_MODEL).embed        # loaded once, used for every search of the loop
    sparse_embed = SparseTextEmbedding(SPARSE_MODEL).query_embed
    scorer = TextCrossEncoder(RERANK_MODEL).rerank  # jina tiny: papers and web pages alike
    count = TokenCounter()                          # web pages are cut like the papers
    llm = make_llm()                                # Haiku 4.5: the rewrites and the answer

    def search_fn(query):
        return rerank(query, search(query, client, embed, sparse_embed, k=CANDIDATES), scorer)

    def grade_fn(question, hits):
        return jev_grade(question, hits)

    def answer_fn(question, hits):
        return answer(question, hits, llm)

    def rewrite_fn(question, last_query):
        return rewrite(question, last_query, llm)

    def web_fn(query):
        return web_hits(query, scorer, count)

    result = run_loop(question, search_fn, grade_fn, answer_fn, rewrite_fn, web_fn)

    print(f"\nquestion: {question}")
    print(f"path:     {' -> '.join(result.path)}")
    print(f"used web: {result.used_web}\n")
    print(result.answer.text)
    if result.answer.sources:
        print("\nsources")
    for s in result.answer.sources:
        print(f"  [{s.n}] {s.title[:60]}  ({s.pmcid}, p{s.page})  {s.url}")


if __name__ == "__main__":
    main()
