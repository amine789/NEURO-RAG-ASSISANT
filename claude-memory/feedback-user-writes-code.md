---
name: feedback-user-writes-code
description: "User writes the code themselves; only edit files when they explicitly say \"fix X\" / \"add it\", and treat ambiguous messages as questions"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 57e020db-ea62-4357-ba0b-4e1abc62f00a
  modified: 2026-10-02T20:55:01.892Z
---

The user writes most of the code themselves and asks Claude to review it and explain what comes next. Edit files only on an explicit instruction naming what to change ("fix number 7", "add it"). A garbled or ambiguous message (e.g. "fix thewhat is next") is a question: answer it and ask before touching code.

**Why:** On 2026-10-02 Claude read "fix thewhat is next" as "fix the remaining items" and rewrote `search_web` in correction/web_search.py; the user interrupted with "don't change the code i said what is next".

**How to apply:** Default to review, explain and recommend. When you're unsure whether a message asks for an edit, ask first.
