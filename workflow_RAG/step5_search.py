"""Stage 4: search: a question in, the k most relevant chunks out (with paper, page, citation, score).

A rebuild of src/neuro_rag/retrieval/search.py (without the reranker: that is stage 7), for
understanding. It reads the "papers_workflow" collection that step4_index.py built.

Two modes:
  - dense: the question is embedded with MiniLM (the same model the chunks were embedded with), and
    Qdrant returns the k chunks whose vectors point in the closest direction (cosine similarity).
    Finds MEANING: "memory loss" can match "amnesia".
  - hybrid: two candidate lists of 20, one dense and one BM25 (exact words, rare words weigh more),
    merged by Reciprocal Rank Fusion (RRF). Finds meaning AND exact words like "Ythdf1".
The project measured both (SE-11, 36 questions): dense won by one page, so dense is the default.

    docker compose -f workflow_RAG/docker-compose.yml up -d qdrant
    python workflow_RAG/step5_search.py "Ythdf1 and memory"
"""
import os
import sys                                          # the question from the command line
from dataclasses import dataclass

from fastembed import SparseTextEmbedding, TextEmbedding   # same embedders as step4_index.py
from qdrant_client import QdrantClient
from qdrant_client.models import Fusion, FusionQuery, Prefetch, SparseVector

from step4_index import COLLECTION, EMBED_MODEL, SPARSE_MODEL   # search must use what indexing used


QDRANT_URL = os.environ.get("QDRANT_URL", "http://localhost:6333")
K = 5               # chunks returned: what Claude will read for its answer
PREFETCH = 20       # hybrid: candidates taken from each list (dense, BM25) before fusing


@dataclass(frozen=True)
class Hit:
    """One search result: a chunk, where it comes from, and how well it matched.

    Fields are the point's payload (written by step4_index.write_chunks) plus Qdrant's score:
      chunk_id "PMC6226095-p6-c1", pmcid "PMC6226095", page 6, title, citation, license, text;
      score: dense mode, the cosine similarity (e.g. 0.71, higher = closer);
             hybrid mode, the RRF score (e.g. 0.58), only meaningful as a ranking, not a similarity.
    frozen=True: a Hit can't be changed after it is made (results are read, never edited).
    url: added for stage 10's web hits (their page's address); "" for paper hits, whose link is
      built from the pmcid. A default, so search() and every earlier step are unchanged.
    """
    chunk_id: str
    pmcid: str
    page: int
    title: str
    citation: str
    license: str
    text: str
    score: float
    url: str = ""


def search(question: str, client: QdrantClient, embed, sparse_embed, k: int = K,
           mode: str = "dense", name: str = COLLECTION) -> list[Hit]:
    """Returns the k chunks that best match the question, best first.

    Steps:
      1. embed([question]) -> one dense vector of 384 numbers (the same MiniLM as the chunks: a
         question embedded by another model would land in a different "space", and distances would
         mean nothing).
      2. dense mode: client.query_points(using="dense", limit=k): Qdrant compares that vector with
         all 4,313 chunk vectors by cosine and returns the k closest.
      3. hybrid mode: two Prefetch queries of PREFETCH (20) each, one on "dense", one on "bm25"
         (the question's words as a sparse vector), then FusionQuery(RRF) merges the two lists:
         each chunk scores, summed over the lists, 1 / (rank + 1) with rank counted from 1 (Qdrant's
         RRF constant is 2 with ranks from 0; the textbook uses 60): 1st = 0.5, 2nd = 0.333, 3rd = 0.25.
         A chunk ranked high in both wins; a chunk in only one list can still make it.
         e.g. "Ythdf1 and memory": PMC6226095-p4-c3 was 1st in BM25 (0.5) and 11th in dense (1/12)
         -> 0.583; p37-c0 was 2nd in dense and not in BM25's 20 -> 0.333. RRF uses only ranks, so the two very different
         score scales (cosine ~0.7 vs BM25 ~12) never need to be made comparable.
      4. each returned point's payload + score -> a Hit.

    Args:
      question: e.g. "Does Ythdf1 affect memory?"; leading/trailing spaces are removed.
      client: QdrantClient(url=QDRANT_URL).
      embed: TextEmbedding(EMBED_MODEL).embed.
      sparse_embed: SparseTextEmbedding(SPARSE_MODEL).query_embed. query_embed, not embed: a
        question's BM25 vector just marks which words it has (weight 1 each); the length and
        repetition weighting belongs to the chunks, done at indexing.
      k: how many hits (default 5). mode: "dense" or "hybrid". name: the collection.
    Returns: e.g. [Hit(chunk_id="PMC6226095-p6-c1", pmcid="PMC6226095", page=6, ..., score=0.71), ...],
      at most k, best first.
    Raises: ValueError for an unknown mode or an empty question; qdrant_client errors if Qdrant is down
      or the collection doesn't exist (run step4_index.py first).
    """
    if mode not in ("dense", "hybrid"):
        raise ValueError(f"unknown mode: {mode}")
    question = question.strip()
    if not question:
        raise ValueError("empty question")

    dense = list(embed([question]))[0].tolist()          # the question as 384 numbers
    if mode == "dense":
        points = client.query_points(name, query=dense, using="dense", limit=k, with_payload=True).points
    else:
        s = list(sparse_embed([question]))[0]            # the question's words as a sparse vector
        points = client.query_points(
            name,
            prefetch=[
                Prefetch(query=dense, using="dense", limit=PREFETCH),
                Prefetch(query=SparseVector(indices=s.indices.tolist(), values=s.values.tolist()),
                         using="bm25", limit=PREFETCH),
            ],
            query=FusionQuery(fusion=Fusion.RRF),        # merge the two lists by rank
            limit=k,
            with_payload=True,
        ).points

    fields = ("chunk_id", "pmcid", "page", "title", "citation", "license", "text")
    return [Hit(**{f: p.payload[f] for f in fields}, score=p.score) for p in points]


def main() -> None:
    """Prints the top K hits for one question, dense first, then hybrid, to compare the two.

    Usage: python workflow_RAG/step5_search.py "Ythdf1 and memory"
    One line per hit: rank, score, chunk_id, the first 70 characters of its text, e.g.
        1  0.7090  PMC6226095-p6-c1  Ythdf1-KO mice show impaired learning and memory ...
    A chunk in both lists was found by meaning; one only in hybrid was pulled up by BM25's exact words.
    Exits with a usage message if no question is given.
    """
    if len(sys.argv) < 2:
        sys.exit('usage: python workflow_RAG/step5_search.py "<question>"')
    question = sys.argv[1]

    client = QdrantClient(url=QDRANT_URL)
    embed = TextEmbedding(EMBED_MODEL).embed                 # loaded once, used by both searches
    sparse_embed = SparseTextEmbedding(SPARSE_MODEL).query_embed

    for mode in ("dense", "hybrid"):
        print(f"\n{mode}:")
        for rank, hit in enumerate(search(question, client, embed, sparse_embed, mode=mode), 1):
            print(f"  {rank}  {hit.score:.4f}  {hit.chunk_id:<22}  {hit.text[:70]}")


if __name__ == "__main__":
    main()
