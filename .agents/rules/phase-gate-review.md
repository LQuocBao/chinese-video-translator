---
trigger: manual
description: "Checklist to run before declaring a phase finished. Invoke with an @ mention."
---

# Phase gate review checklist
1. Re-read the current `docs/phases/phase-N.md`; every item is done, or explicitly listed as not done with the reason.
2. Lint, type check and tests were actually run; exact commands and results are in the report.
3. Acceptance gate from `docs/TESTING_STRATEGY.md` for this phase is demonstrated, not assumed.
4. No secrets, media fixtures, or runtime data were committed.
5. `docs/PROGRESS.md` and `docs/DECISIONS.md` are updated.
6. OPEN decisions that affect the next phase are listed for the user.
7. Known limitations are stated plainly. Then stop and wait for the user.
