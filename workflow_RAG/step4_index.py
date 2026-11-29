"""Stage 3: turn every chunk into vectors and store them in Qdrant, ready to search.

A rebuild of src/neuro_rag/ingest/index.py (and the indexing half of build.py), for understanding.

Each chunk gets two vectors:
  - dense (384 numbers, from the MiniLM embedding model): captures MEANING, so "memory loss" can
    find a chunk about "amnesia" with no word in common;
  - sparse BM25 (which words it contains, weighted by how rare each word is in the collection):
    captures exact WORDS, so a gene name like "Ythdf1" is matched precisely.
Both are stored in one Qdrant point, with the chunk's text, paper, page, title, citation and
licence as its payload, so a search returns everything an answer needs to cite.

    docker compose up -d qdrant                    # the vector database, from the project's compose file
    python workflow_RAG/step4_index.py             # stages 1-3 for every kept paper (~4 min on a laptop CPU)

Writes to its own collection, "papers_workflow": the project's "papers" collection is what the API
and every eval read, and rebuilding it would overwrite the index those numbers were measured on.
"""
import csv                                          # the catalog: each paper's title, citation, licence
import os
import time                                         # how long the whole build takes
import uuid                                        # fixed point ids derived from chunk ids
from pathlib import Path

from fastembed import SparseTextEmbedding, TextEmbedding   # dense and BM25 embedders, run locally on the CPU
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, Modifier, PointStruct, SparseVector, SparseVectorParams, VectorParams

from step2_parse import parse_all       # stage 1: every kept paper -> its pages of clean text
from step3_chunk import TokenCounter, chunk_page   # stage 2: one page -> its chunks of <= 200 tokens


HERE = Path(__file__).parent
QDRANT_URL = os.environ.get("QDRANT_URL", "http://localhost:6333")   # docker-compose service "qdrant"
COLLECTION = "papers_workflow"      # NOT "papers": that one is the project's live, measured index

EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"   # the same model step3_chunk.py counts tokens with
EMBED_SIZE = 384                    # MiniLM turns any text into 384 numbers
SPARSE_MODEL = "Qdrant/bm25"        # BM25 word weights, as fastembed provides them
BATCH = 64                          # chunks embedded and written per round trip: fast, and light on memory


def point_id(chunk_id: str) -> str:
    """A fixed Qdrant point id for a chunk, derived from its readable chunk id.

    Qdrant ids must be integers or UUIDs, not strings like "PMC6226095-p6-c1". uuid5 hashes a name
    (here the chunk id, within the standard URL namespace) into a UUID: the same chunk id always
    gives the same UUID, on every machine and every rebuild. So writing a chunk twice overwrites
    its point instead of duplicating it, and ids stay comparable across builds.

    e.g. point_id("PMC6226095-p6-c1") -> "5f0c...-...": always this one for this chunk.
    (uuid4 would be random: every rebuild would create new ids.)
    """
    return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))


def recreate_collection(client: QdrantClient, name: str = COLLECTION) -> None:
    """Deletes the collection if it exists, then creates it empty, with room for both vector types.

    A Qdrant collection is like a table whose rows (points) each hold named vectors plus a payload.
    This one declares:
      - "dense": vectors of EMBED_SIZE (384) numbers, compared by COSINE similarity, i.e. by the
        angle between two vectors (same direction = same meaning), ignoring their length;
      - "bm25": sparse vectors (only the words a chunk contains, each with a weight), with the
        IDF modifier: Qdrant itself multiplies each word's weight by how rare the word is across the
        whole collection (inverse document frequency), so "ythdf1" counts far more than "the".
        That's why the collection must know it is BM25: the rarity is computed from all chunks.
    Deleting first makes every build start clean (no leftover points from an older chunking).

    Args: client, a QdrantClient connected to QDRANT_URL; name, the collection (papers_workflow).
    Raises: qdrant_client errors if Qdrant isn't running (connection refused).
    """
    if client.collection_exists(name):
        client.delete_collection(name)
    client.create_collection(
        name,
        vectors_config={"dense": VectorParams(size=EMBED_SIZE, distance=Distance.COSINE)},
        sparse_vectors_config={"bm25": SparseVectorParams(modifier=Modifier.IDF)},
    )


def load_catalog() -> dict[str, dict]:
    """Each kept paper's title, citation and licence, by pmcid, from the catalog.

    The catalog (step1_collect.py's candidates.csv, else the project's) is the only source of these
    three fields: never the PDF's own metadata, which is often missing or wrong.
    Returns: e.g. {"PMC6226095": {"title": "m6A facilitates ...", "citation": "Nature. ...",
      "license": "TDM"}, ...}.
    """
    path = HERE / "data" / "candidates.csv"
    if not path.exists():
        path = HERE.parent / "data" / "candidates.csv"
    with path.open(newline="", encoding="utf-8") as f:
        return {r["pmcid"]: {"title": r["title"], "citation": r["citation"], "license": r["license"]}
                for r in csv.DictReader(f) if r["keep"].strip().lower() == "yes"}


