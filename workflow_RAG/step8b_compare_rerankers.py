import time                                                 # load time and ms per question

from fastembed import SparseTextEmbedding, TextEmbedding    # the search's embedders
from fastembed.rerank.cross_encoder import TextCrossEncoder # loads each reranker model
from qdrant_client import QdrantClient

from step4_index import EMBED_MODEL, SPARSE_MODEL           # the models the chunks were embedded with
from step5_search import QDRANT_URL, search                 # dense search, top 20 for the reranker
from step5b_compare import check, load_questions            # paper@5 / page@5, the eval questions
from step8_rerank import CANDIDATES, rerank                 # 20 candidates; re-score and keep 5


questions = [q for q in load_questions() if not q["type"].startswith("multilingual_")]


RERANKERS = ["Xenova/ms-marco-MiniLM-L-6-v2", "jinaai/jina-reranker-v1-tiny-en",
             "jinaai/jina-reranker-v1-turbo-en", "BAAI/bge-reranker-base"]



def main():
    """Dense search alone, then dense top 20 + each reranker, on the 36 English questions; one table.

    Steps:
      1. connect to Qdrant and load the embedders once.
      2. for each row ("none" = plain dense top 5, then each model in RERANKERS):
           load the model (timed: the first run also downloads it), then for each question search
           (k=20 when reranking, 5 when not), rerank, check() -> count paper and page hits;
           ms per question = search + rerank time / 36.
         A progress line is printed while each model loads and runs (flush=True: shown at once,
         not held back until the end), so a long download doesn't look like a hang.
      3. print the table: hits out of 36, the change against plain dense (e.g. +2), ms per
         question and load time. Target for the "none" row: 32/36 papers, 24/36 pages (SE-11).

    Prints, e.g. (layout only; the reranker numbers here are made up, not a measured run):
        reranker                            paper@5        page@5        ms/q   load s
        none (dense)                        32/36          24/36           12        –
        Xenova/ms-marco-MiniLM-L-6-v2       33/36 (+1)     26/36 (+2)      85      1.2
    Raises: qdrant_client errors if Qdrant is down; fastembed errors if a model can't be downloaded.
    """
    client = QdrantClient(url=QDRANT_URL)
    embed = TextEmbedding(EMBED_MODEL).embed                 # loaded once, used for every model's run
    sparse_embed = SparseTextEmbedding(SPARSE_MODEL).query_embed
    n = len(questions)
    rows = []                                                # (name, papers, pages, ms, load_s)

    for model in [None] + RERANKERS:                         # None = plain dense, the baseline row
        name = model or "none (dense)"
        print(f"[{len(rows) + 1}/{len(RERANKERS) + 1}] {name}: loading ...", end=" ", flush=True)
        t0 = time.perf_counter()
        scorer = TextCrossEncoder(model).rerank if model else None   # load once per model
        load_s = time.perf_counter() - t0

        print(f"running {n} questions ...", end=" ", flush=True)
        papers = pages = 0
        t1 = time.perf_counter()
        for q in questions:
            # 20 candidates when reranking (the reranker needs more than it keeps), 5 for plain dense
            hits = search(q["question"], client, embed, sparse_embed, k=CANDIDATES if scorer else 5)
            if scorer:
                hits = rerank(q["question"], hits, scorer)
            paper_hit, page_hit = check(q, hits)
            papers += paper_hit
            pages += page_hit
        ms = (time.perf_counter() - t1) / n * 1000
        print("done", flush=True)
        rows.append((name, papers, pages, ms, load_s if model else None))

    base_papers, base_pages = rows[0][1], rows[0][2]         # plain dense: what each reranker adds to

    def cell(hits: int, base: int, is_base: bool) -> str:
        """e.g. "33/36 (+1)"; the baseline row has no change shown."""
        return f"{hits}/{n}" if is_base else f"{hits}/{n} ({hits - base:+d})"

    print(f"\nRerankers on {n} English questions (dense top {CANDIDATES} -> reranked top 5)\n")
    print(f"{'reranker':<36}{'paper@5':<15}{'page@5':<15}{'ms/q':>6}{'load s':>9}")
    print("-" * 81)
    for i, (name, papers, pages, ms, load_s) in enumerate(rows):
        load = f"{load_s:.1f}" if load_s is not None else "–"
        print(f"{name:<36}{cell(papers, base_papers, i == 0):<15}{cell(pages, base_pages, i == 0):<15}"
              f"{ms:>6.0f}{load:>9}")
    print("-" * 81)
    print("target for the dense row (SE-11, 2026-11-04): 32/36 papers, 24/36 pages")


if __name__ == "__main__":
    main()
