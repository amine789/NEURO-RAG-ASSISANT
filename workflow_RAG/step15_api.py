import logging                                      # failed checks are logged, never shown to the user as a crash

from fastapi import FastAPI, HTTPException                        # the web app: routes like POST /ask
from pydantic import BaseModel, Field               # the request and response shapes, checked automatically
from langfuse import observe                        # tracing: @observe makes a function a step (span) of the trace
from langfuse.langchain import CallbackHandler      # tracing: every Claude call (LangChain) recorded with its tokens and cost
from fastembed import SparseTextEmbedding, TextEmbedding    # setup: the search's embedders
from fastembed.rerank.cross_encoder import TextCrossEncoder # setup: the reranker
from qdrant_client import QdrantClient                      # setup: the search's database

from step3_chunk import TokenCounter                # setup: web pages are cut like the papers
from step4_index import EMBED_MODEL, SPARSE_MODEL   # setup: the models the chunks were embedded with
from step5_search import QDRANT_URL, search         # retrieve: dense top 20
from step6_answer import Answer, answer, make_llm   # generate: the cited answer (Haiku 4.5); Answer for a decline
from step8_rerank import CANDIDATES, RERANK_MODEL, rerank   # retrieve: reranked top 5 (jina tiny)
from step9_grade import jev_grade                   # grade: Jev's P(yes)
from step10_rewrite import rewrite                  # rewrite: a new search query (Haiku 4.5)
from step11_web import web_hits                     # web: Firecrawl on the 9 vetted sites
from step12_loop import run_loop                    # the corrective loop
from step13_on_topic import DECLINED, TOPIC_CUT, on_topic   # before the loop: decline off-topic questions


log = logging.getLogger(__name__)

MAX_QUESTION_CHARS = 1000   # a longer question is refused (422): it protects the Claude and Jev bill
# the 503 replies when a required service is down: they say WHICH one, so the user (or the person
# running the server) knows whether Qdrant or Claude is the problem. The project's words, unchanged.
SEARCH_DOWN = "Search is unavailable. Try again later."
ANSWER_DOWN = "Answering is unavailable. Try again later."


class SearchDown(Exception):
    """search_fn failed inside the loop (e.g. Qdrant is down): POST /ask answers 503 SEARCH_DOWN.

    Why a class of its own: run_loop doesn't catch search or answer errors (it can't go on without
    them), so they come out of run_loop as whatever Qdrant or LangChain raised. Wrapping each in its
    own class lets /ask tell them apart with two except blocks, without knowing those libraries' errors.
    """


class AnswerDown(Exception):
    """answer_fn failed inside the loop (e.g. Claude unreachable after its retries): POST /ask answers 503 ANSWER_DOWN."""


class AskRequest(BaseModel):
    """The body of POST /ask: the user's question.

    e.g. {"question": "Does Ythdf1 affect memory?"}
    FastAPI checks it before the route runs: a missing question, a non-string, an empty string or one
    longer than MAX_QUESTION_CHARS gets a 422 reply saying what's wrong, and no model is called.
    A question of only spaces passes this check; the route refuses it (it has nothing to search).
    """
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)


class SourceOut(BaseModel):
    """One source of an answer, as POST /ask returns it: what [n] in the answer points to.

    e.g. {"n": 1, "pmcid": "PMC6226095", "page": 6, "title": "Ythdf1 ...",
          "citation": "Shi H, et al. ... 2018", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC6226095/"}
    A web source: pmcid "web", page 0, citation = the site (e.g. "en.wikipedia.org"), url = the page.
    Built from step6_answer's Source; a missing or wrongly typed field fails loudly here instead of
    reaching the user, and the shape shows on the /docs page.
    """
    n: int
    pmcid: str
    page: int
    title: str
    citation: str
    url: str


class AskResponse(BaseModel):
    """The reply of POST /ask: the answer, its sources, and how the loop got there.

    answer: the cited answer, e.g. "Yes: mice lacking Ythdf1 learn worse [1]. ...", or the decline
      sentence (DECLINED), or "The papers don't cover this..." (the fallback, no sources).
    sources: one SourceOut per [n] in the answer, in order; [] when declined or not covered.
    path: the states the question went through, e.g. ["retrieve", "grade:good", "generate"],
      or ["declined"] (step12_loop.CragResult.path).
    used_web: True only when the answer was written from web pages.
    """
    answer: str
    sources: list[SourceOut]
    path: list[str]
    used_web: bool


# ---- setup: done ONCE, when the server starts (uvicorn imports this file), not for every request.
# Loading the embedders and the reranker takes seconds; each request then only uses them.
client = QdrantClient(url=QDRANT_URL)               # the papers' database (connects on first use)
embed = TextEmbedding(EMBED_MODEL).embed            # MiniLM: the question as 384 numbers
sparse_embed = SparseTextEmbedding(SPARSE_MODEL).query_embed   # search() needs it, dense mode doesn't use it
scorer = TextCrossEncoder(RERANK_MODEL).rerank      # jina tiny: papers and web pages alike
count = TokenCounter()                              # web pages are cut like the papers
llm = make_llm().with_config(callbacks=[CallbackHandler()])                                   # Haiku 4.5: the rewrites and the answer



