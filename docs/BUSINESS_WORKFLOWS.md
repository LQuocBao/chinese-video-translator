# Business Workflows

## 1. Project lifecycle
`draft → analyzing → ready_for_recognition → recognizing → ready_for_translation → translating → review → exporting → completed`

Failure/cancellation states are tracked at job and segment level. A project may return to `review` after edits and may create multiple exports.

## 2. Create project
1. User selects a local video.
2. Frontend requests project creation and uploads/registers the file using a safe upload flow.
3. Backend validates file, calculates hash, runs ffprobe, and stores metadata.
4. Backend detects embedded audio/subtitle streams.
5. User selects processing profile and starts recognition.

Business rules:
- Never mutate the source file.
- File hash plus size/path can be used to detect duplicate imports, but user may still create separate projects referencing the same source.
- Large files must use streamed/chunked upload or local file registration; do not load entire file into application memory.

## 3. Recognition workflow
Audio and OCR are separate branches:
- Audio branch: extract/normalize audio → segment/chunk → VAD (optional) → ASR → timestamp normalization → transcript persistence.
- OCR branch: select frames → detect text → recognize Chinese → track repeated text over frames → group observations into display intervals → OCR persistence.
- Embedded subtitle branch (optional): probe and extract selected subtitle stream → normalize timestamps → create an imported-subtitle source track.

Each branch has independent status and can be rerun without rerunning the other branch.

## 4. OCR frame selection
Provide profiles:
- `fast`: lower sampling rate for quick review.
- `balanced`: default adaptive sampling.
- `accurate`: higher sampling rate and more frame comparisons.

Provide ROI configuration:
- Full frame.
- Bottom subtitle band.
- User-defined rectangle.

OCR detections across adjacent frames are grouped when text and bounding boxes are sufficiently similar. Store observations and grouped display events separately if needed. Avoid emitting one subtitle per frame.

## 5. Fusion workflow
Fusion is a review/assistance stage, not destructive deduplication.
- Compare OCR and ASR segments by normalized text similarity and temporal overlap.
- Mark pairs as likely_duplicate, related, or unrelated.
- Preserve both source records.
- User may hide duplicate OCR display, but source data remains available.
- OCR-only text remains on the on-screen track.

## 6. Translation workflow
1. User selects one or more tracks and segments.
2. Translation service loads glossary, character dictionary, style, and bounded neighboring context.
3. Provider adapter translates a batch.
4. Validate response schema and segment IDs.
5. Persist translation version.
6. Preserve manual edits; never overwrite edited translations silently.
7. Failed batches can retry independently.

Translation style examples: natural conversational Vietnamese, literal, concise, or user-defined. Keep names and address terms consistent using glossary rules.

## 7. Review/editor workflow
- Selecting a subtitle seeks preview to segment start.
- Text edit updates a draft revision and autosaves.
- Timing edits must validate `start_time >= 0` and `end_time > start_time`.
- Split creates two segments with a sensible time boundary.
- Merge creates a new segment and retains audit/history where practical.
- Track visibility is a view/export preference, not deletion.
- Undo/redo applies to editor changes, not recognition history.

## 8. Original subtitle handling
At export, user chooses:
- `keep`: preserve original pixels; Vietnamese overlays may coexist with hardcoded Chinese.
- `cover_region`: cover configured region(s) with selected fill/blur/solid background, then render Vietnamese.
- `disable_embedded`: disable a selectable soft-subtitle stream if present.
Do not imply `cover_region` removes text outside the configured region. Do not implement generative inpainting as a guaranteed core feature.

## 9. Export workflow
1. Validate selected tracks and segments.
2. Generate normalized subtitle file (ASS preferred for styling; SRT for compatibility).
3. Build FFmpeg command from validated arguments, not arbitrary user command strings.
4. Render to temporary path.
5. Probe output and validate duration/audio/video streams.
6. Atomically move to final output path.
7. Persist export metadata and logs.

## 10. Error and recovery rules
- Retry transient network/provider failures with bounded exponential backoff.
- Do not retry invalid media or deterministic validation failures without user action.
- A failed segment must not invalidate completed segments.
- Persist stage inputs/outputs and model version.
- Cancel at safe boundaries; do not corrupt partial outputs.

## 11. v2 amendments
- Create project adds: select audio stream, generate proxy, disk preflight, optional import of an existing external subtitle file.
- Translation workflow adds: cost estimate and cloud privacy confirmation before the first cloud run; `name_convention` applied from characters; per-track style.
- Review workflow adds: quality flags; bulk shift/find-replace; conflict handling on concurrent edits (version mismatch shows a merge prompt, never overwrites).
- Export workflow adds: preview render; `hard` vs `soft_mux`; encoder choice; disk preflight.
- Undo/redo: client keeps an operation stack and replays inverse operations through the API; server history is the entry versions (D-008).

## 12. v3 amendments — publishing workflow
1. After review, the user defines clips (optional) and chooses a style preset and an export preset.
2. Run pre-publish validation; the user fixes or acknowledges flags.
3. Optional: cover original on-screen Chinese using regions.
4. Export hard-sub MP4 for each selected clip (batch). Output aspect ratio always equals the source.
5. Optional: generate Vietnamese title/description/hashtags and edit them.
6. The user posts manually; the app never uploads to platforms.
Rights status/note can be edited at any time and is shown on the export screen as a reminder.

## 13. v4 amendments — series to short clips workflow
1. Create a project of kind `single` or `series`; import one file or a folder of episodes; confirm episode order and labels.
2. Run analyze/proxy for all episodes; run ASR (and OCR if chosen) per episode in queue. Start reviewing episode 1 when ready.
3. Build the glossary/characters from episode 1 (optional suggestions), apply to the whole series.
4. Translate per episode; review.
5. Propose splits (per episode or all); adjust cut points; clips move to `needs_review`.
6. Review each clip's subtitles and flags; approve clips.
7. Validate, choose presets and part-label settings, batch export approved clips; get the manifest.
8. Optional: generate Vietnamese titles/hashtags per clip.
9. Post manually.
Project states are per episode where relevant; project status summarizes the least-advanced episode.
