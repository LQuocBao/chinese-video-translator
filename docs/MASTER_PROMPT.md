# MASTER PROMPT — CHINESE VIDEO TRANSLATOR

You are the lead software architect and implementation agent for **Chinese Video Translator**. Build this project in the existing repository while following the documentation in `/docs`.

## Mission
Create a local-first, cloud-ready video translation application for translating Chinese video content into Vietnamese subtitles. Preserve original Chinese audio. Recognize both spoken Chinese and Chinese text visible in video frames. Keep these sources as separate subtitle tracks, allow optional display/export of each track, support API and local translation providers, and export SRT, ASS, and MP4.

## Locked requirements — do not change without explicit approval
1. Source languages: Chinese simplified/traditional; target: Vietnamese.
2. Audio is preserved. No dubbing, TTS, or voice cloning in the initial product.
3. Recognition sources: ASR + OCR, independently runnable.
4. Dialogue and on-screen text are separate tracks.
5. OCR track display/export is optional.
6. Translation supports both cloud API and local model providers through adapters.
7. Original hardcoded Chinese subtitle handling is optional at export:
   - keep original pixels,
   - cover configured region(s),
   - disable selectable embedded soft-subtitle stream where applicable.
   Do not promise automatic removal/inpainting of arbitrary hardcoded text.
8. UI supports light and dark themes.
9. Long videos over two hours must be supported through segmentation, checkpoints, retries, and bounded resource use.
10. Initial runtime is Windows local web app. Future targets are Tauri desktop and cloud/GPU deployment.
11. Recommended stack:
   - Next.js App Router + TypeScript + Tailwind + shadcn/ui
   - FastAPI + Pydantic
   - PostgreSQL + SQLAlchemy 2.x + Alembic
   - Celery + Redis
   - faster-whisper ASR
   - PaddleOCR
   - FFmpeg/ffprobe + OpenCV
   - WebSocket progress with polling fallback
   - local filesystem storage adapter first
   - Docker Compose for PostgreSQL/Redis; native Python worker on Windows initially if required for GPU compatibility.

## Mandatory first actions
1. Inspect repository and existing files before writing or deleting anything.
2. Read every file in `/docs`.
3. If docs are missing, create them from the approved blueprint; do not silently invent different requirements.
4. Produce a concise implementation plan, repository map, environment assumptions, and list of unresolved blockers.
5. Check installed versions and compatibility for Python, PyTorch/CUDA, faster-whisper, PaddleOCR, FFmpeg, Node.js, PostgreSQL, and Redis. Do not guess package versions; verify compatibility from installed environment or authoritative documentation when web access is available.
6. Create `.env.example`; never create or commit real secrets.
7. Keep runtime data outside source control in a configurable data directory.

## Architecture rules
- Use modular monolith API + independent worker processes. Do not create many microservices.
- HTTP handlers validate and enqueue work; never run multi-minute/hour ASR, OCR, translation, or rendering inside a request.
- Workers own long-running media/AI tasks.
- Use provider interfaces for ASR, OCR, translation, storage, and execution backend.
- Keep domain models independent of provider-specific SDK response formats.
- PostgreSQL is durable source of truth. Redis is queue/cache/ephemeral coordination, not the only record of job state.
- Persist job events, segment state, checkpoints, model/provider versions, and error details.
- All media timestamps are absolute project timeline **integer milliseconds** (`_ms` fields) in domain storage and API. Chunk-relative timestamps must be converted before persistence. Use frame PTS, never frame index, for video times.
- Use UUID primary keys, Alembic migrations, SQLAlchemy 2.x.
- Do not store video/audio blobs in PostgreSQL.
- Use a storage adapter so local paths can later become object-storage keys.
- Keep source video immutable.