def write_chunks(client: QdrantClient, chunks: list, catalog: dict[str, dict], embed, sparse_embed,
                 name: str = COLLECTION) -> int:
    """Embeds the chunks in batches and stores each as one Qdrant point: two vectors and a payload.

    For each batch of BATCH (64) chunks:
      1. embed(texts): one dense vector per chunk, 384 numbers (numpy arrays, made plain lists);
      2. sparse_embed(texts): one BM25 vector per chunk: the token ids present (indices) and their
         weights (values), e.g. indices [1023, 88412, ...], values [1.69, 1.12, ...];
      3. one PointStruct per chunk:
           id      = point_id(chunk_id), fixed (so a re-run overwrites, never duplicates);
           vector  = {"dense": [...384 numbers...], "bm25": SparseVector(indices, values)};
           payload = chunk_id, pmcid, page, text, plus title, citation, license from the catalog;
      4. client.upsert(..., wait=True): insert or overwrite, and wait until Qdrant has stored them.
    Batches keep memory flat (never all 4,313 vectors at once) and make few network round trips.
    Why the payload holds the text and citation: a search then returns everything the answer needs
    (what to show Claude, what to cite) in one call, with no second lookup.

    Args: client; chunks, Chunk objects from step3_chunk.py; catalog from load_catalog(); embed,
      TextEmbedding(EMBED_MODEL).embed; sparse_embed, SparseTextEmbedding(SPARSE_MODEL).embed;
      name, the collection.
    Returns: the number of chunks written.
    Raises: KeyError if a chunk's paper is not in the catalog.
    """
    for start in range(0, len(chunks), BATCH):
        batch = chunks[start:start + BATCH]
        texts = [c.text for c in batch]
        dense = list(embed(texts))
        sparse = list(sparse_embed(texts))
        points = []
        for chunk, vector, bm25 in zip(batch, dense, sparse):
            paper = catalog[chunk.pmcid]
            points.append(PointStruct(
                id=point_id(chunk.chunk_id),
                vector={"dense": vector.tolist(),
                        "bm25": SparseVector(indices=bm25.indices.tolist(), values=bm25.values.tolist())},
                payload={"chunk_id": chunk.chunk_id, "pmcid": chunk.pmcid, "page": chunk.page,
                         "title": paper["title"], "citation": paper["citation"], "license": paper["license"],
                         "text": chunk.text},
            ))
        client.upsert(name, points, wait=True)
        print(f"  {min(start + BATCH, len(chunks))}/{len(chunks)} chunks written")
    return len(chunks)


def main() -> None:
    """Stages 1-3 for every kept paper: parse, chunk, index into papers_workflow, then check the count.

    Prints e.g. "52 papers, 628 pages, 4313 chunks into papers_workflow in 210 s".
    Raises: AssertionError if Qdrant holds a different number of points than chunks were made
      (e.g. two chunks sharing a chunk id would overwrite each other: fewer points than chunks).
    """
    start = time.time()                     # the clock starts before parsing
    pages = parse_all()                    # stage 1: e.g. 628 pages from the 52 kept papers

    count = TokenCounter()                  # built once: loads MiniLM's tokenizer
    chunks = []
    for page in pages:                      # stage 2: each page -> its chunks, e.g. 4,313 in all
        chunks += chunk_page(page, count)

    client = QdrantClient(url=QDRANT_URL)   # a connection to the Qdrant server (docker), no data yet
    recreate_collection(client)             # stage 3 starts: an empty "papers_workflow" collection
    catalog = load_catalog()                # each paper's title, citation, licence, for the payloads
    embed = TextEmbedding(EMBED_MODEL).embed                  # dense: MiniLM, 384 numbers a chunk
    sparse_embed = SparseTextEmbedding(SPARSE_MODEL).embed    # sparse: BM25 word weights
    write_chunks(client, chunks, catalog, embed, sparse_embed)   # embed in batches of 64, store in Qdrant

    points = client.count(COLLECTION, exact=True).count   # what Qdrant actually stored (exact, not estimated)
    assert points == len(chunks), f"{points} points != {len(chunks)} chunks"
    papers = len({p.pmcid for p in pages})               # distinct papers among the pages
    print(f"{papers} papers, {len(pages)} pages, {len(chunks)} chunks into {COLLECTION} "
          f"in {time.time() - start:.0f} s")


if __name__ == "__main__":
    main()
