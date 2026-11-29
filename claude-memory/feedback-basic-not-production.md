---
name: feedback-basic-not-production
description: "Neuro-RAG is a basic learning project, not production code; keep designs simple"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 57e020db-ea62-4357-ba0b-4e1abc62f00a
  modified: 2026-11-13T21:34:18.614Z
---

Neuro-RAG is basic code, not production. Keep designs minimal; don't add production machinery (async rewrites, extra layers) that forces refactoring validated rows.

**Why:** 2026-11-13 the user asked for async in row 5, which meant splitting validated search/answer into helpers plus async twins; the user lost track of the code, got angry, and said "return to the baseline and know this a basic not production code".

**How to apply:** choose the simplest design that works; when a later row would need validated code reshaped, say so up front in that row's spec. Related: [[feedback-user-writes-code]], [[feedback-spec-no-interpolation]].
