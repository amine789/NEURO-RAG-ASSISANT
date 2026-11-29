"""Stage 2: cut each page of clean text into chunks of at most 200 tokens.

A rebuild of src/neuro_rag/ingest/chunk.py, for understanding the workflow.

A chunk is the unit that gets embedded, searched and cited. Each one comes from a single page (so
its citation "paper X, page 6" is exact) and holds whole sentences, packed until the next one would
pass 200 tokens; the last sentence of a chunk is repeated at the start of the next one when it is
short, so an idea split across two chunks is not lost.

    python workflow_RAG/step3_chunk.py PMC6226095      # one paper: its chunks, with token counts
    python workflow_RAG/step3_chunk.py                 # every kept paper: the totals (project: 4,313 chunks)

Input: the pages from step2_parse.py. Output: Chunk(chunk_id, pmcid, page, text) objects, e.g.
chunk_id "PMC6226095-p6-c1" = paper PMC6226095, page 6, chunk number 1 on that page.
"""
import re                                   # splitting text into sentences
import sys
from dataclasses import dataclass           # Chunk: one chunk and where it comes from
from pathlib import Path

from tokenizers import Tokenizer            # Hugging Face's fast tokenizer library (Rust, no model weights)

from step2_parse import kept_ids, parse     # stage 1: the kept papers and their pages (from the saved TEI)

HERE = Path(__file__).parent

EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"   # the model stage 3 embeds chunks with
CHUNK_TOKENS = 200      # most tokens in one chunk: MiniLM reads at most 256 and silently cuts the rest
CARRY_TOKENS = 50       # the last sentence is repeated in the next chunk only if it is this short or shorter


@dataclass(frozen=True)
class Chunk:
    """One chunk of text, ready to embed and cite.

    chunk_id: "<pmcid>-p<page>-c<n>", e.g. "PMC6226095-p6-c1" (n counts from 0 on each page): readable,
      and the same on every rebuild, so stage 3 can derive a fixed database id from it;
    pmcid, page: where it comes from, for the citation;
    text: whole sentences, at most CHUNK_TOKENS tokens.
    """
    chunk_id: str
    pmcid: str
    page: int
    text: str


class TokenCounter:
    """Counts tokens exactly as the embedding model will see them.

    "200 tokens" must mean 200 tokens *to the model that embeds the chunk*: MiniLM's tokenizer splits
    text into WordPiece tokens ("hippocampus" -> "hip", "##po", "##camp", "##us"), so words and tokens
    differ, often 1.3 tokens a word or more in scientific text. Counting with the model's own
    tokenizer guarantees no chunk is cut short when embedded.

    Built once: Tokenizer.from_pretrained downloads the model's tokenizer.json from Hugging Face the
    first time (a few hundred KB, cached in ~/.cache/huggingface), with no model weights.
    Padding and truncation are switched off, so the count is the text's real length, not a fixed size.

    Use: count = TokenCounter(); count("Place cells fire at one location.") -> 7 (an int).
    """

    def __init__(self, model: str = EMBED_MODEL):
        self.tokenizer = Tokenizer.from_pretrained(model)
        self.tokenizer.no_padding()
        self.tokenizer.no_truncation()

    def __call__(self, text: str) -> int:
        """Number of tokens in text, without the [CLS]/[SEP] markers the model adds around every input."""
        return len(self.tokenizer.encode(text, add_special_tokens=False).ids)


def split_sentences(text: str) -> list[str]:
    """Splits text into sentences: after ".", "!" or "?" followed by whitespace.

    A simple rule, written out so it can be explained: (?<=[.!?]) looks behind for the end mark
    without consuming it (so it stays on the sentence), \\s+ is the space that is split on.
    Known misses, accepted: "et al. 2015" and "Fig. 2" are split too (". " then a word), and a
    sentence ending without a space before the next one isn't. Harmless here: pieces are packed
    back together into chunks, so a split in the wrong place only moves a chunk boundary.
    Empty pieces are dropped.

    e.g. split_sentences("LTP was impaired. Mice froze less! Why?") ->
      ["LTP was impaired.", "Mice froze less!", "Why?"]
    """
    return [sentence for sentence in re.split(r"(?<=[.!?])\s+", text) if sentence]


