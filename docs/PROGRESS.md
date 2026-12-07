# Progress

Current phase: 4 — Translation (complete — waiting at Phase 4 Gate for user approval before Phase 5)

## Done
- Phase 0 complete & committed (`c9ad431`): spikes S1–S5 passed on RTX 4050 (6 GB), `.env.example` created.
- Phase 1 complete & committed (`d605a7b`): monorepo foundation, Docker Compose Postgres/Redis, FastAPI + security middleware, Alembic v1–v4 migration, Storage, ExecutionBackend/Celery, Next.js shell, CI, UAT doc.
- Phase 2 complete & committed (`6a511b2`): media pipeline, ffprobe/ffmpeg, proxy/waveform/thumbs, disk preflight, isolated GPU `asr_worker`, checkpointed resume, series fan-out.
- Phase 3 complete & committed (`98b1cf3`): OCR PTS sampling, isolated GPU `ocr_worker` (PaddleOCR), temporal grouping + watermark detection, external/embedded subtitle import, non-destructive Fusion.
- Phase 4 Translation complete & verified:
  - Provider-neutral interface & strict schema validator (`services/api/app/providers/translation/`): 1-to-1 `segment_id` integrity check catching missing, extra, and duplicate IDs (`PROVIDER_ERROR`), versioned prompt `v1` with glossary, characters (`name_convention` + `preferred_pronouns`), per-track style, and bounded + cross-episode context.
  - Free-tier friendly Cloud & Local adapters (D-005 & D-009): `GeminiTranslationProvider`, `OpenAICompatibleTranslationProvider` (Groq / OpenAI / DeepSeek), and `OllamaTranslationProvider` (truthful `not_configured` / `unavailable` health probe).
  - Project-level Glossary & Characters (`app/services/glossary.py`, `app/api/v1/glossary.py`), including term-change affected-entries review list (`/glossary/{term_id}/affected-entries`).
  - Translation runner (`app/services/translation.py`, `app/api/v1/translation.py`): token/cost estimator (`/translation/estimate`), mandatory cloud privacy confirmation, `TranslationMemory` reuse across episodes, bounded retry, versioned snapshots in `subtitle_entry_versions`, manual edit (`status == "edited"`) protection, and Vietnamese QA flags (`app/providers/subtitles/qa_flags.py` + `GET /projects/{id}/qa-flags`).
- All Phase 4 checks green:
  - API: `ruff check .` (0), `ruff format --check .` (0), `mypy app` (0 issues in 74 source files), `pytest -v` (31/31 passed).

## In progress
- (none — stopped at Phase 4 Gate)

## Blockers
- Awaiting user approval of Phase 4 Gate Report (and commit) before starting Phase 5 (Editor & Export).
- OPEN decision needed before Phase 5: **D-014** (licensed font set for Vietnamese ASS rendering — e.g. `Noto Sans` / `Be Vietnam Pro`).

## Next
- After user approves Phase 4 Gate & confirms D-014: commit Phase 4, produce low-fidelity wireframes in `docs/wireframes/` per `UI_UX_SPECIFICATION.md`, and kick off Phase 5 (Video preview + JASSUB ASS overlay, subtitle editor with split/merge/autosave/undo-redo, SRT/ASS/MP4 hard & soft-mux export, `cover_region` & `disable_embedded`, light & dark theme visual checks).

## Benchmarks / measured values
- GPU: NVIDIA GeForce RTX 4050 Laptop GPU (`6141 MiB` total VRAM, Driver `616.92`, CUDA UMD `13.4`).
- ASR `faster-whisper 1.2.1` (`medium`, `int8_float16`, 120s synthetic audio): peak VRAM `1115 MiB`, transcribe `2.64s`, RTF `0.022`.
- ASR `faster-whisper 1.2.1` (`medium`, `float16`, 120s synthetic audio): peak VRAM `2075 MiB`, load `2.49s`, transcribe `29.69s`, RTF `0.2474`.
- OCR `paddlepaddle-gpu 3.3.1` + `paddleocr 3.7.0` (single 640×240 frame): peak VRAM `423 MiB`, inference `0.75s`.

## Session log
- 2026-11-30: Completed Step 0 (`4d53207`) and Phase 0 Spikes S1–S5 (`c9ad431`).
- 2026-12-05: Completed Phase 1 (`d605a7b`), Phase 2 (`6a511b2`), and Phase 3 (`98b1cf3`).
- 2026-12-07: Completed Phase 4 (Translation providers Gemini/Groq/OpenAI/DeepSeek/Ollama, strict ID validator, glossary/characters/TM, cost estimate, manual-edit protection, Vietnamese QA flags; 31/31 pytest + ruff + mypy passed).
