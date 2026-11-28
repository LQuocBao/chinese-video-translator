# Product Requirements Document (PRD)

## 1. Product overview
Chinese Video Translator is a video-subtitling and publishing-preparation application: the user prepares Vietnamese-subtitled videos to post on social media platforms. A user imports a Chinese video, the system analyzes audio and visual text, translates recognized Chinese into Vietnamese, allows manual review/editing, and exports subtitle files or a rendered video.

The product is subtitle-first. Original Chinese audio is preserved. Voice cloning, dubbing, TTS, public multi-tenant SaaS, payments, and social features are out of scope for the initial release.

## 2. Users and primary use case
Primary user: one Windows desktop user who translates Chinese videos into Vietnamese-subtitled videos for posting on social media (and for personal viewing), and who reviews/edits AI output before publishing.

Primary journey:
1. Create project and select source video.
2. Inspect media metadata and available embedded subtitle streams.
3. Choose recognition settings: audio, OCR, or both (default both).
4. Run analysis and recognition jobs.
5. Review separate Dialogue and On-screen Text tracks.
6. Translate selected/all recognized segments to Vietnamese.
7. Edit subtitle text and timing.
8. Choose original hard-subtitle handling and track visibility.
9. Preview and export SRT, ASS, or MP4.

## 3. Functional requirements

### Projects and media
- Create, rename, archive, delete projects.
- Import video from local disk; support common formats accepted by installed FFmpeg.
- Store source file path, size, hash, duration, dimensions, frame rate, codecs, audio streams, and subtitle streams.
- Never store large video blobs in PostgreSQL.
- Validate readable media and report unsupported/corrupt files clearly.
- Preserve source media; processing is non-destructive.

### Recognition
- ASR recognizes Chinese speech and returns text segments with start/end timestamps.
- OCR detects Chinese text visible in video frames and stores text, timestamps, bounding boxes, confidence, and frame references.
- Embedded subtitle streams may be extracted and offered as an additional source when available.
- ASR and OCR run independently and may be scheduled separately.
- Recognition source and model/version must be recorded.
- Low-confidence results must be reviewable; confidence is a signal, not a guarantee.

### Fusion and tracks
- Maintain at least two independent tracks: `dialogue` and `on_screen_text`.
- Do not automatically merge OCR text into dialogue.
- Detect likely duplicates between OCR and ASR for review or optional suppression; preserve source records.
- User can enable/disable tracks for preview and export.
- User can choose OCR sampling profile and OCR region of interest.

### Translation
- Translate Chinese to natural Vietnamese using configurable provider.
- Support cloud API and local model providers behind a common interface.
- Translation requests must be batched with bounded context, preserve segment ordering, and return one translation per source segment.
- Support glossary, character names, pronouns/address rules, translation style, and context notes.
- Preserve original recognized text; translated text is a separate field/version.
- Allow retranslation without destroying manually edited text; ask for explicit overwrite or create a new translation version.
- Track provider/model/prompt version and timestamps for reproducibility.

### Subtitle editor
- Video preview with seek, play/pause, playback speed, and current time.
- Subtitle list with source text, Vietnamese translation, track, start/end times, status, and confidence.
- Edit text and timestamps; add, delete, split, merge, search, and filter segments.
- Clicking a segment seeks the video to its start time.
- Autosave with visible save state; undo/redo for editor operations.
- Track visibility toggles for dialogue and OCR.
- Subtitle styling controls: font, size, color, outline, background, alignment, vertical position, margins.
- Support Vietnamese Unicode fonts and correct rendering.

### Original Chinese subtitle handling
- Default behavior is non-destructive and does not alter the original video.
- Export options:
  1. Keep original pixels and overlay Vietnamese (may result in both Chinese and Vietnamese being visible).
  2. Cover a user-defined region with a configurable mask/background before adding Vietnamese.
  3. Use a manually configured crop/region/overlay strategy where feasible.
- Do not promise automatic removal of arbitrary hardcoded text. Inpainting is a future/experimental feature and must be labeled as such.
- If a selectable embedded subtitle stream exists, allow disabling that stream in output where container/codec workflow supports it.

