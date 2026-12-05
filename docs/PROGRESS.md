# Progress

Current phase: 3 — OCR and Fusion (complete — waiting at Phase 3 Gate for user approval before Phase 4)

## Done
- Phase 0 complete & committed (`c9ad431`): spikes S1–S5 passed on RTX 4050 (6 GB), `.env.example` created.
- Phase 1 complete & committed (`d605a7b`): monorepo foundation, Docker Compose Postgres/Redis, FastAPI + security middleware, Alembic v1–v4 migration, Storage, ExecutionBackend/Celery, Next.js shell, CI, UAT doc.
- Phase 2 complete & committed (`6a511b2`): media pipeline, ffprobe/ffmpeg, proxy/waveform/thumbs, disk preflight, isolated GPU `asr_worker`, checkpointed resume, series fan-out.
- Phase 3 OCR & Fusion complete & verified:
  - OCR domain (`services/api/app/providers/ocr/`): PTS-based frame sampling (`fps` + `showinfo` + `-fps_mode vfr`), ROI (`full_frame`, `bottom_band`, `custom`), profiles (`fast`, `balanced`, `accurate`), temporal grouping into display events (`group_ocr_observations`) with static watermark/logo detection (`static_watermark` flag).
  - Isolated OCR GPU worker (`workers/ocr_worker/`): Python 3.11, `paddlepaddle-gpu==3.3.1`, `paddleocr==3.7.0`, CUDA 12.6 DLL wheels + Windows DLL registration, `cv2.imdecode` bytes read, shared Redis `cvt:gpu_lock`, persists `ocr_observations`, `ocr_raw` JSON, and separate `on_screen_text` track.
  - External & embedded subtitles (`services/api/app/providers/subtitles/`): `.srt`/`.ass`/`.vtt` import with auto encoding detection (`UTF-8-SIG`, `UTF-8`, `GB18030/GBK`, `Big5`), FFmpeg embedded subtitle extraction into separate `embedded_source` track.
  - Non-destructive Fusion (`services/api/app/providers/fusion/`, `app/services/fusion.py`, `app/api/v1/fusion.py`): matches `dialogue` vs `on_screen_text` by temporal overlap & normalized text similarity (`likely_duplicate`, `related`, `unrelated`) without deleting any source record; supports user review via `PATCH /fusion-matches/{id}`.
- All Phase 3 checks green:
  - API: `ruff check .` (0), `ruff format --check .` (0), `mypy app` (0 issues in 62 files), `pytest -v` (26/26 passed).
  - OCR Worker: `ruff check .` (0).
  - Live E2E GPU OCR test: `workers/ocr_worker` (`p3_ocr@MSI`) on RTX 4050 GPU processed `tmp/fixtures/hardsub_zh.mp4` (`ocr_obs=6`, grouped `ocr_entries=3`, `progress=100%`, `PHASE3_LIVE_E2E_PASS=true`).

## In progress
- (none — stopped at Phase 3 Gate)

## Blockers
- Awaiting user approval of Phase 3 Gate Report (and commit) before starting Phase 4 (Translation).
- OPEN decisions needed before Phase 4: **D-005** (default cloud translation provider) and **D-009** (local translation model/runtime).

## Next
- After user approves Phase 3 Gate & answers D-005 / D-009: commit Phase 3, then kick off Phase 4 (Translation provider interface, cloud + local adapters, glossary/character dictionary/name conventions, batching with bounded context & schema validation, manual edit protection, translation memory, cost estimate).

## Benchmarks / measured values
- GPU: NVIDIA GeForce RTX 4050 Laptop GPU (`6141 MiB` total VRAM, Driver `616.92`, CUDA UMD `13.4`).
- ASR `faster-whisper 1.2.1` (`medium`, `int8_float16`, 120s synthetic audio): peak VRAM `1115 MiB`, transcribe `2.64s`, RTF `0.022`.
- ASR `faster-whisper 1.2.1` (`medium`, `float16`, 120s synthetic audio): peak VRAM `2075 MiB`, load `2.49s`, transcribe `29.69s`, RTF `0.2474`.
- OCR `paddlepaddle-gpu 3.3.1` + `paddleocr 3.7.0` (single 640×240 frame): peak VRAM `423 MiB`, inference `0.75s`.

## Session log
- 2026-11-30: Completed Step 0 (`4d53207`) and Phase 0 Spikes S1–S5 (`c9ad431`).
- 2026-12-05: Completed Phase 1 (`d605a7b`), Phase 2 (`6a511b2`), and Phase 3 (OCR & Fusion: PTS sampling, isolated GPU `ocr_worker`, temporal grouping + watermark detection, external/embedded subtitle import, non-destructive Fusion, 26/26 pytest + live GPU OCR E2E passed).
