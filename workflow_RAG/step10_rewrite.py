"""Stage 9: rewrite: when the grade is weak, Haiku turns the question into a better search query.

A rebuild of rewrite() in src/neuro_rag/crag/loop.py (row 9), for understanding. Only the SEARCH
QUERY changes: the answer (step6_answer.py) still answers the user's question as asked.
  "why do i forget stuff when im tired"
  -> "effects of sleep deprivation on memory consolidation and hippocampal function"
     (the project's real rewrite, CR-11, 2026-11-22)
At most 2 rewrites per question (the loop counts them, a later stage); then the web.
"""
import logging                                      # a failed rewrite is logged, not raised
import sys                                          # main(): the question from the command line

from fastembed import SparseTextEmbedding, TextEmbedding    # main(): the search's embedders
from fastembed.rerank.cross_encoder import TextCrossEncoder # main(): the reranker
from qdrant_client import QdrantClient                      # main(): the search's database

from step4_index import EMBED_MODEL, SPARSE_MODEL          # main(): the models the chunks were embedded with
from step5_search import QDRANT_URL, search                # main(): dense top 20
from step6_answer import make_llm                          # main(): Haiku 4.5, the rewriter
from step8_rerank import CANDIDATES, RERANK_MODEL, rerank  # main(): reranked top 5
from step9_grade import GRADE_CUT, jev_grade               # main(): is the new search better?

log = logging.getLogger(__name__)

# The rewriter's instructions: the project's prompt, word for word (choice 22; v2's validated
# prompt plus the last query). {last} is "" on the first rewrite, LAST_QUERY on the second. The last
# query goes BEFORE "Question:" and the prompt ends with "Query:": placed after the question, Haiku
# read it as a new instruction and replied "I'm ready. Please provide the user's question..." (found
# by the project's CR-12, 2026-11-22: all 9 web searches got that reply as their query).
REWRITE_PROMPT = """You rewrite a user's question into a search query for a collection of scientific papers on the hippocampus and memory.

Rules:
- Write the query in English, whatever language the question is in.
- Replace everyday words with the terms the papers would use (for example "fear center" becomes "amygdala").
- Keep every specific term from the question unchanged: gene and protein names, brain regions, species, methods.
- Keep the question's meaning. Don't answer it, don't add claims, and don't narrow it to one hypothesis.
- Write one line, at most 30 words: a short question or phrase. Reply with the query only.

Examples:
Question: why do I keep forgetting where I put my keys?
Query: everyday forgetting of object locations; spatial memory retrieval and the hippocampus

Question: Est-ce que le stress abîme la mémoire ?
Query: effects of chronic stress on memory and hippocampal function
{last}
Question: {question}
Query:"""

# added only from the second rewrite on, when the last query was itself a rewrite
LAST_QUERY = """
This query was already tried and found nothing useful; write a different one: {query}
"""

MAX_WORDS = 60      # a longer reply is not a query (the model answered or explained): a failed rewrite