### Export
- Export SRT and ASS for selected tracks or a merged view.
- Export MP4 with hard subtitles; preserve original audio by default.
- Provide output quality/preset settings and progress.
- Use temporary output then atomic rename on successful completion.
- Never overwrite the source video.
- Keep export logs and errors.
- Validate output by probing it after render.

### Jobs and resilience
- Long tasks run in workers, never inside HTTP request lifecycle.
- Job states: queued, running, waiting_for_review, completed, failed, cancelling, cancelled.
- Segment-level checkpoints and retry.
- Idempotent task execution; retry must not duplicate records or output files.
- Persist progress and last completed stage.
- Cancel jobs safely at chunk boundaries where possible.
- Surface actionable error messages and logs.

### Platform
- Initial local web app on Windows.
- Frontend and API communicate over documented API contracts.
- AI workers can run natively on Windows initially for GPU compatibility.
- Docker Compose may run PostgreSQL and Redis.
- Future Tauri wrapper and cloud deployment must not require rewriting business logic.

## 4. Non-functional requirements
- Reliability: resume long jobs after application/process restart.
- Data integrity: preserve source files and original recognition output.
- Performance: bounded memory and GPU usage; streaming/chunked file processing.
- Observability: structured logs, job events, error codes, timing metrics.
- Security: local app binds to localhost by default; validate paths and uploads; do not expose arbitrary filesystem access through API.
- Maintainability: modular boundaries and provider interfaces.
- Accessibility: keyboard-accessible editor controls and readable theme contrast.
- Internationalization readiness: Chinese and Vietnamese text handled as UTF-8 throughout.

## 5. Out of scope for initial release
- Dubbing or voice cloning.
- Automatic perfect removal of hardcoded subtitles.
- Multi-user billing or public SaaS.
- Mobile app.
- Automatic translation of every incidental sign/logo without user control.
- Fully automatic speaker identity recognition as a release blocker.

## 6. MVP acceptance criteria
- User can import a supported video and create a project.
- Media metadata is recorded.
- ASR can process a test video and persist timestamped Chinese segments.
- OCR can process selected frames and persist timestamped Chinese text with boxes.
- Dialogue and OCR tracks remain separate.
- Translation adapter can translate a batch using a configured provider or report that provider is not configured.
- User can edit translations and timestamps.
- SRT/ASS export works.
- MP4 hard-subtitle export preserves original audio.
- A multi-segment test can resume after a worker restart without reprocessing completed segments.
- Light and dark themes both work.

## 7. v2 amendments
### Added functional requirements
- Import external subtitle files (SRT/ASS/VTT) as a source track, with encoding detection.
- Select the audio stream when several exist.
- Browser-playable proxy for preview; waveform and thumbnails in the timeline.
- Subtitle quality rules and flags (see `SUBTITLE_STYLE_RULES.md`).
- Export: soft-mux option, preview render, optional hardware encoder, disk preflight.
- Name convention (Han-Viet / pinyin / keep original) in characters and glossary.
- Model manager with offline mode.
- UI language Vietnamese (default) and English.
- Bulk edit: shift timing, find/replace, bulk status.

### Added non-functional requirements
Measured targets (initial hypotheses, to be set after Phase 2 and 6 benchmarks and recorded in `docs/PROGRESS.md`): ASR real-time factor on the detected GPU; peak RAM during a 2-hour file; editor scrolling stays responsive with 5,000+ entries; export time reported per hour of video.

### Explicit out of scope
- Downloading videos from URLs or platforms.
- Cantonese or other dialect guarantees.
- Distribution of copyrighted content; the user is responsible for the rights to videos they process.

### Privacy
Local processing by default. Any cloud provider use is opt-in with a visible notice that text is sent to a third party.

## 8. v3 amendments — publishing to social media

### Locked rule: preserve source orientation and framing
- Output orientation and aspect ratio always equal the input's (landscape in -> landscape out; portrait in -> portrait out; square in -> square out). The product never crops, reframes, letterboxes or pads to fit a platform.
- Output resolution defaults to the source resolution. Scaling happens only if the user chooses a preset with a resolution cap, and never changes the aspect ratio.