# each step wrapped with the setup it needs, so run_loop only passes what changes (as in step12_loop.main)
@observe(name="retrieve")
def search_fn(query: str) -> list:
    """Dense top CANDIDATES (20) for the query, reranked to the best 5.

    Raises: SearchDown if anything fails (Qdrant down, the collection missing, the reranker): the
      original error is kept as its cause (raise ... from e), so the server log still shows it.
    """
    try:
        return rerank(query, search(query, client, embed, sparse_embed, k=CANDIDATES), scorer)
    except Exception as e:
        raise SearchDown() from e

@observe(name="generate")
def answer_fn(question: str, hits: list) -> Answer:
    """The cited answer from these hits (one Claude call).

    Raises: AnswerDown if the call fails (Claude unreachable after make_llm's retries, a bad key);
      the original error is kept as its cause.
    """
    try:
        return answer(question, hits, llm)
    except Exception as e:
        raise AnswerDown() from e

@observe(name="rewrite")
def rewrite_fn(question: str, last_query: str) -> str | None:
    """A new search query (one Haiku call); None if the rewrite failed."""
    return rewrite(question, last_query, llm)

@observe(name="web")
def web_fn(query: str) -> list:
    """The 5 best web chunks from the vetted sites; [] if the web search failed."""
    return web_hits(query, scorer, count)


@observe(name="grade")
def grade_fn(question: str, hits: list) -> float:
    """Jev's P(yes) that these hits answer the question; one "grade" step in the trace.

    A wrapper so the grade gets its own span (jev_grade lives in step9_grade, which stays free of
    Langfuse). Errors are not caught here: run_loop's grade() counts them as weak.
    e.g. grade_fn("Does Ythdf1 affect memory?", hits) -> 0.91
    """
    return jev_grade(question, hits)


@observe(name="on_topic")
def is_on_topic(question: str) -> bool:
    """True if the question is inside the assistant's scope; one "on_topic" step in the trace.

    Steps: P(on topic) from step13's on_topic (one Jev call), compared with TOPIC_CUT (0.5).
    If the check itself fails (Jev down, no key), the question is KEPT (True) and a warning is
    logged: never decline because a service is down.
    e.g. "Does sleep help memory?" -> True (0.99); "best sourdough recipe" -> False (0.02)
    """
    try:
        return on_topic(question) >= TOPIC_CUT
    except Exception as e:
        log.warning("on-topic check failed, question kept: %s", e)
        return True


app = FastAPI()


@app.get("/health")
def health() -> dict:
    """GET /health -> {"status": "ok"}: the server is up.

    Kubernetes (or anyone) calls it to check the server is alive. It touches no model, no Qdrant and
    no API, so it's instant and free, and says nothing about whether those services work.
    """
    return {"status": "ok"}


@app.post("/ask")
@observe(name="ask")
def ask(request: AskRequest) -> AskResponse:
    """POST /ask: one question in, the cited answer out, with the path the loop took.

    Steps:
      1. the question without surrounding spaces; empty after that (only spaces) -> 422.
      2. the on-topic check (step13): P(on topic) < TOPIC_CUT -> DECLINED, path ["declined"], no
         search and no Claude call. If the check fails (Jev down, no key), the question is kept.
      3. run_loop (step12): retrieve, grade, rewrite, web, fallback, generate.
      4. the answer's sources become SourceOut, and the AskResponse is returned.
    e.g. POST {"question": "Does Ythdf1 affect memory?"} ->
         {"answer": "Yes: ... [1]", "sources": [{"n": 1, "pmcid": "PMC6226095", ...}],
          "path": ["retrieve", "grade:good", "generate"], "used_web": false}
    Errors: 422 for a bad question (FastAPI's checks, or only spaces); 503 SEARCH_DOWN if the search
      failed, 503 ANSWER_DOWN if Claude failed (the real error goes to the server log). A failing
      grade, rewrite or web search never reaches the user: the loop degrades instead.
    A plain def, not async def: every step blocks (HTTP calls, the models), so FastAPI runs it in a
    worker thread and the server can still take other requests meanwhile.
    """
    question = request.question.strip()
    if not question:                                 # only spaces: nothing to search
        raise HTTPException(status_code=422, detail="The question is empty.")

    # row 10: an off-topic question is declined before anything else runs
    if not is_on_topic(question):                    # a failed check keeps the question (inside is_on_topic)
        return AskResponse(answer=DECLINED, sources=[], path=["declined"], used_web=False)

    try:
        crag = run_loop(question, search_fn, grade_fn, answer_fn, rewrite_fn, web_fn)
        result, path, used_web = crag.answer, crag.path, crag.used_web
    except SearchDown:
        log.exception("search failed")
        raise HTTPException(status_code=503, detail=SEARCH_DOWN)
    except AnswerDown:
        log.exception("answer failed")
        raise HTTPException(status_code=503, detail=ANSWER_DOWN)

    sources = [SourceOut(n=s.n, pmcid=s.pmcid, page=s.page, title=s.title, citation=s.citation, url=s.url)
                   for s in result.sources]
    return AskResponse(answer=result.text, sources=sources, path=path, used_web=used_web)
