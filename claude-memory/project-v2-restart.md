---
name: project-v2-restart
description: "v3 branch (2026-10-25) restarts from scratch, specs included; v2 holds the finished second pass. Docs layout ROADMAP + specs/<module>/{spec,validation}.md"
metadata:
  node_type: memory
  type: project
  originSessionId: 57e020db-ea62-4357-ba0b-4e1abc62f00a
  modified: 2026-10-25T16:29:04.231Z
---

Branches: v1 work on local `rebuild/decision-layer`; second pass on `v2` (2026-10-17 to 2026-10-22, rows 1–7a built by Claude, last commit e7c8b7d with the corrective eval runs, reports not built). On 2026-10-25 the user chose to restart again on branch `v3`, **rewriting the specs too**: v3 keeps only `.gitignore`, `.env.example` and `eval/questions.jsonl` (the papers live in gitignored `data/`). The deletions were left uncommitted.

Docs layout, chosen by the user: `docs/ROADMAP.md` (product + every functionality in build order with status), `docs/ARCHITECTURE.md` (thin frame), `docs/decisions/`, and `docs/specs/<module>/spec.md` + `validation.md`. A module's spec is filled only when its roadmap row starts. Specs follow [[feedback-spec-no-interpolation]]. In v3 the user writes most of the code; v2's specs, decisions and results are reference material.

**Why:** user couldn't defend AI-written code; got frustrated when I kept reshuffling the process. They want a fixed plan, worked functionality by functionality.
**How to apply:** stick to this layout; don't propose new structures or frameworks; don't spec ahead of the current row; new ideas go in the roadmap's "candidates" or as open questions. See [[feedback-user-writes-code]], [[project-openspec-workflow]].