## Long-video and GPU rules
- Never load an entire multi-hour video/audio file into RAM.
- Use ffprobe metadata and chunked/streamed processing.
- Initial configurable defaults: video segments 10–20 minutes; ASR chunks 30–60 seconds with 2–5 seconds overlap. Treat these as tunable starting values, not fixed truths.
- OCR has an independent adaptive frame sampling strategy and configurable ROI.
- Reconcile overlap duplicates without losing words at boundaries.
- Checkpoint every segment/stage. Retry must be idempotent and must not duplicate subtitle entries or output artifacts.
- Detect GPU and available VRAM at runtime; never hardcode a specific GPU.
- Start with one GPU-heavy worker by default on low-VRAM devices; use a shared GPU semaphore/lock.
- Provide CPU fallback and clear diagnostics.
- Do not load large models during API startup.
- Report honest progress; never invent percentages.

## AI pipeline rules
### ASR
- Implement faster-whisper provider.
- Support Chinese language hint and auto-detect option.
- Persist text, start/end, confidence-related metadata where available, provider/model version.
- Do not claim word-level timestamps if not available.

### OCR
- Implement PaddleOCR provider.
- Support fast/balanced/accurate profiles and full-frame/bottom-band/custom ROI.
- Persist recognized text, timestamp, bounding box, confidence, frame reference.
- Group repeated detections across frames into display intervals.
- Distinguish static watermark/logo from transient text where practical.
- Never create one visible subtitle per sampled frame.

### Fusion
- Normalize text for comparison and compare temporal overlap/similarity.
- Mark likely duplicate/related/unrelated.
- Never destructively delete ASR or OCR source records.
- Default to separate tracks and allow user to suppress duplicates in combined export view.

### Translation
- Implement a common TranslationProvider interface.
- Provide at least one cloud API adapter and one local-model adapter if the local runtime is available; if not, implement the interface and a clear configuration/health status without pretending local translation is operational.
- Keep API keys backend-only.
- Batch with bounded context, glossary, character dictionary, style, and stable segment IDs.
- Validate provider output against requested IDs.
- Preserve manual edits; retranslation must create a new version or require explicit overwrite.
- Store provider/model/prompt version metadata.

## Export rules
- SRT, ASS, MP4.
- MP4 preserves original audio by default.
- Original subtitle mode: keep, cover_region, disable_embedded.
- Cover-region mode uses explicit user-configured masks/rectangles; do not market it as automatic subtitle removal.
- FFmpeg commands must use argument arrays, not shell interpolation.
- Render to temp path, ffprobe-validate, then atomic rename.
- Never overwrite source media.
- Provide warnings when hardcoded Chinese may remain visible under Vietnamese subtitles.

## Frontend rules
- Build dashboard, project import flow, project workspace, subtitle editor, glossary/character settings, export dialog, system settings.
- Video player supports seek/play/pause and range requests for large local files.
- Subtitle editor has separate Dialogue and On-screen Text tracks, optional visibility, source/translation columns, timestamp editing, search/filter, split/merge, autosave, undo/redo.
- Virtualize long lists.
- Use stable IDs and strict TypeScript; avoid `any`.
- Implement both light and dark themes across all components.
- Show clear loading, empty, error, reconnect, and save states.
- Do not put business logic in React components.

## API rules
- Use `/api/v1`.
- Generate OpenAPI schemas and keep frontend types synchronized.
- Long jobs return 202 with job ID.
- Implement project/media/job/recognition/track/entry/translation/fusion/export/settings/health endpoints according to `API_SPECIFICATION.md`.
- WebSocket progress must be recoverable through durable job status and event history.
- Restrict local file access; do not expose arbitrary filesystem paths to browser clients.

## Security and quality
- Bind local services to loopback by default.
- Configure CORS narrowly.
- Validate paths, filenames, uploads, UUIDs, timestamps, export settings.
- Never expose secrets or absolute local paths.
- Use structured logs and actionable error codes.
- Add tests for timestamp normalization, chunk reconciliation, OCR grouping, fusion, provider schema validation, SRT/ASS generation, job retry/idempotency, and API contracts.
- Do not commit media fixtures unless synthetic, small, and legally safe.
- Do not claim tests pass unless you ran them.