def rewrite(question: str, last_query: str, llm) -> str | None:
    """Rewrites the question into a cleaner search query with one Haiku call; None if that fails.

    Steps:
      1. fill REWRITE_PROMPT with the question. If last_query differs from the question, the last
         search already used a rewrite (this is the 2nd rewrite), so LAST_QUERY is added before
         "Question:": Haiku is told that wording found nothing and writes a different one.
      2. llm.invoke(prompt): one call to Haiku 4.5 (make_llm() from step6_answer.py). A plain string
         is a valid LangChain input: it is sent as one user message.
      3. clean the reply: whitespace collapsed to single spaces; a leading "Query:" removed (the
         examples end with "Query:", so the model may repeat it); surrounding quotes removed.
      4. reject it (None) if empty or longer than MAX_WORDS words: then Haiku answered or explained
         instead of writing a query.

    Worked examples:
      1st rewrite: rewrite("why do i forget stuff when im tired", "why do i forget stuff when im tired", llm)
        -> last_query == question, so no LAST_QUERY; Haiku replies e.g.
           'Query: "effects of sleep deprivation on memory consolidation and hippocampal function"'
        -> cleaned: "effects of sleep deprivation on memory consolidation and hippocampal function"
      2nd rewrite: rewrite(question, "effects of sleep deprivation on memory consolidation ...", llm)
        -> LAST_QUERY added with that query; Haiku must try other words.

    Args:
      question: the user's question, as asked (always the original, never a rewrite).
      last_query: the query the last search used: the question itself on the 1st rewrite.
      llm: anything with .invoke(prompt) returning a message with .content (make_llm()).
    Returns: the new query (str), or None if the call failed or the reply wasn't a query.
    Raises: nothing. Any exception from the call (network, rate limit, missing key) is logged and
      returns None: the loop then keeps the last query and moves on, so a rewriter outage degrades
      the answer instead of crashing the request.
    Cost: about 400 tokens in, 20 out: about $0.0005 with Haiku 4.5, and only after a weak grade.
    """
    last = LAST_QUERY.format(query=last_query) if last_query != question else ""
    try:
        reply = llm.invoke(REWRITE_PROMPT.format(question=question, last=last)).content
    except Exception as e:                          # a failed rewrite is not a crash
        log.warning("rewrite failed, last query kept: %s", e)
        return None
    query = " ".join(str(reply).split()).removeprefix("Query:").strip().strip('"\'')
    if not query or len(query.split()) > MAX_WORDS:
        log.warning("rewrite unusable, last query kept: %r", query[:100])
        return None
    return query


def main() -> None:
    """Shows what rewriting does for one question: each query, its chunks' grade, up to 2 rewrites.

    Usage: python workflow_RAG/step10_rewrite.py "why do i forget stuff when im tired"
    Steps (the loop's retrieve -> grade -> rewrite part, by hand):
      1. query = the question; search dense top 20, rerank to 5, grade with Jev; print the query,
         the top chunk ids and P(yes).
      2. up to 2 times: rewrite(question, query, llm) -> a new query (the 2nd rewrite is told the
         1st found nothing); search, rerank and grade again with the NEW query; print the same.
         A failed rewrite (None) keeps the last query, as the loop will.
    Unlike the loop, it runs both rewrites even after a good grade, so you see each one; the loop
    stops at the first good grade.
    Exits with a usage message if no question is given.
    Needs: Qdrant with papers_workflow, ANTHROPIC_API_KEY and OPENROUTER_API_KEY in .env.
    Costs about $0.001 (2 Haiku rewrites, 3 Jev grades).
    """
    if len(sys.argv) < 2:
        sys.exit('usage: python workflow_RAG/step10_rewrite.py "<question>"')
    question = sys.argv[1]

    client = QdrantClient(url=QDRANT_URL)
    embed = TextEmbedding(EMBED_MODEL).embed
    sparse_embed = SparseTextEmbedding(SPARSE_MODEL).query_embed
    scorer = TextCrossEncoder(RERANK_MODEL).rerank
    llm = make_llm()

    def show(label: str, query: str) -> None:
        """Search with this query, grade the chunks against the ORIGINAL question, print both."""
        hits = rerank(query, search(query, client, embed, sparse_embed, k=CANDIDATES), scorer)
        p_yes = jev_grade(question, hits)       # graded against what the user asked, not the query
        verdict = "good" if p_yes >= GRADE_CUT else "weak"
        print(f"\n{label}: {query}")
        print(f"  chunks: {', '.join(h.chunk_id for h in hits)}")
        print(f"  Jev P(yes) = {p_yes:.3f} -> {verdict}")

    print(f"question: {question}")
    query = question
    show("search 1 (the question as asked)", query)
    for n in (1, 2):
        new = rewrite(question, query, llm)
        if new is None:
            print(f"\nrewrite {n}: failed, last query kept (see the warning above)")
            continue
        query = new
        show(f"search {n + 1} (rewrite {n})", query)


if __name__ == "__main__":
    main()
