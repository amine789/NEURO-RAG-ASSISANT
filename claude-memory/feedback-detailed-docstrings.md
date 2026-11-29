---
name: feedback-detailed-docstrings
description: "Docstrings and code explanations must be detailed — what is called, with which parameters, what comes back, edge cases, errors"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 57e020db-ea62-4357-ba0b-4e1abc62f00a
  modified: 2026-11-20T13:58:33.387Z
---

Function docstrings (and explanations of code) must spell out the details, not a one-line summary:
what the function calls (endpoint/API and its parameters), why each choice was made, the exact
shape of what it returns (with an example), edge cases (None, empty, skips), and what it raises
and who catches it.

**Why:** 2026-11-20, on scripts/fetch_grader_papers.py: "bro write good function explanation most
of explanations omits details". One-line docstrings like "PMCIDs matching the query" left them
asking what each part does.
**How to apply:** for new functions, write the full docstring from the start (Args/steps/Returns/
Raises in plain sentences, with a concrete example value). Chat replies can stay short
([[feedback-adhd-replies]]); the detail goes in the code.
