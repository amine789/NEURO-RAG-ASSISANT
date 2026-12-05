# Eval and baseline score: validation

How each acceptance criterion in [spec.md](spec.md) is checked, and the results.
The examples are in the spec; this file says where each one runs.

## Checks

- **Unit test** (`tests/test_eval.py`): fake `search_fn`, `answer_fn` and
  judge LLM, questions written in the test or picked from
  `eval/questions.jsonl`, a temporary results folder. No API call, no Qdrant.
- **LLM test** (`tests/test_eval_llm.py`, marked `llm`): the two judges on
  real Haiku 4.5. Five calls, about $0.005.
- **Full run:** the baseline, run by hand: 50 runs, about $0.25 and 4
  minutes.

| Criterion | Kind | Test |
|---|---|---|
| EV-1 | unit | `test_EV1_every_question_run_repeats_times` |
| EV-2 | unit | `test_EV2_failing_run_recorded_and_eval_continues` |
| EV-3 | unit | `test_EV3_cost_estimate_printed_before_any_call` |
| EV-4 | unit | `test_EV4_search_hits_from_expected_sources` |
| EV-5 | unit | `test_EV5_cites_expected_from_answer_sources` |
| EV-6 | unit | `test_EV6_not_covered_for_decline_questions` |
| EV-7 | unit | `test_EV7_only_answered_questions_judged_for_correctness` |
| EV-8 | unit | `test_EV8_cost_from_tokens` |
| EV-9 | unit | `test_EV9_judge_failure_recorded_run_kept` |
| EV-10 | llm | `test_EV10_correctness_judge_tells_three_apart` |
| EV-11 | llm | `test_EV11_faithfulness_judge_catches_unsupported_claim` |
| EV-12 | unit | `test_EV12_report_overall_and_by_type` |
| EV-13 | unit | `test_EV13_report_lists_not_correct_with_reasons` |
| EV-14 | full run | run it; copy the `all` row below |

Commands:
```
pytest tests/test_eval.py -v
pytest tests/test_eval_llm.py -m llm -v
python -m neuro_rag.eval.run --name baseline
```

## Results

| Date | Version | Result | Notes |
|---|---|---|---|
| 2026-11-09 | v3, uncommitted | spec written | not built yet |
| 2026-11-16 | v3, `24ba0d8` | free tests and EV-10/EV-11 passed; baseline run | folder `eval/results/2026-11-16_1939_baseline/` |
| 2026-12-05 | workflow_RAG rebuild, new laptop | **baseline reproduced**: `python workflow_RAG/step7_eval.py` (`workflow_RAG/data/eval_2026-12-05_0007.jsonl`) | 50 runs, 0 failed, 0 judge errors, $0.27. correctness **0.67** (= 0.67), faithful **0.97** (= 0.97), paper@5 0.89 (=), page@5 0.67 (=), not covered 1.00 (=); retrieved chunks identical on 50/50 questions. Differs, all from Claude's answers, not retrieval: cites expected 0.89 vs 0.86 (q23: 'papers don't directly address it, however…' then cites the expected paper), cites papers 0.17 vs 0.00 (q46 borderline answered with citations the same way); 8 correctness verdicts flipped (up: q01, q23, q28, q33; down: q22, q26, q34, q35) and cancel out to the same 0.67, i.e. answer + judge noise of ±0.5 on ~1 in 5 judged questions. p50 1.9 s (1.7), p95 3.5 s (3.9), $0.0055 a question (0.0052) |

### Baseline, 2026-11-16

50 runs, 0 failed, 0 judge calls failed, $0.26 total.

| questions | runs | correctness | faithful | paper@5 | page@5 | cites expected | not covered | cites papers | p50 s | p95 s | $ per run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 50 | 0.67 | 0.97 | 0.89 | 0.67 | 0.86 | 1.00 | 0.00 | 1.7 | 3.9 | 0.0052 |

Read from the reasons in `report.md`:

- **6 wrong verdicts, all false "not covered":** q06, q12, q14, q21, q23, q36. The papers cover
  them, but the answer said they don't. Several are casual phrasings ("lifting weights",
  "pictures", "a pill after studying"): a search and question-rewriting problem (rows 8 and 9).
