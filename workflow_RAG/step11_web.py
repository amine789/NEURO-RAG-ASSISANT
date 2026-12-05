"""Stage 10: web: when rewriting doesn't help, search a few vetted websites with Firecrawl.

A rebuild of web_hits() in src/neuro_rag/crag/loop.py (row 9), for understanding. The last resort of
the corrective loop, for questions the 52 papers can't answer (e.g. "How does dopamine loss in the
substantia nigra cause Parkinson's motor symptoms?"). The answer then cites web pages, marked as web.

Firecrawl (firecrawl.dev) does search AND scraping in one call: it finds pages on the allowed sites
and returns each page's text as markdown, so no separate fetch-and-clean step is needed. The web
pages are then cut into chunks like the papers (step3_chunk.py) and reranked like the papers
(step8_rerank.py), so Claude gets 5 chunks either way.
"""
import logging                                      # a failed web search is logged, not raised
import os                                           # FIRECRAWL_API_KEY, read from the environment
import sys                                          # main(): the query from the command line
import time                                         # main(): how long the web search takes
from dataclasses import replace                     # Hit is frozen: a copy with the reranker's score
from urllib.parse import urlparse                   # the hostname of each result's URL

import requests                                     # the one HTTP call to Firecrawl
from dotenv import load_dotenv                      # puts .env's keys into the environment
from fastembed.rerank.cross_encoder import TextCrossEncoder   # main(): the reranker

from step3_chunk import TokenCounter, make_units, pack_units  # web pages are cut like the papers
from step5_search import Hit                        # web chunks are Hits too, with pmcid "web"
from step8_rerank import RERANK_MODEL               # main(): jina tiny, the same reranker as the papers

load_dotenv()                                       # the key is only ever read from .env, never printed
log = logging.getLogger(__name__)

FIRECRAWL_SEARCH = "https://api.firecrawl.dev/v2/search"   # one call: search + each page's text
WEB_PAGES = 5           # pages asked for per web search (about 6 Firecrawl credits; free plan: 1,000 a month)
WEB_TIMEOUT = (5, 30)   # (connect, read) seconds: scraping 5 pages is slow (the web path's target is
                        # <= 30 s); a dead route fails after 5 s instead of hanging
MAX_PAGE_CHARS = 20000  # only a page's first 20,000 characters are chunked: a long Wikipedia page would
                        # otherwise give hundreds of chunks for the CPU reranker
# the only sites the web fallback keeps ("vetted web sources", roadmap): the project's 9, unchanged
WEB_DOMAINS = [
    "pubmed.ncbi.nlm.nih.gov",
    "pmc.ncbi.nlm.nih.gov",
    "www.ncbi.nlm.nih.gov",
    "www.nature.com",
    "www.science.org",
    "www.cell.com",
    "elifesciences.org",
    "www.jneurosci.org",
    "en.wikipedia.org",
]


