# Progress

Current phase: 0 (complete — waiting at Phase 0 Gate for user approval before Phase 1)

## Done
- Blueprint v5 prepared (v2 patches + social-media publishing + series input and short-clip auto-split + Antigravity rules and skills).
- Step 0 completed: initialized Git repo, created `.gitignore`, committed Blueprint v5 (`4d53207`).
- Phase 0 environment verified: Windows 11, i5-12450H, 31.71 GB RAM, RTX 4050 Laptop GPU (6141 MiB VRAM, Driver 616.92, CUDA UMD 13.4), Python 3.12.10 & 3.11.16, `uv 0.12.5`, Node `v26.5.0`, Docker `29.8.2` / Compose `v5.5.1`, FFmpeg/ffprobe `9.1-full_build` installed via winget.
- Spike S1 (Queue on Windows): PASS WITH CAVEAT (`celery 5.7.0`, `redis 8.2.0`, `packaging 26.3`; `--pool=solo` crash/resume + cancel pass; Celery `time_limit` not enforced on Windows).
- Spike S2 (CUDA & venvs): PASS (`faster-whisper 1.2.1` + `av 15.1.0` on GPU in Python 3.12 venv; `paddlepaddle-gpu 3.3.1` + `paddleocr 3.7.0` on GPU in Python 3.11 venv; confirmed library conflicts requiring separate venvs).
- Spike S3 (Unicode paths & FFmpeg filters): PASS (Vietnamese + Chinese + spaces path, `cv2.imdecode`, `ass` filter + `fontsdir` escape helper with unit test, atomic rename).
- Spike S4 (Proxy playback & ASS preview): PASS (H.264/AAC `+faststart` proxies from HEVC MKV & AVI, HTTP Range `206 Partial Content`, `jassub 2.5.38` modern WASM matched FFmpeg `libass` frame on Vietnamese diacritics).
- Spike S5 (VRAM benchmark): PASS (`medium` `int8_float16` = 1115 MiB peak, RTF 0.022; `medium` `float16` = 2075 MiB peak, RTF 0.2474; OCR = 423 MiB peak; policy `GPU_CONCURRENCY_LIMIT=1`).
- Created `.env.example` (no secrets).
- Updated `docs/PLATFORM_RISKS_WINDOWS.md`, `docs/DECISIONS.md`, and `docs/PROGRESS.md`.

## In progress
- (none — stopped at Phase 0 Gate)

## Blockers
- Awaiting user approval of Phase 0 Gate Report to begin Phase 1.
- OPEN decisions pending user input: `D-005`, `D-009`, `D-014` (needed before Phase 4/5), `D-017` (Phase 5B), `D-020`, `D-023` (Phase 5C), `D-013` (Phase 5/6). None block Phase 1 foundation.

## Next
- After user approves Phase 0 Gate: start Phase 1 (Foundation — monorepo scaffold, Docker Compose PostgreSQL/Redis, FastAPI + Alembic migrations including series/episodes/clips, ExecutionBackend + Celery worker health, Next.js shell with light/dark theme & vi/en i18n, Project CRUD).

## Benchmarks / measured values
- GPU: NVIDIA GeForce RTX 4050 Laptop GPU (`6141 MiB` total VRAM, Driver `616.92`, CUDA UMD `13.4`).
- ASR `faster-whisper 1.2.1` (`medium`, `int8_float16`, 120s synthetic audio): peak VRAM `1115 MiB`, transcribe `2.64s`, RTF `0.022`.
- ASR `faster-whisper 1.2.1` (`medium`, `float16`, 120s synthetic audio): peak VRAM `2075 MiB`, load `2.49s`, transcribe `29.69s`, RTF `0.2474`.
- OCR `paddlepaddle-gpu 3.3.1` + `paddleocr 3.7.0` (single 640×240 frame): peak VRAM `423 MiB`, inference `0.75s`.

## Session log
- 2026-11-30: Completed Step 0 (`4d53207`), installed FFmpeg `9.1-full_build`, verified machine baseline, completed all 5 Phase 0 Spikes (S1–S5 PASS), created `.env.example`, updated `PLATFORM_RISKS_WINDOWS.md`, `DECISIONS.md`, and `PROGRESS.md`, delivered Phase 0 Gate Report.