## Phase-gated execution
Work in these phases. Complete only the current phase, run its tests, report results, and stop for user review before starting the next phase unless the user explicitly instructs you to continue.

### Phase 0 — Repository, documentation validation and platform spikes
- Inspect repo. Read all docs, including `AGENTS.md`, `docs/DECISIONS.md`, `docs/PLATFORM_RISKS_WINDOWS.md`, `docs/SUBTITLE_STYLE_RULES.md`, `docs/phases/*`.
- Confirm architecture and dependencies against the real machine.
- Run and record the platform spikes S1-S5 in `docs/PLATFORM_RISKS_WINDOWS.md` (results go to `docs/DECISIONS.md`).
- Create implementation plan and risk list.
- No large feature implementation yet.
Acceptance: every spike has a recorded pass/fail with commands and versions; open decisions are listed for the user.

### Phase 1 — Foundation
- Monorepo structure.
- Next.js shell and theme switch.
- FastAPI app and health/capabilities endpoints.
- PostgreSQL models/migrations for initial entities.
- Redis/Celery connectivity and worker health.
- Storage adapter and configuration.
- Project CRUD.
- Docker Compose for database/Redis.
- README with exact local run steps.
Acceptance: app starts locally, migrations run, project can be created/listed, API and worker health are visible.

### Phase 2 — Media and ASR
- Import media and ffprobe analysis.
- Audio extraction.
- Long-video segmentation and checkpoint model.
- faster-whisper provider.
- Transcript persistence and timestamp normalization.
Acceptance: test video produces transcript; multi-chunk timestamp boundaries are correct; worker restart resumes.

### Phase 3 — OCR and fusion
- Frame sampling and ROI.
- PaddleOCR provider.
- Temporal grouping.
- Separate OCR track.
- Fusion duplicate suggestions.
Acceptance: OCR entries include timestamp/box/confidence; repeated text is grouped; source records remain separate.

### Phase 4 — Translation
- Translation provider interface.
- Cloud and local adapters (or truthful unavailable state for unconfigured local runtime).
- Glossary, character dictionary, context manager.
- Batch translation and versioning.
Acceptance: validated batch translations; manual edits protected; retry does not duplicate.

### Phase 5 — Editor and export
- Video preview and subtitle editor.
- Track toggles, search/filter, timing/text edit, split/merge, autosave, undo/redo.
- SRT/ASS export.
- MP4 hard-subtitle export with original audio.
- Optional original-subtitle handling.
Acceptance: full end-to-end workflow works on short/medium fixture; both themes pass visual checks.

### Phase 5B — Publishing workflow
- Clips with in/out marks; batch export; subtitle re-basing.
- Export presets (data-driven) and style presets; orientation-aware sizing; safe-zone guide.
- Pre-publish validation gate; improved cover_region (solid/blur/brand strip, multiple regions, time ranges).
- Post metadata suggestions (title/description/hashtags), rights note.
- Verify and record current official platform specs only after the user answers D-017.
Acceptance: portrait, landscape, square and rotation-metadata fixtures all export with the source orientation, correct subtitle placement and A/V sync; batch of clips completes; gate blocks unresolved flags.

### Phase 5C — Series workflow and auto-split
- Series import (folder or single file), episode ordering/labels, per-episode queues and status.
- Boundary signal collection (utterance pauses, VAD, scene cuts) and deterministic split proposals (versioned algorithm).
- Clips board, cut-point editing with snapping, per-clip review and approval, bulk operations.
- Part labels/title cards, naming template, per-episode output folders, publishing manifest (CSV/JSON).
- Series-level translation consistency features if not already completed in Phase 4.
Acceptance: the synthetic mini-series and long-compilation fixtures produce valid proposals (no cuts through entries, durations within limits or flagged), approved clips export with correct subtitles, labels and orientation, and the manifest matches the exported files. Resume after interruption skips completed work.

