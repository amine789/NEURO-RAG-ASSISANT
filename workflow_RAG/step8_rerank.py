"""Stage 7: rerank: dense search fetches 20 chunks, a cross-encoder re-scores them, the best 5 are kept.

A rebuild of the reranker in src/neuro_rag/retrieval/search.py (row 8), for understanding.

Why two stages:
  - dense search (step5_search.py) embeds the question and each chunk SEPARATELY, then compares the
    two vectors: fast enough for all 4,313 chunks, but rough (one vector per text loses detail);
  - a cross-encoder reads the question and one chunk TOGETHER, in one pass, and outputs one relevance
    score: much better at "does this chunk answer this question?", but one model run per chunk, so
    far too slow for 4,313. Dense narrows to 20, the cross-encoder picks the 5.
The project's result: correctness 0.67 -> 0.78, page@5 0.67 -> 0.72 (eval of 2026-11-18).
Used by step8b_compare_rerankers.py (which reranker?) and step7_eval.py (the full eval).
"""
from dataclasses import replace

from fastembed.rerank.cross_encoder import TextCrossEncoder

# chosen 2026-12-05 over the project's Xenova/ms-marco-MiniLM-L-6-v2: correctness tied over 3 eval runs
# (0.763 vs 0.767), better retrieval (paper@5 0.94 vs 0.89, page@5 0.75 vs 0.72) and faster (128 vs 145 ms)
RERANK_MODEL = "jinaai/jina-reranker-v1-tiny-en"   # 0.13 GB, runs on the CPU
K = 5                                               # chunks kept: what Claude will read
CANDIDATES = 20                                     # chunks dense search fetches for the reranker


def rerank(question: str, hits: list, scorer, k: int = K) -> list:
    """Re-scores the hits against the question with a cross-encoder and returns the best k.

    Steps:
      1. scores = scorer(question, [each hit's text]): the cross-encoder reads (question, text) for
         every hit and returns one number per hit, in the same order as hits. Higher = more relevant.
         The numbers are raw model outputs (logits), e.g. 7.9 or -10.8: only their ORDER matters,
         they are not probabilities and not comparable across models.
      2. zip pairs each hit with its score; replace(h, score=float(s)) makes a COPY of the hit with
         the new score (Hit is frozen, so it can't be changed in place). float(): the model returns
         numpy float32, which json can't write.
      3. sort the copies by score, highest first, keep the first k.

    Worked example (k=2; illustrative numbers, not a measured run), dense hits with their cosines:
        h0 PMC11319347-p1-c0 0.71,  h1 PMC6226095-p6-c1 0.69,  h2 PMC6226095-p2-c3 0.62
      scorer -> [1.2, 4.8, 7.9]
      -> [h2 with score 7.9, h1 with score 4.8]: the 3rd dense hit is now 1st, h0 is dropped.
      Each returned hit's .score is now the reranker's, no longer the cosine.

    Args:
      question: e.g. "Does Ythdf1 affect memory?".
      hits: from step5_search.search(..., k=CANDIDATES), best dense match first.
      scorer: TextCrossEncoder(model).rerank, loaded once by the caller (loading takes seconds,
        scoring 20 chunks a fraction of one); passed in so any reranker model can be compared.
      k: how many to keep (default 5).
    Returns: at most k hits, best reranker score first, e.g. [Hit(chunk_id="PMC6226095-p2-c3", ...,
      score=7.9), ...]. Fewer than k if fewer hits came in; [] for no hits (the scorer isn't called).
    Raises: whatever the model raises (e.g. it can't be downloaded); not caught here.
    """
    if not hits:
        return []
    scores = scorer(question, [h.text for h in hits])               # one score per hit, same order
    rescored = [replace(h, score=float(s)) for h, s in zip(hits, scores)]
    return sorted(rescored, key=lambda h: h.score, reverse=True)[:k]
