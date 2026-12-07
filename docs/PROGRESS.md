# Progress

Current phase: 5B — Publishing workflow (complete — waiting at Phase 5B Gate before Phase 5C)

## Done
- Phase 0 (`c9ad431`), Phase 1 (`d605a7b`), Phase 2 (`6a511b2`), Phase 3 (`98b1cf3`), Phase 4 (`93dae7e`), Phase 5 (`5ebeaeb`) complete & committed.
- Phase 5B Publishing Workflow complete & verified:
  - **D-017 closed**: Verified official specs (`2026-12-07`) for **TikTok, YouTube Shorts, Facebook Reels, Telegram, X (Twitter)**; seeded 7 read-only `export_presets` (`scope="builtin"` with `source_note` & `verified_on`) and 4 `style_presets` via `app/services/preset_seeder.py`, plus user preset CRUD (`app/api/v1/presets.py`).
  - **Clips API & Boundary Protection** (`app/services/clips.py`, `app/api/v1/clips.py`): Create/list/update/delete clips, `review_status` (`proposed`/`approved`/`rejected`), enforces `CLIP_CUTS_SUBTITLE` or optional `auto_snap_subtitles`.
  - **Pre-Publish Validation Gate & Batch Export** (`app/services/export.py`, `app/api/v1/exports.py`): `POST /exports/validate` (`CLIP_NOT_APPROVED`, `ORIENTATION_MISMATCH`, `PRESET_DURATION_EXCEEDED`, `MISSING_TRANSLATION`, `QA_FLAG_WARNING`), `POST /exports/batch` requiring `validation_ack`, `GET /export-batches/{batch_id}`, and `rebase_entries_for_clip` trimming/rebasing to 0-based clip timelines.
  - **Geometry, Orientation-Aware Sizing & Cover Region** (`app/providers/subtitles/exporter.py`, `app/providers/media/export_renderer.py`, `app/providers/media/ffprobe.py`): `min(play_x, play_y)` orientation-aware sizing, proportional scaling preserving exact source aspect ratio (D-016), `boxblur` (`filter_complex`) / `solid` / `brand_strip` masks with `between(t,s,e)` time ranges, and post-render A/V sync (`<= 150ms`) + geometry validation.
  - **Post Metadata & Rights** (`app/services/post_metadata.py`, `app/api/v1/post_metadata.py`): CRUD + Vietnamese suggestion (`suggest`) + Project `rights_status`/`rights_note`.
  - **Web UI** (`ClipsAndPublishPanel.tsx`, `ExportModal.tsx`, `VideoPreviewPlayer.tsx`): In/Out marks, clip review, Safe-Zone overlay, Cover Region editor, Platform/Style preset selectors, Validation Gate + Batch Export tracker, Post Metadata & Rights panel.
  - **Checks**: API `ruff` (0), `mypy` (0 issues in 90 files), `pytest` (**38/38 passed** including `landscape`, `portrait`, `square`, `rotated_portrait`, and `non_square_sar` FFmpeg/ffprobe tests); Web `tsc` (0), `eslint` (0), `vitest` (4/4), `next build` (0).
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
- (none — stopped at Phase 5B Gate)

## Blockers
- Awaiting user approval of Phase 5B Gate Report before starting Phase 5C (Series, episode ordering, auto-split suggestions, and consistency).
- OPEN decisions for Phase 5C: **D-020** (auto-split threshold/strategy) and **D-023** (series glossary/TM sharing).

## Next
- Start Phase 5C after user go-ahead.

## Benchmarks / measured values
- GPU: NVIDIA GeForce RTX 4050 Laptop GPU (`6141 MiB` total VRAM, Driver `616.92`, CUDA UMD `13.4`).
- ASR `faster-whisper 1.2.1` (`medium`, `int8_float16`, 120s synthetic audio): peak VRAM `1115 MiB`, transcribe `2.64s`, RTF `0.022`.
- ASR `faster-whisper 1.2.1` (`medium`, `float16`, 120s synthetic audio): peak VRAM `2075 MiB`, load `2.49s`, transcribe `29.69s`, RTF `0.2474`.
- OCR `paddlepaddle-gpu 3.3.1` + `paddleocr 3.7.0` (single 640×240 frame): peak VRAM `423 MiB`, inference `0.75s`.

## Session log
- 2026-11-30: Completed Step 0 (`4d53207`) and Phase 0 Spikes S1–S5 (`c9ad431`).
- 2026-12-05: Completed Phase 1 (`d605a7b`), Phase 2 (`6a511b2`), and Phase 3 (`98b1cf3`).
- 2026-12-07: Completed Phase 4 (`93dae7e`) and Phase 5 (`5ebeaeb`).
- 2026-12-07: Completed Phase 5B (Publishing workflow: D-017 5 platforms + builtin presets, clips API, validation gate & batch export, blur/solid/brand_strip cover regions, orientation/SAR/A-V sync verification, post metadata & rights UI; 38/38 pytest + 4/4 vitest + next build passed).