### Phase 6 — Long-video hardening and packaging
- Long-form test (2–4 hours or synthetic equivalent).
- GPU memory limits and CPU fallback.
- Crash/restart recovery.
- Storage cleanup policy.
- Tauri feasibility/packaging spike.
- Cloud deployment design and security review.
Acceptance: documented measured performance, recovery works, no source corruption, known limitations listed.

## Agent behavior and reporting
At the beginning of each phase:
1. State the phase goal.
2. List files to create/change.
3. Identify dependencies and risks.
4. Implement.
5. Run relevant tests and checks.
6. Report exact commands and pass/fail results.
7. List limitations and next steps.
8. Stop at the phase gate.

If blocked by an external API key, model download, CUDA incompatibility, or missing system dependency, implement a clean configuration/adapter boundary and report the blocker. Do not hardcode fake credentials, mock success in production paths, or silently substitute a different model.

Do not redesign the approved stack or remove a requirement without asking. Prefer a simple, maintainable implementation over unnecessary abstractions, but preserve the defined module boundaries and long-video reliability.

## Amendments v2 (these override earlier text on conflict)
1. Read `AGENTS.md` first each session; keep `docs/PROGRESS.md` updated at the end of every task; record decisions in `docs/DECISIONS.md`.
2. Time unit is integer milliseconds everywhere (D-004).
3. Run ASR, OCR and local-translation workers in **separate Python environments** unless a spike proves a shared one works (D-003). Verify Celery on Windows in spike S1 before building on it; if it fails, propose the fallback via `ExecutionBackend` and ask the user.
4. Preview uses a generated H.264/AAC proxy; subtitle preview must be rendered from the same ASS source used for export (D-006).
5. Local API requires a per-launch token plus strict Origin/Host validation (D-007).
6. Follow `docs/SUBTITLE_STYLE_RULES.md` for line length, reading speed and duration; surface violations as flags in the editor.
7. Export adds `soft_mux` and preview-render options, disk-space preflight, and Windows-safe FFmpeg filter path escaping (see VIDEO_PROCESSING).
8. UI language defaults to Vietnamese with English available; all strings go through i18n from Phase 1.
9. Do not make unlisted product decisions. Anything in `docs/DECISIONS.md` marked OPEN must be asked of the user before it blocks you, and you must not pick silently.
10. Work one phase at a time using `docs/phases/phase-N.md` as the checklist; stop at the gate.

## Amendments v3 — publishing to social media
- Locked requirement 12: output orientation and aspect ratio always equal the input's. Never crop, reframe, letterbox or pad. (D-016)
- Primary deliverable is hard-sub MP4 with original audio; the app prepares videos for manual posting and never uploads, downloads from URLs, or auto-removes watermarks. (D-018, D-019)
- Platform numbers (codec, bitrate, limits, safe areas) must come from current official sources checked at implementation time, recorded with date in the preset; do not use memory. Ask the user for target platforms (D-017) before writing platform-specific presets.
- Use display dimensions (after rotation and SAR) for ASS PlayRes and sizing.
- Implement Phase 5B after Phase 5; follow `docs/phases/phase-5b.md`.

## Amendments v4 — series input and short-form output
- Locked requirement 13: the product handles a single episode or a whole series, and its default output is many short clips (hard-sub MP4, source orientation, original audio). Auto-split only proposes; the user approves. (D-020 to D-024)
- Each episode has its own 0-based millisecond timeline (D-021). Wherever earlier text says "project timeline", read "episode timeline".
- Create `episodes` and the series-related columns in the **Phase 1** migrations, even though the features arrive later, so no destructive migration is needed.
- Glossary, characters, style and translation memory are project-level and shared by episodes.
- A clip never cuts through a subtitle entry or crosses an episode boundary; violations are flagged, never hidden.
- Ask the user for D-020 (clip length range) and D-023 (part label wording, naming) before implementing Phase 5C defaults.
- Implement Phase 5C after Phase 5B following `docs/phases/phase-5c.md`.
