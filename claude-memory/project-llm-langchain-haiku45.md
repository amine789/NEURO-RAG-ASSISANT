---
name: project-llm-langchain-haiku45
description: "v3 Neuro-RAG LLM calls go through LangChain (ChatAnthropic) on claude-haiku-4-5, not the raw anthropic SDK or Haiku 5.5"
metadata:
  node_type: memory
  type: project
  originSessionId: 57e020db-ea62-4357-ba0b-4e1abc62f00a
  modified: 2026-11-19T16:14:40.885Z
---

Since 2026-11-07, every LLM call in v3 (answer step, later eval judge etc.) uses LangChain's `langchain_anthropic.ChatAnthropic` with model `claude-haiku-4-5`. User: "we will use langchain not anthropic", "everything langchain we use haiku 4.5". This replaces v2's "everything with haiku 5.5 via the anthropic SDK".

**Exception (2026-11-19):** the CRAG loop's grader (row 9) is not Haiku: the user wants cheap/local graders ("rather haiku we could use local cheaper model like gemma … as grader"). Graders compared: Jev, a fine-tuned cross-encoder, Gemma 3 1B and Laya (local via llama.cpp). Rewrite, answer and eval judges stay on Haiku 4.5.

**Why:** user's own stack choice; not explained further.

**How to apply:** write specs/code with `ChatAnthropic(model="claude-haiku-4-5", ...)`; don't set `effort`/`output_config` (Haiku 4.5 rejects effort); keep Claude's native citations by passing document blocks through ChatAnthropic. Related: [[project-v2-restart]].
