---
name: feedback-report-everything
description: "Record every result in validation.md, including failures, dropped options and bad latency, not just the winners"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 57e020db-ea62-4357-ba0b-4e1abc62f00a
  modified: 2026-11-20T23:12:16.444Z
---

Every measured result goes into the module's validation.md (and the spec's choices when it
changes a decision): failures, dropped options (e.g. Gemma 270M saying yes to sourdough),
latency problems, smoke tests, not only the final numbers.

**Why:** 2026-11-21, while the grader comparison ran slow (~7 s a grade): "we will report
everything". Earlier: "please record everything, this is the most confusing step".
**How to apply:** after any run the user pastes, add a dated row with the numbers and what
they mean; flag target misses (e.g. p95 latency) plainly. Pairs with [[feedback-document-commands-pdf]].
