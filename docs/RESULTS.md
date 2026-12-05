# Neuro-RAG: every result, in one place

The numbers measured so far, so a rebuild (e.g. `workflow_RAG/`) can be checked against them.
Each row says where it was measured; details and failures are in `docs/specs/<module>/validation.md`
and in `docs/architecture-decisions.pdf`.

## 1. Corpus and parsing

| What | Result | Source |
|---|---|---|
| Papers kept | 52 (66 candidates; 14 excluded by human review) | `data/candidates.csv` |
| Licences of the 52 | 32 CC BY, 9 CC BY-NC, 8 CC BY-NC-ND, 1 CC BY-NC-SA, 2 TDM | catalog |
| GROBID (0.9.1-crf) vs publisher XML, bag of words | median recall **97.8%**, precision **95.9%**; 37/52 papers ≥ 85% on both | `scripts/check_grobid.py` |
| Same, mean ± std | recall 93.5 ± 9.0%, precision 93.4 ± 7.0% | ingest validation |
| Same, symmetric version (one text function for both sides) | 98.5% / 95.4% / 42 papers | `workflow_RAG/step2_check.py` |
| Weakest papers | PMC5053807 recall 47%; PMC5406700 precision 66% (no eval question uses them) | |

## 2. Chunking and indexing

| What | Result | Source |
|---|---|---|
| Pages / chunks | 628 pages, **4,313 chunks**, largest 200 MiniLM tokens | IN-14 |
| Build time | 211.8 s (laptop CPU) | `python -m neuro_rag.ingest.build` |
| Vectors | dense MiniLM 384 cosine + sparse BM25 (IDF) | |
| workflow_RAG rebuild | identical chunks on 628/628 pages; `papers_workflow` 4,313 points | 2026-11-27/28 |

## 3. Search: dense vs hybrid (SE-11, 2026-11-04)

| 36 English questions | paper@5 | page@5 |
|---|---|---|
| **Dense (MiniLM)** (default) | **32/36** | **24/36** |
| Hybrid (dense + BM25, RRF) | 30/36 | 23/36 |
| Reproduced by `workflow_RAG/step5b_compare.py` (2026-12-03, new laptop) | dense 32/36, hybrid 30/36 | dense 24/36, hybrid 23/36 |
| 4 multilingual, both modes | 1/4 | 0/4 |

Top hit only: both 27/36 paper, 15/36 page. Hybrid loses casual/typo questions; dense kept by one page.
Qdrant's RRF: each list adds 1/(rank+1), rank from 1 (1st = 0.5).
Embedding models (PubMedBERT, MedCPT) vs MiniLM: **not measured** (skipped, too slow on CPU).

## 3b. Rerankers compared (2026-12-05, `workflow_RAG/step8b_compare_rerankers.py`)

Dense top 20 → reranker → top 5, 36 English questions, retrieval only.

