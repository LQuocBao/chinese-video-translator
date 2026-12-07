# Progress

Current phase: 5 — Editor and Export (complete — waiting at Phase 5 Gate / Milestone 1 before Phase 5B)

## Done
- Phase 0 (`c9ad431`), Phase 1 (`d605a7b`), Phase 2 (`6a511b2`), Phase 3 (`98b1cf3`), Phase 4 (`93dae7e`) complete & committed.
- Phase 5 Editor & Export complete & verified:
  - Approved wireframes created in `docs/wireframes/README.md`.
  - Bundled SIL OFL 1.1 Vietnamese fonts (`NotoSans.ttf`, `BeVietnamPro-Regular.ttf`, `BeVietnamPro-Bold.ttf`, `OFL.txt`) in `services/api/assets/fonts/` (D-014 closed).
  - SRT/ASS exporter (`app/providers/subtitles/exporter.py`) with display-dimension PlayRes, percentage-based sizing, overlap resolution, and separate `Dialogue` / `OnScreen` styles.
  - MP4/MKV export renderer (`app/providers/media/export_renderer.py`) + Celery worker (`workers/video_worker/video_worker/tasks/export.py`): `hard` (NVENC + `libx264` fallback) and `soft_mux`, `keep`/`cover_region`/`disable_embedded`, 30s preview render, temp file + `ffprobe` validation + atomic `os.replace`.
  - Editor API (`app/api/v1/entries.py`, `tracks.py`, `exports.py`): `If-Match` optimistic concurrency (`409 VERSION_CONFLICT`), soft-delete/restore for undo, `split`, `merge`, `bulk` shift/find-replace, live ASS preview endpoint, bundled font route, and `409 ORIENTATION_MISMATCH` guard.
  - Frontend Workspace (`/projects/[id]`) & Settings (`/settings`): proxy video player + live `JASSUB` ASS overlay, virtualized subtitle list, inline edit + autosave + Undo/Redo stack, style controls, Export modal with original-subtitle warnings, light/dark themes, vi/en i18n.
- All Phase 5 checks green:
  - API: `ruff check .` (0), `ruff format --check .` (0), `mypy app` (0 issues in 82 source files), `pytest -v` (34/34 passed, including live FFmpeg/ffprobe `verify-export-output` on landscape Unicode & rotated portrait fixtures).
  - Video Worker: `ruff check .` (0).
  - Web: `tsc --noEmit` (0), `eslint .` (0), `vitest run` (4/4 passed), `next build` (0).

## In progress
- (none — stopped at Phase 5 Gate / Milestone 1)

## Blockers
- Awaiting user approval of Phase 5 Gate Report (and commit) before starting Phase 5B (Publishing workflow: clips, presets, batch export, pre-publish gate).
- OPEN decision for Phase 5B: **D-017** (target social media platforms for presets).

## Next
- User Milestone 1 optional manual test using `docs/USER_ACCEPTANCE_TEST.md` (UAT-1.1 through UAT-5.4), OR proceed directly to Phase 5B after answering D-017.

## Benchmarks / measured values
- GPU: NVIDIA GeForce RTX 4050 Laptop GPU (`6141 MiB` total VRAM, Driver `616.92`, CUDA UMD `13.4`).
- ASR `faster-whisper 1.2.1` (`medium`, `int8_float16`, 120s synthetic audio): peak VRAM `1115 MiB`, transcribe `2.64s`, RTF `0.022`.
- ASR `faster-whisper 1.2.1` (`medium`, `float16`, 120s synthetic audio): peak VRAM `2075 MiB`, load `2.49s`, transcribe `29.69s`, RTF `0.2474`.
- OCR `paddlepaddle-gpu 3.3.1` + `paddleocr 3.7.0` (single 640×240 frame): peak VRAM `423 MiB`, inference `0.75s`.

## Session log
- 2026-11-30: Completed Step 0 (`4d53207`) and Phase 0 Spikes S1–S5 (`c9ad431`).
- 2026-12-05: Completed Phase 1 (`d605a7b`), Phase 2 (`6a511b2`), and Phase 3 (`98b1cf3`).
- 2026-12-07: Completed Phase 4 (`93dae7e`) and Phase 5 (Editor & Export: OFL fonts, SRT/ASS/MP4 hard & soft_mux + cover_region + preview, If-Match/split/merge/bulk/undo, JASSUB live workspace, 34/34 pytest + 4/4 vitest + next build passed).
