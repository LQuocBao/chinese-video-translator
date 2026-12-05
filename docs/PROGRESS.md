# Progress

Current phase: 2 — Media and ASR (complete — waiting at Phase 2 Gate for user approval before Phase 3)

## Done
- Phase 0 complete & committed (`c9ad431`): spikes S1–S5 passed on RTX 4050 (6 GB), `.env.example` created.
- Phase 1 complete & committed (`d605a7b`): monorepo foundation, Docker Compose Postgres/Redis, FastAPI + security middleware, Alembic v1–v4 migration, Storage, ExecutionBackend/Celery, Next.js shell, CI, UAT doc.
- Phase 2 Media & ASR complete & verified:
  - Media wrappers (`services/api/app/providers/media/`): argument-array `ffprobe` (display dimensions after rotation/SAR, audio & subtitle streams, VFR), `ffmpeg` (16 kHz mono WAV extraction, audio chunk slicing, H.264/AAC `+faststart` proxy, streaming waveform JSON, sparse thumbnails), `escape_ffmpeg_filter_path`, `check_disk_preflight`.
  - ASR domain (`services/api/app/providers/asr/`): provider-neutral `ASRProvider`, `plan_audio_chunks`, `to_absolute_segment` (`_ms`), `detect_asr_flags` (low confidence + hallucination detection), `reconcile_chunk_segments` (overlap boundary dedup with provenance).
  - API routes: local media import (restricted to `ALLOWED_IMPORT_ROOTS`), streaming upload, HTTP Range (`206`) media streaming, `/media/{id}/analyze`, `/media/{id}/proxy`, `/jobs/{id}`, `/jobs/{id}/events`, `/jobs/{id}/cancel`, `/jobs/{id}/retry`, `/projects/{id}/recognition/asr` (per-episode & series fan-out), `/projects/{id}/tracks`, `/tracks/{id}/entries`.
  - Workers: `workers/video_worker` (`analyze`, `generate_proxy`) and isolated `workers/asr_worker` (Python 3.12, `faster-whisper==1.2.1`, `av==15.1.0`, CUDA 12 wheels, Redis `cvt:gpu_lock`, checkpointed chunking, idempotent resume, raw JSON persistence, optional OpenCC).
  - Fixture generator: `scripts/make_fixtures.py` (landscape, portrait, square, rotated portrait, hardsub, multi-audio + softsub, Unicode path, mini-series).
- All Phase 2 checks green:
  - `python scripts/make_fixtures.py`: generated all 10 synthetic fixtures.
  - API: `ruff check .` (0), `ruff format --check .` (0), `mypy app` (0 issues in 49 files), `pytest -v` (22/22 passed, including rotation display dims, Unicode paths, HTTP Range 206, series fan-out, and crash/resume idempotency).
  - Workers: `ruff check .` passed in both `workers/video_worker` and `workers/asr_worker`.
  - Live E2E GPU test: imported `tmp/fixtures/Video Thử Nghiệm/视频 01.mp4`, ran live `video_worker` proxy job (`100%`) and isolated GPU `asr_worker` (`faster-whisper` on RTX 4050, `100%`, `Tracks created: 1`, `PHASE2_LIVE_E2E_PASS=true`).

## In progress
- (none — stopped at Phase 2 Gate)

## Blockers
- Awaiting user approval of Phase 2 Gate Report (and commit) before starting Phase 3 (OCR and Fusion).

## Next
- After user approves Phase 2 Gate: commit Phase 2, then kick off Phase 3 (frame sampling & ROI, isolated `workers/ocr_worker` with PaddleOCR GPU, temporal grouping, separate `on_screen_text` track, and non-destructive ASR/OCR fusion duplicate suggestions).

## Benchmarks / measured values
- GPU: NVIDIA GeForce RTX 4050 Laptop GPU (`6141 MiB` total VRAM, Driver `616.92`, CUDA UMD `13.4`).
- ASR `faster-whisper 1.2.1` (`medium`, `int8_float16`, 120s synthetic audio): peak VRAM `1115 MiB`, transcribe `2.64s`, RTF `0.022`.
- ASR `faster-whisper 1.2.1` (`medium`, `float16`, 120s synthetic audio): peak VRAM `2075 MiB`, load `2.49s`, transcribe `29.69s`, RTF `0.2474`.
- OCR `paddlepaddle-gpu 3.3.1` + `paddleocr 3.7.0` (single 640×240 frame): peak VRAM `423 MiB`, inference `0.75s`.

## Session log
- 2026-11-30: Completed Step 0 (`4d53207`) and Phase 0 Spikes S1–S5 (`c9ad431`).
- 2026-12-05: Completed Phase 1 (`d605a7b`) and Phase 2 (Media & ASR: ffprobe/ffmpeg, proxy/waveform/thumbs, disk preflight, isolated GPU `asr_worker`, checkpointed resume, series fan-out, 22/22 pytest + live GPU E2E passed).
