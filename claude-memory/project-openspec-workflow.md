---
name: project-openspec-workflow
description: User rejected both test-first TDD and OpenSpec (2026-10-11); keep the process plain
metadata:
  node_type: memory
  type: project
  originSessionId: 57e020db-ea62-4357-ba0b-4e1abc62f00a
  modified: 2026-10-11T16:39:29.304Z
---

On 2026-10-11 the user rejected two process setups on branch rebuild/decision-layer:
1. Test-first TDD ("remove the bs tdd you did"): user-written test names first, per-function contracts in ARCHITECTURE.md, docs/TESTING.md. Deleted.
2. OpenSpec: installed, then removed after the user found it "stupid" (AI drafts the spec it then implements; the tool knows nothing about the project). openspec/, .claude/ commands and the CLI were removed.

Remaining docs: docs/SPEC.md (system overview), docs/ARCHITECTURE.md (module map + deployment), docs/decisions/ (ADRs).

**Why:** The user wants a simple process they can defend, not tooling ceremony.

**How to apply:** Don't re-propose TDD, OpenSpec or similar frameworks. Plain approach: user states what a feature must do, AI implements with tests, user reviews. Follow [[feedback-user-writes-code]] for when to edit files.