| Reranker | Size | paper@5 | page@5 | ms / question |
|---|---|---|---|---|
| none (dense top 5) | – | 32/36 | 24/36 | 4 |
| Xenova/ms-marco-MiniLM-L-6-v2 (project's) | 0.08 GB | 32/36 | 26/36 | 145 |
| jinaai/jina-reranker-v1-tiny-en | 0.13 GB | **34/36** | 27/36 | **128** |
| jinaai/jina-reranker-v1-turbo-en | 0.15 GB | 33/36 | **28/36** | 182 |
| BAAI/bge-reranker-base | 1.04 GB | 32/36 | 25/36 | 862 |

MiniLM-L-6's 26/36 = 0.72 reproduces row 8's page@5. Size didn't help; gaps are 1-2 questions.

Chosen after 3 eval runs each (2026-12-05): **jina tiny** (correctness tie 0.763 vs 0.767; faithful 0.96 vs 1.00; better retrieval, faster). Deployed API still on MiniLM-L-6.

## 4. End-to-end eval (50 English questions; correctness and faithfulness judged by Claude)

| Version | Correctness | Faithful | page@5 | Everyday answered | p50 / p95 | $ a run (eval) |
|---|---|---|---|---|---|---|
| Row 4: baseline (dense top 5) | 0.67 | 0.97 | 0.67 | – | 1.7 s / 3.9 s | $0.0052 |
| Deployed baseline (2026-11-18) | 0.68 | 0.91 | 0.67 | – | 2.0 s / 3.9 s | $0.0052 |
| Baseline reproduced, `workflow_RAG/step7_eval.py` (2026-12-05) | 0.67 | 0.97 | 0.67 | – | 1.9 s / 3.5 s | $0.0055 |
| Row 8 reproduced, `step7_eval.py --rerank MiniLM-L-6` (2026-12-05) | 0.76 | 1.00 | 0.72 | – | 2.1 s / 3.9 s | $0.0056 |
| MiniLM-L-6 reranker, 3 runs (2026-12-05) | 0.767 ± 0.009 | 1.00 | 0.72 | – | 2.1–2.3 s / 3.9–4.0 s | $0.0056 |
| jina-reranker-v1-tiny-en, 3 runs (2026-12-05) | 0.763 ± 0.021 | 0.96 | 0.75 | – | 2.2–2.5 s / 3.5–3.9 s | $0.0056 |
| Row 8: + reranker (dense top 20 → cross-encoder → top 5) | **0.78** | 0.97 | 0.72 | – | 2.5 s / – | $0.0054 |
| Rows 8 + 10: + on-topic check (3 runs) | 0.769 ± 0.008 | 0.952 | | 0.11 ± 0.10 | 2.94 s / 4.90 s | |
| **Rows 9 + 10: + corrective loop (3 runs)** | **0.792 ± 0.000** | **0.968** | | **0.89 ± 0.10** | 4.02 s / **22.5 s** | ~$0.0055 |

- Reproduction (2026-12-05): same chunks on 50/50 questions; 8 correctness verdicts flipped both ways and cancelled out (answer + judge noise).
- Reranker: `Xenova/ms-marco-MiniLM-L-6-v2`; raised correctness 0.67 → 0.78.
- Loop paths over 150 runs: 25 web answers, 5 fallbacks, 18 declined; off-topic 6/6 declined in every run.
- p95 22.5 s comes from the web path (15–25 s); answers from the papers stay under 6 s.

## 5. Grader: "are these 5 chunks enough to answer?" (CR-3, jury labels, 50 questions: 30 good, 20 weak)

| | Gemma 3 1B | Laya | **Jev** | Haiku 4.5 |
|---|---|---|---|---|
| Accuracy (1 run) | 0.74 | 0.76 | 0.84 | 0.84 |
| Weak judged good (costly) | 8 | 10 | 5 | 3 |
| Good judged weak | 5 | 2 | 3 | 5 |
| Median latency | 1.39 s (7.1 s cold) | 4.49 s | **0.35 s** | 0.74 s |
| Cost a grade | $0 | $0 | ~$0.00004 | ~$0.0011 |

3 runs each: **Jev 0.860 ± 0.000** (weak→good 4, good→weak 3, 0.33 s); Haiku 0.840 ± 0.000 (3, 5, 0.68 s).
Jev over 5 runs: 0.86 ± 0.014. **Chosen: Jev** (choice 20). Always-"good" baseline: 0.60.
Gemma 3 270M dropped at smoke test (said yes to everything: 0.92 for a sourdough question).
Jury: GPT-5.6 Sol, Gemini Pro, Grok 4.7; 47/50 unanimous; $0.84.

## 6. On-topic check (choice 24, 90 jury-labelled questions: 60 keep, 30 decline; 90/90 unanimous)

| Model | Cut | False declines (costly) | Missed off-topic | Accuracy | Median | Cost a call |
|---|---|---|---|---|---|---|
| **Jev** | **0.5** | **0** | **1** | **0.989** | 0.32 s | ~$0.000002 |
| Jev | 0.2 / 0.3 | 0 | 2 | 0.978 | 0.32 s | ~$0.000002 |
| Haiku 4.5 | yes/no | 0 | 1 | 0.989 | 0.51 s | ~$0.0001 |
| Laya | 0.2 | 1 | 8 | 0.900 | 0.28 s | $0 |
| Laya | 0.5 | 11 | 1 | 0.867 | 0.28 s | $0 |
| Gemma 3 1B | any | 2 | 21–22 | ~0.74 | 0.12 s (warm) | $0 |

**Jev kept; TOPIC_CUT 0.2 → 0.5.** OT-4 re-checked: 6/6 eval off-topic declined, lowest kept score 0.95. Jury cost $0.49.

## 7. Production cost and latency of one question (from the 150 loop runs, no judges)

| Step | Calls a question | Price | Cost a question |
|---|---|---|---|
| Jev: on-topic (~30 tokens) + grades (~860 tokens each) | 1 + 1.55 | $0.042 / M input | $0.00006 |
| Haiku rewrite (~400 in, 20 out) | 0.47 | $1 / $5 per M | $0.00024 |
| Claude answer (~2,300 in, 180 out) | 0.88 | $1 / $5 per M | $0.0028 |
| **LLM total** | | | **≈ $0.003** |
| Firecrawl (web on ~20% of questions, ~6 credits each) | 0.20 | 1,000 free credits/month | 1.2 credits |

Latency: median 4.0 s; paper answers < 6 s; web answers 15–25 s. Claude's answer ≈ 90% of LLM cost.
One answer alone: 2,293 in / 179 out tokens ≈ $0.003 (CA-11).
