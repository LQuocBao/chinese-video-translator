---
name: phase-gate-report
description: Produces the end-of-phase report and stops at the gate for the Chinese Video Translator project. Use when a phase's checklist is complete or the user asks for a status report.
---

# Phase gate report

1. Run the lint, type check and test commands for everything changed in this phase. Do not report results you did not obtain.
2. Write the report in Vietnamese for the user, using tables:
   - Checklist table: each item in `docs/phases/phase-N.md` with status (done, partial, not done) and evidence.
   - Commands table: exact command, pass or fail, key output.
   - Files changed (short list).
   - Limitations and known issues.
   - Decisions needed from the user (OPEN items).
   - Proposed next step.
3. Update `docs/PROGRESS.md` and `docs/DECISIONS.md`.
4. Stop. Do not start the next phase until the user says so.