### Purpose and output
- Primary deliverable: MP4 with burned-in (hard) Vietnamese subtitles, original audio preserved. Soft-mux and SRT/ASS remain secondary.
- Platform presets are about codec, bitrate, resolution cap, frame rate, duration and file-size limits, plus subtitle margins; they are user-editable configuration, not hardcoded. The agent must check current official platform specifications before writing preset defaults and record the source and date; it must not rely on memory for numbers.
- Target platforms are OPEN (D-017). Until chosen, ship one generic "Source quality" preset and a generic "Social-friendly H.264/AAC" preset.

### Clips and batch export
- Define clips (named time ranges) on the project timeline with in/out marks.
- Export one clip, several clips or the whole video; batch export queues one job per clip.
- Subtitle times in a clip export are re-based to clip start.

### Subtitle placement and style
- Subtitle font size and margins scale with the display height so look is consistent across resolutions.
- Default bottom margin is orientation-aware (portrait needs more bottom space for platform UI). A toggleable "safe-zone guide" overlay in preview lets the user check placement; its geometry is user-adjustable and not claimed to match any specific app.
- Saved style presets (font, size, color, outline, background, position) reusable across projects.

### Original on-screen Chinese text
- `cover_region` supports solid, blur and brand-strip fills with multiple regions and optional time ranges. Automatic text removal/inpainting remains out of scope.

### Pre-publish review gate
- Export for publishing runs a validation: unresolved QA flags (see SUBTITLE_STYLE_RULES), untranslated entries, empty translations, overlaps. The user must resolve or explicitly acknowledge each category before the final export.

### Post metadata (optional)
- Per clip/project and per platform: title, description, hashtags in Vietnamese, with AI suggestion that the user edits. Never auto-posted; the app does not publish to platforms.

### Rights note
- Each project has a rights status (`own`, `licensed`, `other`, `unspecified`) and a free-text source/rights note. This is a record for the user, not a legal determination. The app does not download videos from URLs or platforms and does not remove watermarks automatically.

### Not in scope
- Auto-posting/upload to platforms; reframing/cropping; dubbing; automatic watermark removal.

## 9. v4 amendments — series input and short-form output

### Core use case (supersedes earlier single-video assumption)
- Input is either one episode (one video file) or a **whole series** (many episode files, or one long compilation file).
- The main output is **many short clips** (short-form "parts"), each a hard-sub MP4 with original audio and the source orientation (D-016). Exporting an entire episode as one file remains possible but is not the default.

### Series project model
- A project has one or more **episodes**. Each episode links one source video and has its own timeline starting at 0 (D-021). Earlier mentions of "project timeline" mean the episode timeline.
- Glossary, characters, style and translation memory are shared by all episodes of the project (consistent names and address terms across the series).
- Import: register a folder of episode files or a single file; sort episodes by natural order (numbers in names) with manual reorder and relabeling.
- Processing is per episode and queued; the user can start reviewing episode 1 while later episodes process.

### Auto-split into short clips (assistive, never final)
- The app proposes cut points for each episode; the user reviews, adjusts and approves. Nothing is exported from an unapproved proposal.
- User settings: minimum, target and maximum clip duration (values OPEN, D-020), padding, tail handling, prefer-scene-cut vs prefer-pause.
- Rules: never cut inside a subtitle entry or sentence; prefer natural boundaries (long pause, scene change, end of utterance, speaker change); respect hard boundaries at episode start/end; flag any clip that cannot satisfy the limits instead of silently violating them.
- Deterministic: the same input and settings give the same proposals.
- Clips stay inside one episode in this release (no cross-episode merging).

### Part labeling and naming
- Optional burned-in part label (for example "Phần 3/12"), with configurable template (D-023), position and style; optional short title card.
- File naming template (series, episode, part, title) and per-episode output folders.
- A **publishing manifest** (CSV and JSON) lists every clip: file name, episode, part, start/end, duration, Vietnamese title, hashtags, rights status, approval status. It is meant to slot directly into the user's posting workflow.

### Review at scale
- Review is organized by clip: each clip has a review status (`proposed`, `needs_review`, `approved`, `exported`) and a flag count. Flagged entries can be filtered first.
- Only approved clips can be exported for publishing (extends the pre-publish gate).
- Cloud translation cost is estimated for the whole series before running; the user can translate episode by episode.

### Non-functional additions
- Series scale: a series can total tens of hours. Disk preflight, queueing, progress and cleanup must be per episode and for the whole project. Batch export is resumable; completed clips are never re-rendered on retry.
