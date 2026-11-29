---
name: project-next-after-neuro-rag
description: "Planned project after Neuro-RAG — contract-review agent on self-hosted inference, with containers and deployment"
metadata:
  node_type: memory
  type: project
  originSessionId: 57e020db-ea62-4357-ba0b-4e1abc62f00a
  modified: 2026-10-30T21:42:03.189Z
---

After finishing Neuro-RAG, the user wants a separate, non-neuroscience project with an agent plus inference (discussed 2026-10-30). Current shape: a contract-review agent for privacy-bound legal teams, on an open-weight model served with vLLM (quantization, structured output, cost/latency/quality vs Claude, eval on CUAD). The user asked that containers (Docker Compose: vllm, api, db) and deployment (cloud GPU demo, then on-prem compose) be part of it from the start.

**Why:** wants an advanced, commercial-feeling portfolio piece away from Neuro-RAG.
**How to apply:** don't start it until Neuro-RAG is finished and deployed; when it starts, use the same ROADMAP + specs layout ([[project-v2-restart]]).