def web_hits(query: str, scorer, count: TokenCounter, k: int = 5) -> list[Hit]:
    """Searches the vetted sites with Firecrawl and returns the k best web chunks as Hits; [] if that fails.

    Steps:
      1. one POST to FIRECRAWL_SEARCH, header "Authorization: Bearer <FIRECRAWL_API_KEY>", body
           {"query": query, "limit": 5, "includeDomains": WEB_DOMAINS,
            "scrapeOptions": {"formats": ["markdown"]}}
         includeDomains: Firecrawl searches only those sites; scrapeOptions: it also returns each
         page's text, as markdown.
      2. the results are in data.web: e.g. [{"url": "https://en.wikipedia.org/wiki/...",
         "title": "...", "markdown": "# ...", ...}, ...].
      3. each result's hostname is checked against WEB_DOMAINS AGAIN, here in our code: if
         Firecrawl's filter ever changes or fails, an unvetted page still can't get in. Results with
         no markdown (nothing to read) are dropped too.
      4. each page's first MAX_PAGE_CHARS characters are cut like the papers (step3_chunk:
         sentences packed into chunks of at most 200 tokens) and each chunk becomes a Hit:
           chunk_id "web-<result n>-c<chunk i>", pmcid "web", page 0, title = the page title (or the
           domain), citation = the domain, license "", score 0.0 for now, url = the page.
      5. all the chunks are reranked against the query (step8_rerank's model) and the k best are
         returned, each with the reranker's score.

    Worked example: web_hits("dopamine loss substantia nigra Parkinson's motor symptoms", ...)
      -> 5 pages from e.g. en.wikipedia.org and pmc.ncbi.nlm.nih.gov -> ~150 chunks -> reranked ->
         [Hit(chunk_id="web-0-c3", pmcid="web", page=0, title="Parkinson's disease",
              citation="en.wikipedia.org", license="", text="...", score=4.2,
              url="https://en.wikipedia.org/wiki/Parkinson%27s_disease"), ...]   (illustrative)

    Args:
      query: the last search query (by then a rewrite of the question).
      scorer: (query, texts) -> scores, TextCrossEncoder(RERANK_MODEL).rerank.
      count: a TokenCounter (step3_chunk), as the papers were chunked with.
      k: how many chunks to return (5, as for the papers).
    Returns: up to k Hits, best reranker score first; [] if the search failed or kept nothing.
    Raises: nothing for a failed search: a missing key, a network error, a timeout, a non-200 (e.g.
      402 when the credits run out) or an odd reply is logged and returns []. The loop grades []
      as weak, so the answer becomes "not covered" instead of a crash.
    Cost: about 6 Firecrawl credits a call.
    """
    body = {"query": query, "limit": WEB_PAGES, "includeDomains": WEB_DOMAINS,
            "scrapeOptions": {"formats": ["markdown"]}}
    try:
        headers = {"Authorization": f"Bearer {os.environ['FIRECRAWL_API_KEY']}"}
        response = requests.post(FIRECRAWL_SEARCH, json=body, headers=headers, timeout=WEB_TIMEOUT)
        response.raise_for_status()
        results = response.json()["data"]["web"]
    except (KeyError, ValueError, TypeError, requests.RequestException) as e:   # no key, network, non-200, odd reply
        log.warning("web search failed, treated as weak: %s", e)
        return []

    hits = []
    for n, result in enumerate(results):
        url = result.get("url") or ""
        domain = urlparse(url).hostname                 # "https://en.wikipedia.org/wiki/X" -> "en.wikipedia.org"
        if domain not in WEB_DOMAINS or not result.get("markdown"):   # only vetted sites, only pages with text
            continue
        texts = pack_units(make_units(result["markdown"][:MAX_PAGE_CHARS], count))   # 200-token chunks
        hits += [Hit(f"web-{n}-c{i}", "web", 0, result.get("title") or domain, domain, "", text, 0.0, url)
                 for i, text in enumerate(texts)]
    if not hits:
        return []
    scores = scorer(query, [h.text for h in hits])
    return sorted((replace(h, score=float(s)) for h, s in zip(hits, scores)),
                  key=lambda h: h.score, reverse=True)[:k]


def main() -> None:
    """Runs one web search and prints the 5 chunks the loop would grade.

    Usage: python workflow_RAG/step11_web.py "dopamine loss substantia nigra Parkinson's motor symptoms"
    Prints each hit's rank, reranker score, domain, page title and the start of its text, then the
    time taken. Prints "no web hits" if the search failed (the warning above says why) or kept nothing.
    Exits with a usage message if no query is given.
    Needs: FIRECRAWL_API_KEY in .env. Costs about 6 Firecrawl credits.
    """
    if len(sys.argv) < 2:
        sys.exit('usage: python workflow_RAG/step11_web.py "<query>"')
    query = sys.argv[1]
    logging.basicConfig(level=logging.WARNING)      # show web_hits' warning if the search fails

    scorer = TextCrossEncoder(RERANK_MODEL).rerank
    count = TokenCounter()
    t0 = time.perf_counter()
    hits = web_hits(query, scorer, count)
    seconds = time.perf_counter() - t0

    print(f"query: {query}\n")
    if not hits:
        print("no web hits")
    for i, hit in enumerate(hits, start=1):
        print(f"  [{i}] {hit.score:7.3f}  {hit.citation:<24}  {hit.title[:40]!r}")
        print(f"       {hit.text[:90]!r}")
        print(f"       {hit.url}")
    print(f"\n{len(hits)} web hits in {seconds:.1f} s")


if __name__ == "__main__":
    main()
