import argparse                                         # the --rerank option
import json
import time     
from datetime import datetime
from math import ceil                                   # nearest-rank percentile                                       
from pathlib import Path
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage   # the judge's instructions, and what it grades
from pydantic import BaseModel
from fastembed import SparseTextEmbedding, TextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder  # loads the reranker given with --rerank
from qdrant_client import QdrantClient

from step4_index import EMBED_MODEL, SPARSE_MODEL
from step5_search import QDRANT_URL, search
from step6_answer import Answer, answer, make_llm
from step8_rerank import CANDIDATES, RERANK_MODEL, rerank # dense top 20 -> reranked top 5
from step3_chunk import TokenCounter                      # --crag: web pages are cut like the papers
from step9_grade import jev_grade                         # --crag: the grader
from step10_rewrite import rewrite                        # --crag: the rewriter
from step11_web import web_hits                           # --crag: the web search
from step12_loop import run_loop                          # --crag: the corrective loop
from step13_on_topic import DECLINED, TOPIC_CUT, on_topic # --crag: declined before the loop



ROOT = Path(__file__).parents[1]                        # the project folder (workflow_RAG/..)
QUESTIONS = ROOT / "eval" / "questions.jsonl"           # the 54 eval questions, one JSON object a line
PRICE_IN = 1.00                                         # Haiku 4.5, dollars per million input tokens
PRICE_OUT = 5.00                                        # and per million output tokens


def load_questions(path: Path = QUESTIONS) -> list[dict]:
    questions = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():                        # blank line: nothing to parse
                continue
            q = json.loads(line)
            questions.append(q)
    return questions


CORRECTNESS_PROMPT = """You grade an answer to a neuroscience question against a reference answer written by an expert.

- correct: the answer states the reference's main findings and contradicts none of them. Different wording and extra true detail are fine.
- partial: the answer states some of the reference's main findings and contradicts none, but misses at least one.
- wrong: the answer contradicts the reference, answers a different question, or says the papers don't cover it.

Judge the content only, not the style or the citations. Give the verdict and one sentence saying why."""


FAITHFULNESS_PROMPT = """You check whether an answer is supported by the sources it cites. The sources are numbered as in the answer.

- faithful: every claim in the answer is stated in, or follows directly from, the text of a source it cites.
- unfaithful: at least one claim is not in the sources it cites. Quote the first such claim.

Use only the source texts given, not your own knowledge."""


class Correctness(BaseModel):
    """The correctness judge's verdict, in a fixed shape Claude must fill in.

    with_structured_output(Correctness) turns this class into a tool whose arguments are these
    fields; Claude's reply is checked against them and comes back as a Correctness object.
      verdict: only "correct", "partial" or "wrong" (Literal: any other word fails the check);
               scored 1.0 / 0.5 / 0.0 in the summary, so 0.67 = the mean over the judged questions.
      reason: one sentence saying why, e.g. "States that Ythdf1 loss impairs memory but misses
              the role of m6A in translation."
    """
    verdict: Literal["correct", "partial", "wrong"]
    reason: str


class Faithfulness(BaseModel):
    """The faithfulness judge's verdict: is every claim backed by the chunks it cites?

      faithful: True if every claim is in, or follows directly from, a cited chunk.
      unsupported_claim: "" when faithful; otherwise the first claim not in its sources, quoted,
                         e.g. "Ythdf1 is expressed only in CA1."
    """
    faithful: bool
    unsupported_claim: str


def judge_correctness(question: str, reference: str, answer_text: str, llm) -> tuple[Correctness, int, int]:
    text = f"Question: {question}\n\nReference answer: {reference}\n\nAnswer to grade: {answer_text}"
    out = llm.with_structured_output(Correctness, include_raw=True).invoke([SystemMessage(CORRECTNESS_PROMPT), HumanMessage(text)])
    # out = {"raw": AIMessage, "parsed": Correctness or None, "parsing_error": exception or None}
    if out["parsed"] is None:               # the reply didn't fit Correctness (e.g. verdict "mostly correct")
        raise ValueError(f"judge reply didn't parse: {out['parsing_error']}")
    input_tokens = out["raw"].usage_metadata["input_tokens"]     # what the judge read: prompt + question + answers
    output_tokens = out["raw"].usage_metadata["output_tokens"]   # what it wrote: the verdict and its reason
    return out["parsed"], input_tokens, output_tokens


