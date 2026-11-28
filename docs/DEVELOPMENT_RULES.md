# Development Rules for Coding Agents

## 1. General
- Read all docs before implementation.
- Follow phase gates; do not implement later phases prematurely.
- Inspect existing repository before changing files.
- Do not invent requirements. If a decision is missing, document the assumption and ask only when blocking.
- Keep changes small, testable, and reversible.
- Update docs when architecture or behavior changes.
- Never claim tests pass unless actually run.

## 2. Architecture
- Keep frontend, API, workers, providers, and storage boundaries explicit.
- API requests enqueue long-running work; workers perform it.
- Do not run ASR/OCR/render synchronously in HTTP handlers.
- Keep domain models provider-neutral.
- Use adapters/interfaces for ASR, OCR, translation, storage, and execution.
- Avoid premature microservices.
- Do not put business logic in React components.

## 3. Python
- Use type hints.
- Use Pydantic schemas at API boundaries.
- Use SQLAlchemy 2.x and Alembic.
- Use structured logging.
- Use `pathlib`.
- Use subprocess argument lists for FFmpeg; never shell string interpolation.
- Handle cancellation, timeouts, cleanup, and partial failures.
- Separate CPU and GPU task queues.
- Pin compatible dependency versions; document CUDA/PyTorch/Paddle compatibility.
- Avoid importing/loading large AI models at API startup.

## 4. TypeScript
- Strict TypeScript; avoid `any`.
- Centralize API client and generated/shared types.
- Use stable entity IDs.
- Keep server/client component boundaries intentional.
- Handle loading, empty, error, and reconnect states.
- Use accessible controls and keyboard navigation.

## 5. Database
- All schema changes through Alembic.
- Never silently drop user data.
- Use transactions for editor mutations and version creation.
- Store media in storage, not database blobs.
- Use UTC for audit timestamps and integer milliseconds (`_ms`) for the media timeline.

## 6. Jobs and reliability
- Every task must be idempotent or explicitly guarded.
- Persist stage status and outputs.
- Retry only transient errors automatically.
- Use bounded retries/backoff.
- Do not duplicate subtitle entries on retry.
- Cancellation occurs at safe boundaries.
- Persist durable events in PostgreSQL; Redis is not the only record.

## 7. Security
- Localhost binding by default.
- Keep secrets in backend environment variables.
- Validate uploads, paths, filenames, and export settings.
- No arbitrary shell execution.
- Do not expose absolute local paths or API secrets to frontend.
- Configure CORS narrowly.

## 8. UI and product
- Support light and dark themes.
- OCR and dialogue tracks stay separate.
- Original video remains immutable.
- Manual translation edits must be protected.
- Long lists must be virtualized/paginated.
- Show accurate job progress and clear error messages.

## 9. Required workflow for each task
1. State intended files and implementation plan.
2. Implement the smallest coherent slice.
3. Run formatting, lint, type checks, unit tests.
4. Run integration/smoke tests where applicable.
5. Report changed files, commands run, results, known limitations, next phase.
6. Stop at phase gate for user review.

## 10. Tooling (fixed unless the user approves a change)
- Python: ruff (lint + format), mypy (strict on app code), pytest, pytest-asyncio, coverage.
- TypeScript: eslint, prettier, `tsc --noEmit`, vitest, Playwright for E2E.
- pre-commit hooks for the above; CI workflow running the same commands (GitHub Actions or equivalent, Windows runner for path-sensitive tests).
- Conventional commits; one phase per branch; small PRs.

## 11. Session hygiene for agents
- At the start: read `AGENTS.md`, `docs/PROGRESS.md`, current `docs/phases/phase-N.md`.
- At the end: update `docs/PROGRESS.md` (done, in progress, blockers, next) and `docs/DECISIONS.md` if anything was decided.
- Never leave the repo in a state where tests were not run without saying so in PROGRESS.md.

## 12. Windows-specific rules
- Treat every path as possibly containing spaces, Vietnamese diacritics and Chinese characters.
- Read images via bytes (`cv2.imdecode`) instead of `cv2.imread(path)` for non-ASCII paths.
- Use a single shared helper to escape paths inside FFmpeg filter strings; never hand-escape elsewhere.
- Test on paths such as `D:\Video Thử Nghiệm\视频 01.mp4`.
