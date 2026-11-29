---
name: feedback-update-decisions-pdf
description: "Every decision and result goes into docs/architecture-decisions.pdf right away, unasked, not only validation.md"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 57e020db-ea62-4357-ba0b-4e1abc62f00a
  modified: 2026-11-25T16:47:42.743Z
---

After any decision, result, fix or change of plan, update `docs/architecture-decisions.pdf`
(generator `docs/src/make_architecture_decisions.py`, rebuilt with a reportlab venv in the
scratchpad; both gitignored, local only, never committed) in the same turn, without being asked.

**Why:** 2026-11-25, after I recorded the TOPIC_CUT change only in validation.md and the spec:
"add this to decisions i don't need to remind all everytime".
**How to apply:** whenever a validation.md row is added, add the matching content to the PDF
too (tables, why, interview answer if it is a decision someone could challenge), rebuild, and
check the render. Pairs with [[feedback-report-everything]] and [[feedback-document-commands-pdf]].