def judge_faithfulness(result, hits: list, llm) -> tuple[Faithfulness, int, int]:
    """Asks Claude whether every claim in the answer is backed by the chunks it cites.

    Steps:
      1. group the cited hit indexes by source number, from result.citations:
           Citation(n=1, hit_index=0), Citation(n=2, hit_index=3), Citation(n=1, hit_index=1)
           -> by_n = {1: {0, 1}, 2: {3}}
         A set, so a chunk cited twice under the same number is sent once. One number can hold
         several chunks: [n] is a paper PAGE (step6_answer), and two chunks of a page share it.
      2. one line per number, numbers in order, its chunks in hit order joined by " … ":
           "[1] <hits[0].text> … <hits[1].text>\\n[2] <hits[3].text>"
         Only the CITED chunks: the check is "is each claim in the source it cites", so uncited hits
         would let a claim pass on a source it never pointed to.
      3. the message: f"Answer: {result.text}\\n\\nSources:\\n{sources}" (the project's, word for word).
      4. the same structured call as judge_correctness, with FAITHFULNESS_PROMPT and Faithfulness.

    Args:
      result: the Answer from step6_answer.answer(): .text with [n] markers, .citations (n, hit_index,
        cited_text).
      hits: the hits that answer was written from, in the order sent to Claude (hit_index points
        into this list: never reorder it in between).
      llm: make_llm() from step6_answer (Haiku 4.5).
    Returns: (Faithfulness, input_tokens, output_tokens), e.g.
      (Faithfulness(faithful=False, unsupported_claim="Ythdf1 is expressed only in CA1."), 1850, 40).
    Edge case: an answer with no citations sends an empty source list; the caller skips those
      (no sources -> nothing to check), as the project does.
    Raises: ValueError if the reply doesn't fit Faithfulness; anthropic / LangChain errors after the
      retries. Neither is caught here: run_one records them as this judge's error.
    """
    by_n = {}
    for c in result.citations:
        by_n.setdefault(c.n, set()).add(c.hit_index)     # {source number: indexes of its cited hits}
    sources = "\n".join(
        f"[{n}] " + " … ".join(hits[i].text for i in sorted(indexes))
        for n, indexes in sorted(by_n.items())
    )
    text = f"Answer: {result.text}\n\nSources:\n{sources}"
    out = llm.with_structured_output(Faithfulness, include_raw=True).invoke(
        [SystemMessage(FAITHFULNESS_PROMPT), HumanMessage(text)])
    if out["parsed"] is None:               # the reply didn't fit Faithfulness
        raise ValueError(f"judge reply didn't parse: {out['parsing_error']}")
    input_tokens = out["raw"].usage_metadata["input_tokens"]
    output_tokens = out["raw"].usage_metadata["output_tokens"]
    return out["parsed"], input_tokens, output_tokens