- **12 partial:** right but missing details from the reference (rescue experiments, mechanisms).
- **1 unfaithful run:** q24, a sentence about lesioned animals not supported by its source.
- **Borderline (6 runs) cites papers 0.00:** all six said "not covered"; reported only (row 10).
- **Off-domain and out-of-corpus:** all 8 correctly said "not covered".
| 2026-12-05 | workflow_RAG rebuild | **row 8 reproduced**: `python workflow_RAG/step7_eval.py --rerank Xenova/ms-marco-MiniLM-L-6-v2` (`workflow_RAG/data/eval_2026-12-05_1708_ms-marco-MiniLM-L-6-v2.jsonl`) | 50 runs, 0 failed, $0.28. correctness **0.76** (row 8: 0.78), faithful **1.00** (0.97), paper@5 0.89, page@5 **0.72** (= 0.72), cites expected 0.86, not covered 1.00, cites papers 0.00; p50 2.1 s, p95 3.9 s, $0.0056 a question (0.0054). Same 5 chunks as the 2026-11-18 rerank run on 50/50 questions; 7 correctness verdicts changed (q02, q04, q34, q35 down; q12, q14, q25 up), net -0.5: judge/answer noise |
| 2026-12-05 | workflow_RAG rebuild | **jina tiny on the full eval**: `python workflow_RAG/step7_eval.py --rerank jinaai/jina-reranker-v1-tiny-en` (`workflow_RAG/data/eval_2026-12-05_1718_jina-reranker-v1-tiny-en.jsonl`) | 50 runs, 0 failed, $0.28. correctness **0.74** (MiniLM-L-6 same day: 0.76), faithful **0.94** (1.00: 2 unfaithful, q07 'phase-based mechanism rather than theta coherence', q30 'the front-most part of the prefrontal cortex'), paper@5 **0.94** (0.89), page@5 **0.75** (0.72), cites expected **0.94** (0.86), not covered 1.00, cites papers 0.17 (0.00); p50 2.2 s, p95 3.6 s, $0.0056. Better retrieval, answers not better: 11 verdicts differ from the MiniLM run, both ways (q15 changed with the same chunks, so part is judge noise). One run each can't separate 0.74 from 0.76: repeated below |
| 2026-12-05 | workflow_RAG rebuild | reranker repeats: MiniLM-L-6 run 2 (`workflow_RAG/data/eval_2026-12-05_1733_ms-marco-MiniLM-L-6-v2.jsonl`) | correctness 0.78, faithful 1.00, paper@5 0.89, page@5 0.72, cites expected 0.89, not covered 1.00, cites papers 0.00; p50 2.3 s, p95 4.0 s, $0.0057. MiniLM so far: 0.76, 0.78 |
| 2026-12-05 | workflow_RAG rebuild | reranker repeats: MiniLM-L-6 run 3 (`workflow_RAG/data/eval_2026-12-05_1738_ms-marco-MiniLM-L-6-v2.jsonl`) | correctness 0.76, faithful 1.00, paper@5 0.89, page@5 0.72, cites expected 0.89, not covered 1.00, cites papers 0.00; p50 2.1 s, p95 3.9 s, $0.0056. MiniLM over 3 runs: 0.76, 0.78, 0.76 → mean 0.767 ± 0.009 |
| 2026-12-05 | workflow_RAG rebuild | reranker repeats: jina tiny run 2 (`workflow_RAG/data/eval_2026-12-05_2121_jina-reranker-v1-tiny-en.jsonl`) | correctness 0.79, faithful 1.00, paper@5 0.94, page@5 0.75, cites expected 0.94, not covered 1.00, cites papers 0.17; p50 2.5 s, p95 3.9 s, $0.0057. tiny so far: 0.74, 0.79 |
| 2026-12-05 | workflow_RAG rebuild | reranker repeats: jina tiny run 3 (`workflow_RAG/data/eval_2026-12-05_2125_jina-reranker-v1-tiny-en.jsonl`) | correctness 0.76, faithful 0.94 (q16 'BDNF is crucial for both recent and remote memory formation', q30 'the vmPFC can directly influence memory organization…'), paper@5 0.94, page@5 0.75, cites expected 0.94, not covered 1.00, cites papers 0.17; p50 2.3 s, p95 3.5 s, $0.0056 |
| 2026-12-05 | workflow_RAG rebuild | **rerankers over 3 runs each** | correctness: MiniLM-L-6 **0.767 ± 0.009** (0.76, 0.78, 0.76), jina tiny **0.763 ± 0.021** (0.74, 0.79, 0.76): a tie. faithful: MiniLM 1.00 in all 3; tiny 0.96 (0.94, 1.00, 0.94), q30 unfaithful in 2 of 3 tiny runs and never with MiniLM. Retrieval (deterministic): tiny paper@5 0.94 vs 0.89, page@5 0.75 vs 0.72, cites expected 0.94 vs ~0.88, 128 vs 145 ms a question. Better retrieval did not turn into better answers. **Chosen: jina tiny** (user's decision, 2026-12-05): answers tie, retrieval better and faster; accepted cost: faithful 0.96 vs 1.00 (watch q30). Applies to workflow_RAG; the deployed API still runs MiniLM-L-6 (`config.RERANK_MODEL`) |
