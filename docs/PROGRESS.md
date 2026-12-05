# Progress

Current phase: 1 — Foundation (complete — waiting at Phase 1 Gate for user approval before Phase 2)

## Done
- Phase 0 complete & committed (`c9ad431`): spikes S1–S5 passed on RTX 4050 (6 GB), `.env.example` created.
- Phase 1 Foundation complete & verified:
  - Monorepo scaffold: `docker-compose.yml`, `services/api/`, `workers/video_worker/`, `apps/web/`, `packages/contracts/errors.md`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml`.
  - Backend FastAPI (`/api/v1`): per-launch `X-App-Token` + `Origin`/`Host` middleware, uniform error envelope, `/health`, `/system/capabilities`, Project CRUD (archive default, single projects auto-create Episode 1).
  - SQLAlchemy 2.x models & Alembic migration `0001_initial_schema` covering v1–v4 tables (`episodes`, `episode_id`, `clips`, `split_runs`, `PortableJSON`, BIGINT `_ms`, DB check constraints).
  - `LocalFilesystemStorage` (Unicode/space safe, path traversal blocked) & `ExecutionBackend` + `CeleryExecutionBackend` + `workers/video_worker`.
  - Frontend Next.js App Router (strict TS, Tailwind v4, vi/en i18n, light/dark themes, server-side token proxy, Dashboard health + Project CRUD).
  - Created unified user testcase file `docs/USER_ACCEPTANCE_TEST.md` and updated `README.md` & `AGENTS.md`.
- All Phase 1 checks green:
  - API: `ruff check .` (0), `ruff format --check .` (0), `mypy app` (0 issues in 33 files), `pytest -v` (15/15 passed).
  - Worker: `ruff check .` (0).
  - Web: `tsc --noEmit` (0), `eslint .` (0), `vitest run` (2/2 passed), `next build` (0).
  - Live integration smoke test: `docker compose up -d` (`postgres=healthy`, `redis=healthy`), Alembic `upgrade -> downgrade -> upgrade` on PostgreSQL 16, live FastAPI + Celery worker (`smoke@MSI`), `401` without token, `/health` `ok` (`workers_online=1`), `/system/capabilities` (FFmpeg 9.1 + RTX 4050), live Project create/list/cleanup (`LIVE_SMOKE_PASS=true`).

## In progress
- (none — stopped at Phase 1 Gate)

## Blockers
- Awaiting user approval of Phase 1 Gate Report (and commit) before starting Phase 2 (Media & ASR).

## Next
- After user approves Phase 1 Gate: commit Phase 1, then kick off Phase 2 (Media import, ffprobe analysis, audio extraction, long-video segmentation + checkpoints, faster-whisper GPU ASR provider, transcript persistence & timestamp normalization).

## Benchmarks / measured values
- GPU: NVIDIA GeForce RTX 4050 Laptop GPU (`6141 MiB` total VRAM, Driver `616.92`, CUDA UMD `13.4`).
- ASR `faster-whisper 1.2.1` (`medium`, `int8_float16`, 120s synthetic audio): peak VRAM `1115 MiB`, transcribe `2.64s`, RTF `0.022`.
- ASR `faster-whisper 1.2.1` (`medium`, `float16`, 120s synthetic audio): peak VRAM `2075 MiB`, load `2.49s`, transcribe `29.69s`, RTF `0.2474`.
- OCR `paddlepaddle-gpu 3.3.1` + `paddleocr 3.7.0` (single 640×240 frame): peak VRAM `423 MiB`, inference `0.75s`.

## Session log
- 2026-11-30: Completed Step 0 (`4d53207`) and Phase 0 Spikes S1–S5 (`c9ad431`).
- 2026-12-05: Completed Phase 1 Foundation (monorepo, Docker Compose Postgres/Redis, FastAPI, Alembic v1-v4 migration, Storage, ExecutionBackend/Celery, Next.js shell, CI, UAT doc); all automated tests & live Postgres/Redis/FastAPI/Celery smoke tests passed.