def measure(question: dict, hits: list, result) -> dict:
    """The five free checks, done in code (no LLM): did search find the right page, did the answer
    cite it, and did the system say "not covered" (or not) when it should.

    Steps:
      1. all five start as None: "doesn't apply to this question". The summary averages only the
         non-None values, so e.g. page@5 stays out of 36, not 50.
      2. questions with expected_sources (36 of the 50):
           paper_hit: an expected pmcid is among the hits (the same logic as step5b_compare.check);
           page_hit: an expected (pmcid, page) pair is among the hits;
           cites_expected: an expected pmcid is among the answer's SOURCES, i.e. Claude cited it,
             not just received it.
      3. expected_behavior "decline" (6 off-domain) or "web_fallback" (2 out of corpus):
           not_covered: the answer has no sources. Without the loop (rows 9-10), the right outcome
           for these is "the papers don't cover it", which comes with no citation.
      4. expected_behavior "not_declined" (6 borderline, e.g. "does sleep help memory?"):
           cites_papers: the answer has at least one source, i.e. it was answered from the papers.

    Worked examples:
      q01 (expects PMC6226095 p2), hits include PMC6226095 p6 only, the answer cites PMC6226095 p6
        -> {"paper_hit": True, "page_hit": False, "cites_expected": True,
            "not_covered": None, "cites_papers": None}
      sourdough (decline), the answer "The papers don't cover this." with no sources
        -> {"paper_hit": None, "page_hit": None, "cites_expected": None,
            "not_covered": True, "cites_papers": None}

    Args:
      question: one dict from load_questions() ("expected_sources", "expected_behavior").
      hits: the hits the answer was written from (Hit, with .pmcid and .page).
      result: the Answer from step6_answer.answer() (.sources, each with .pmcid).
    Returns: a dict with exactly these five keys, each True, False or None.
    Raises: KeyError if the question lacks "expected_sources" or "expected_behavior"; not caught.
    """
    m = {"paper_hit": None, "page_hit": None, "cites_expected": None,
         "not_covered": None, "cites_papers": None}

    if question["expected_sources"]:
        papers = {s["pmcid"] for s in question["expected_sources"]}
        pages = {(s["pmcid"], s["page"]) for s in question["expected_sources"]}
        m["paper_hit"] = any(h.pmcid in papers for h in hits)
        m["page_hit"] = any((h.pmcid, h.page) in pages for h in hits)
        m["cites_expected"] = any(s.pmcid in papers for s in result.sources)

    if question["expected_behavior"] in ("decline", "web_fallback"):
        m["not_covered"] = len(result.sources) == 0     # no citation = "not covered"

    if question["expected_behavior"] == "not_declined":
        m["cites_papers"] = len(result.sources) > 0     # answered from the papers

    return m


def cost(input_tokens: int, output_tokens: int) -> float:
    """Dollars for a number of Haiku 4.5 tokens: e.g. cost(2300, 180) = (2300 * 1 + 180 * 5) / 1e6 = 0.0032."""
    return (input_tokens * PRICE_IN + output_tokens * PRICE_OUT) / 1_000_000


