---
name: feedback-user-runs-code
description: "Generate code but don't run builds, tests or evals; the user runs them and reports back"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 57e020db-ea62-4357-ba0b-4e1abc62f00a
  modified: 2026-11-16T21:27:17.735Z
---

When implementing, write the code and tests but don't execute them (no test runs, builds, parsing the corpus, evals). Give the user the commands instead.

**Why:** user interrupted twice ("stop it let me run it muself" on the eval; "jut implement the code let me run it myself" on ingest) — they want to run and see results themselves.
Docker builds count too: on 2026-11-16 they rejected an image rebuild with "i will build myself".

**How to apply:** after writing code, list the exact commands to run and what to expect; wait for their output. Read-only inspection (reading files, library source) is fine. See [[feedback-user-writes-code]].