def make_units(text: str, count: TokenCounter, size: int = CHUNK_TOKENS) -> list[tuple[str, int]]:
    """Turns text into packing units: whole sentences, and word pieces of sentences that are too long.

    Steps:
      1. split_sentences(text);
      2. a sentence of at most size tokens is one unit, (sentence, its token count);
      3. a longer one (a long caption, a list of genes without full stops) is cut into pieces of
         whole words: words are added to a piece until one more would pass size tokens; then the
         piece is closed and a new one starts. So no unit is ever over size tokens, and words are
         never cut in half.
    Counting each unit once here means pack_units never has to re-count.

    Args: text, one page's text; count, a TokenCounter; size, the token limit (200).
    Returns: e.g. [("LTP was impaired.", 5), ("Mice froze less!", 5), ...], in order.
    """
    units = []
    for sentence in split_sentences(text):
        tokens = count(sentence)
        if tokens <= size:
            units.append((sentence, tokens))
            continue
        piece = []
        for word in sentence.split():
            if piece and count(" ".join(piece + [word])) > size:
                units.append((" ".join(piece), count(" ".join(piece))))
                piece = []
            piece.append(word)
        if piece:
            units.append((" ".join(piece), count(" ".join(piece))))
    return units


def pack_units(units: list[tuple[str, int]], size: int = CHUNK_TOKENS, carry: int = CARRY_TOKENS) -> list[str]:
    """Packs units into chunks of at most size tokens, carrying a short last sentence into the next chunk.

    Walks the units in order, keeping the current chunk (its units) and its token total:
      - the next unit fits (total + its tokens <= size): add it;
      - it doesn't, and the chunk isn't empty: close the chunk (its units joined with spaces);
        then start the next chunk with the closed chunk's LAST unit, if that unit is at most carry
        tokens AND it still fits together with the new unit (the overlap); otherwise start empty;
        then add the new unit.
    At the end, the last chunk is closed too.

    Why the overlap: a finding often spans two sentences ("We knocked out X. This abolished LTP.");
    if a chunk boundary falls between them, repeating the short sentence keeps the second chunk
    understandable on its own. Long sentences (over carry) are not repeated: they would waste much of
    the next chunk's 200 tokens on a copy.
    Token totals add the units' counts; joining with spaces can change the true count by a token or
    so, which the 56-token margin under MiniLM's 256 absorbs.

    Args: units from make_units; size, the limit (200); carry, the overlap limit (50).
    Returns: the chunks' texts, in order.

    e.g. size 10, carry 4, units [("A b c.", 4), ("D e f g h.", 6), ("I j.", 3)]:
      "A b c." (4) + "D e f g h." (6) = 10 fits -> chunk 1 so far = 10 tokens;
      "I j." (3) doesn't fit -> close chunk 1 = "A b c. D e f g h.";
      last unit "D e f g h." is 6 > carry 4, so no overlap -> chunk 2 starts with "I j.";
      end -> chunks ["A b c. D e f g h.", "I j."].
    """
    texts = []
    current, total = [], 0
    for text, tokens in units:
        if current and total + tokens > size:
            texts.append(" ".join(t for t, _ in current))
            last_text, last_tokens = current[-1]
            if last_tokens <= carry and last_tokens + tokens <= size:
                current, total = [(last_text, last_tokens)], last_tokens      # the overlap
            else:
                current, total = [], 0
        current.append((text, tokens))
        total += tokens
    if current:
        texts.append(" ".join(t for t, _ in current))
    return texts


def chunk_page(page, count: TokenCounter) -> list[Chunk]:
    """One page of text (a Page from step2_parse.py) -> its chunks, numbered from 0, with their ids.

    make_units then pack_units, then each text becomes Chunk("<pmcid>-p<page>-c<n>", pmcid, page, text).
    A chunk never crosses a page boundary, since it is made from one page only: its page is exact.

    e.g. page 6 of PMC6226095 -> [Chunk("PMC6226095-p6-c0", "PMC6226095", 6, "We also examined ..."),
      Chunk("PMC6226095-p6-c1", ...), ...].
    """
    texts = pack_units(make_units(page.text, count))
    return [Chunk(f"{page.pmcid}-p{page.page}-c{n}", page.pmcid, page.page, text) for n, text in enumerate(texts)]


def main() -> None:
    """With a pmcid: that paper's chunks (id, token count, start). Without: every kept paper's totals.

    The totals line is comparable with the project's build report ("52 papers, 628 pages, 4313
    chunks"); the largest chunk's token count shows the 200 limit holds.
    """
    count = TokenCounter()
    if len(sys.argv) > 1:
        for page in parse(sys.argv[1]):
            for chunk in chunk_page(page, count):
                print(f"{chunk.chunk_id:22} {count(chunk.text):>4} tokens  {chunk.text[:70]}")
        return
    ids = kept_ids()
    pages = [page for pmcid in ids for page in parse(pmcid)]
    chunks = [chunk for page in pages for chunk in chunk_page(page, count)]
    print(f"{len(ids)} papers, {len(pages)} pages, {len(chunks)} chunks; "
          f"largest chunk {max(count(c.text) for c in chunks)} tokens")


if __name__ == "__main__":
    main()
