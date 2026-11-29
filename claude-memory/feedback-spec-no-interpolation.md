---
name: feedback-spec-no-interpolation
description: "Specs must leave no room for interpolation — a \"How it is built\" section with files, signatures, numbered steps and worked examples; every implementation choice written in the spec"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 57e020db-ea62-4357-ba0b-4e1abc62f00a
  modified: 2026-10-20T21:36:02.245Z
---

Every module spec has a **"How it is built"** section (between Settings and Acceptance criteria): files, function signatures and return types, each algorithm as numbered steps with a worked example (few-shot), the exact data read and how labels/values are derived, every error case. Rule: anything the code does is written there; anything not written isn't built. Choices I'd otherwise make silently are marked **(to confirm)** and listed with a reason; the user accepts or changes them before the marks are removed. Before a row is validated, check code against spec: nothing in the code may be missing from the spec. Approved on the grading spec (2026-10-20): "this how a specs should be written with few shots examples, no interpolation room".

**Why:** user said what/behaviour-only specs are "perfect recipes for interpolation, hallucination" — implementing grading, I made ~8 choices absent from its spec, and the user felt I was "just memorizing things"; they also need to write the code themselves from the spec in the third round.
**How to apply:** write every new spec this way; when implementing, never fill a gap silently — ask first or list it as "to confirm"; backfill the older specs one module at a time. Acceptance criteria stay self-contained Given/When/Then/Why examples. See [[project-v2-restart]].