def run_one(question: dict, search_fn, answer_fn, llm, pipeline=None) -> dict:
    """One question end to end: search, answer, the free checks, the two judges, time and cost.

    Steps:
      1. hits = search_fn(question text), then result = answer_fn(question text, hits), each timed
         with time.perf_counter() (a clock for measuring durations; only differences matter).
      2. the record: the question's id, type, expected_behavior and text; what came back
         (chunk_ids of the 5 hits, the answer text, its sources as {"n", "pmcid", "page"});
         measure()'s five checks; search_s and answer_s rounded to 0.01 s.
      3. correctness: only when expected_behavior is "answer_from_corpus" or "correct_premise" AND
         the question has a reference_answer (36 of the 50). Otherwise None: there is nothing to
         compare a decline or a borderline answer with.
      4. faithfulness: only when the answer has sources. No citation -> nothing to check -> None.
      5. a judge that fails (network, a reply that doesn't parse) is recorded as {"error": "..."}
         and the run goes on: one bad judge call loses one verdict, not the question.
      6. cost_usd: the answer's tokens plus both judges' tokens, at Haiku's prices.

    Worked example (q01): hits in 0.4 s, answer in 1.8 s; measure -> paper_hit True, page_hit False;
      correctness {"verdict": "partial", "reason": "..."}; faithfulness {"faithful": True,
      "unsupported_claim": ""}; cost_usd 0.0049.

    Args:
      question: one dict from load_questions().
      search_fn: question text -> list of Hit (main() builds it from step5_search.search).
      answer_fn: (question text, hits) -> Answer (main() builds it from step6_answer.answer).
      llm: the judges' client, make_llm() (Haiku 4.5), the same model as the answer.
      Passing search_fn and answer_fn in, instead of calling search() directly, keeps this function
      free of Qdrant and the embedders: main() sets those up once for all 50 questions.
    Returns: the record, e.g.
      {"id": "q01", "type": "direct", "expected_behavior": "answer_from_corpus", "question": "...",
       "chunk_ids": ["PMC6226095-p6-c1", ...], "answer": "...", "sources": [{"n": 1, "pmcid": "...",
       "page": 6}], "paper_hit": True, "page_hit": False, "cites_expected": True, "not_covered": None,
       "cites_papers": None, "search_s": 0.41, "answer_s": 1.83, "correctness": {...},
       "faithfulness": {...}, "cost_usd": 0.0049, "error": None}
    Raises: whatever search_fn or answer_fn raise (Qdrant down, Claude unreachable after retries);
      not caught here: main() records the question as failed and goes on.

    With pipeline (--crag): pipeline(question text) -> (hits, result, path, used_web) replaces step 1:
      one timed call (the on-topic check, then the loop), so search_s and answer_s are None and the
      record gains path (e.g. ["retrieve", "grade:good", "generate"] or ["declined"]), used_web,
      rewrites (how many "rewrite" states) and total_s. hits are the chunks the answer was written
      from (CragResult.hits), [] when declined; measure() and both judges run on them unchanged.
      A declined question has no sources, so measure()'s not_covered counts it as a decline.
    """
    # 1. ask the system, timed
    extra = {}
    if pipeline:                                    # --crag: on-topic check + loop, one timed call
        t0 = time.perf_counter()
        hits, result, path, used_web = pipeline(question["question"])
        extra = {"path": path, "used_web": used_web, "rewrites": path.count("rewrite"),
                 "total_s": round(time.perf_counter() - t0, 2)}
        search_s = answer_s = None
    else:                                           # plain: search, then answer, timed apart
        t0 = time.perf_counter()
        hits = search_fn(question["question"])
        t1 = time.perf_counter()
        result = answer_fn(question["question"], hits)
        t2 = time.perf_counter()
        search_s, answer_s = round(t1 - t0, 2), round(t2 - t1, 2)

    # 2. the record: what was asked, what came back, the free checks
    record = {
        "id": question["id"],
        "type": question["type"],
        "expected_behavior": question["expected_behavior"],
        "question": question["question"],
        "chunk_ids": [h.chunk_id for h in hits],
        "answer": result.text,
        "sources": [{"n": s.n, "pmcid": s.pmcid, "page": s.page} for s in result.sources],
        **measure(question, hits, result),          # the five checks, merged into the record
        "search_s": search_s,
        "answer_s": answer_s,
        **extra,                                    # --crag only: path, used_web, rewrites, total_s
    }
    input_tokens, output_tokens = result.input_tokens, result.output_tokens

    # 3. correctness, only for questions answered from the papers that have a reference
    record["correctness"] = None
    if (question["expected_behavior"] in ("answer_from_corpus", "correct_premise")
            and question["reference_answer"]):
        try:
            verdict, i_tok, o_tok = judge_correctness(
                question["question"], question["reference_answer"], result.text, llm)
            record["correctness"] = {"verdict": verdict.verdict, "reason": verdict.reason}
            input_tokens += i_tok
            output_tokens += o_tok
        except Exception as e:                      # 5. a failed judge loses its verdict, not the run
            record["correctness"] = {"error": str(e)}

    # 4. faithfulness, only when the answer cites something
    record["faithfulness"] = None
    if result.sources:
        try:
            verdict, i_tok, o_tok = judge_faithfulness(result, hits, llm)
            record["faithfulness"] = {"faithful": verdict.faithful,
                                      "unsupported_claim": verdict.unsupported_claim}
            input_tokens += i_tok
            output_tokens += o_tok
        except Exception as e:
            record["faithfulness"] = {"error": str(e)}

    # 6. the cost of the answer plus the judges
    record["cost_usd"] = round(cost(input_tokens, output_tokens), 6)
    record["error"] = None
    return record


def summarize(records: list[dict]) -> None:
    """Prints the eval's summary next to the project's baseline (2026-11-16), one check a line.

    Steps:
      1. ok = the records without an error (a failed question has only id, type and error, so its
         checks can't be read); failed and judge-error counts are printed first, so a low score
         caused by failures is visible as such.
      2. each check is averaged over the records where it isn't None, i.e. where it applies:
         paper@5 and page@5 over the 36 with expected sources, not covered over the 8
         decline/web_fallback questions, and so on. True counts as 1, False as 0.
      3. correctness: each verdict scored correct 1.0, partial 0.5, wrong 0.0, then averaged over the
         judged records (a judge error counts as not judged, not as wrong). faithful: the share of
         judged answers with faithful True.
      4. latency: search_s + answer_s of each run (total_s with --crag); p50 and p95 by nearest rank (sort, take the value
         at position ceil(p/100 * n)): for 50 runs, p95 is the 48th fastest.
      5. cost: mean cost_usd per question (answer + judges) and the total.

    Prints, e.g.:
        50 runs, 0 failed, 0 judge errors, $0.26 total
        check           this run  baseline
        correctness       0.67      0.67
        faithful          0.97      0.97
        ...
    "–" where a check has no values (e.g. every record failed).
    Returns: nothing.
    """
    ok = [r for r in records if r["error"] is None]
    judge_errors = sum(isinstance(r[k], dict) and "error" in r[k]
                       for r in ok for k in ("correctness", "faithfulness"))
    print(f"\n{len(records)} runs, {len(records) - len(ok)} failed, {judge_errors} judge errors, "
          f"${sum(r['cost_usd'] for r in ok):.2f} total")

    def mean(values: list) -> str:
        values = [float(v) for v in values if v is not None]     # None = doesn't apply: left out
        return f"{sum(values) / len(values):.2f}" if values else "–"

    def judged(v) -> bool:                  # a verdict that exists and isn't a judge error
        return v is not None and "error" not in v

    score = {"correct": 1.0, "partial": 0.5, "wrong": 0.0}
    # --crag records have total_s (the whole loop) instead of search_s and answer_s
    seconds = sorted(r["total_s"] if "total_s" in r else r["search_s"] + r["answer_s"] for r in ok)

    def pct(p: int) -> str:
        return f"{seconds[ceil(p / 100 * len(seconds)) - 1]:.1f}" if seconds else "–"

    rows = [   # (check, this run, the 2026-11-16 baseline)
        ("correctness", mean([score[r["correctness"]["verdict"]] if judged(r["correctness"]) else None
                              for r in ok]), "0.67"),
        ("faithful", mean([r["faithfulness"]["faithful"] if judged(r["faithfulness"]) else None
                           for r in ok]), "0.97"),
        ("paper@5", mean([r["paper_hit"] for r in ok]), "0.89"),
        ("page@5", mean([r["page_hit"] for r in ok]), "0.67"),
        ("cites expected", mean([r["cites_expected"] for r in ok]), "0.86"),
        ("not covered", mean([r["not_covered"] for r in ok]), "1.00"),
        ("cites papers", mean([r["cites_papers"] for r in ok]), "0.00"),
        ("p50 s", pct(50), "1.7"),
        ("p95 s", pct(95), "3.9"),
        ("$ per question", f"{sum(r['cost_usd'] for r in ok) / len(ok):.4f}" if ok else "–", "0.0052"),
    ]
    print(f"{'check':<16}{'this run':>9}{'baseline':>10}")
    for name, value, baseline in rows:
        print(f"{name:<16}{value:>9}{baseline:>10}")


def main() -> None:
    """Runs the eval on the 50 English questions: plain (with or without a reranker) or with the loop.

    Usage:
      python workflow_RAG/step7_eval.py                                          # dense top 5 (row 4)
      python workflow_RAG/step7_eval.py --rerank Xenova/ms-marco-MiniLM-L-6-v2   # row 8: expect 0.78
      python workflow_RAG/step7_eval.py --rerank jinaai/jina-reranker-v1-tiny-en
      python workflow_RAG/step7_eval.py --crag                                   # rows 9-10: the loop
    --rerank takes any model name TextCrossEncoder supports; it is loaded once, before the loop.
    With it, search_fn fetches dense top CANDIDATES (20) and rerank() keeps the best 5; without it,
    plain dense top 5. Nothing else changes: run_one only sees search_fn's 5 hits either way.
    --crag: each question goes through the on-topic check (step13), then run_loop (step12): grade
      (Jev), rewrite (Haiku), web (Firecrawl), fallback. It always reranks, with --rerank's model or
      RERANK_MODEL (jina tiny), papers and web alike. After the summary it prints how the questions
      went through the loop (declined, rewrites, web, fallback) and the project's row 9-10 targets.
      Needs OPENROUTER_API_KEY and FIRECRAWL_API_KEY too. cost_usd counts only the answer and the
      judges (as the project): the rewrites (~$0.0005 each), Jev and Firecrawl are left out.
    The output file's name carries the reranker, and "_crag", e.g. eval_2026-12-06_1830_jina-reranker-v1-tiny-en_crag.jsonl.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--rerank", default=None, help="reranker model name; omit for plain dense top 5")
    parser.add_argument("--crag", action="store_true", help="the on-topic check + the corrective loop")
    args = parser.parse_args()
    model = args.rerank or (RERANK_MODEL if args.crag else None)   # --crag always reranks

    questions = [q for q in load_questions() if not q["type"].startswith("multilingual_")]
    client = QdrantClient(url=QDRANT_URL)
    embed = TextEmbedding(EMBED_MODEL).embed                 # loaded once, used for all 50 questions
    sparse_embed = SparseTextEmbedding(SPARSE_MODEL).query_embed
    llm = make_llm()
    scorer = TextCrossEncoder(model).rerank if model else None   # loaded once
    print(f"reranker: {model or 'none (dense top 5)'}" + ("  |  corrective loop on" if args.crag else ""))

    def search_fn(question):
        if scorer:                                           # reranking: dense top 20 -> best 5
            hits = search(question, client, embed, sparse_embed, k=CANDIDATES)
            return rerank(question, hits, scorer)
        return search(question, client, embed, sparse_embed) # no reranker: dense top 5, the baseline

    def answer_fn(question, hits):
        return answer(question, hits, llm)

    pipeline = None
    if args.crag:
        count = TokenCounter()                               # loaded once, for the web pages

        def pipeline(question):
            """The on-topic check, then the loop: the same steps as step12_loop.main().
            Returns (hits, answer, path, used_web); declined -> ([], DECLINED, ["declined"], False)."""
            try:
                declined = on_topic(question) < TOPIC_CUT
            except Exception as e:                           # never decline because a service is down
                print(f"  on-topic check failed, question kept: {e}")
                declined = False
            if declined:
                return [], Answer(DECLINED, [], [], 0, 0), ["declined"], False
            result = run_loop(question, search_fn, jev_grade, answer_fn,
                              lambda q, last: rewrite(q, last, llm),
                              lambda query: web_hits(query, scorer, count))
            return result.hits, result.answer, result.path, result.used_web

    records = []
    for i, q in enumerate(questions, 1):
        try:
            record = run_one(q, search_fn, answer_fn, llm, pipeline)
        except Exception as e:              # search or answer failed: keep the question, note why
            record = {"id": q["id"], "type": q["type"], "error": str(e)}
        records.append(record)
        line = f"{i}/{len(questions)} {q['id']}" + (" error" if record["error"] else "")
        if args.crag and not record["error"]:
            line += f"  {' -> '.join(record['path'])}"
        print(line, flush=True)

    tag = (f"_{model.split('/')[-1]}" if model else "") + ("_crag" if args.crag else "")
    out = Path(__file__).parent / "data" / f"eval_{datetime.now():%Y-%m-%d_%H%M}{tag}.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")    # one record a line, the same format as questions.jsonl
    print(f"wrote {out}")

    summarize(records)
    if args.crag:
        loop_summary(records)
    elif args.rerank:   # the baseline column is row 4 (no reranker); row 8 is the reranked target
        print("row 8 (MiniLM-L-6, 2026-11-18): correctness 0.78, faithful 0.97, page@5 0.72, $0.0054")


def loop_summary(records: list[dict]) -> None:
    """--crag only: how the questions went through the loop, then the project's targets.

    One line per question kind (expected_behavior): runs, declined, mean rewrites, web used, fallback.
    e.g.  answer_from_corpus  30 runs  declined 0  rewrites 0.4  web 1  fallback 2
    Then the project's rows 9-10 (3 runs, 2026-11-22/25) for comparison. Failed records are left out.
    Returns: nothing.
    """
    ok = [r for r in records if r["error"] is None]
    print(f"\n{'kind':<20}{'runs':>5}{'declined':>10}{'rewrites':>10}{'web':>5}{'fallback':>10}")
    for kind in sorted({r["expected_behavior"] for r in ok}):
        group = [r for r in ok if r["expected_behavior"] == kind]
        print(f"{kind:<20}{len(group):>5}"
              f"{sum(r['path'] == ['declined'] for r in group):>10}"
              f"{sum(r['rewrites'] for r in group) / len(group):>10.1f}"
              f"{sum(r['used_web'] for r in group):>5}"
              f"{sum('fallback' in r['path'] for r in group):>10}")
    print("project, rows 9-10 (3 runs): correctness 0.79, faithful 0.97, cites papers 0.89, "
          "6/6 off-topic declined, p95 about 22 s")


if __name__ == "__main__":
    main()
