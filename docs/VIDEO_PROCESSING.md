# Long Video Processing and Export

## 1. Media analysis
Use ffprobe to inspect:
- duration, size, dimensions, frame rate, video/audio codecs,
- stream indexes, language tags, subtitle streams,
- variable frame rate where detectable.
Persist normalized metadata.

## 2. Long-video strategy
No single in-memory processing of a multi-hour video.
- Use file paths/streaming; avoid loading full media into RAM.
- Create a project-level media manifest.
- Split work into video segments (initial default 10–20 minutes).
- Audio ASR chunks may be shorter (initial default 30–60 seconds) with overlap (initial default 2–5 seconds), configurable.
- OCR uses an independent adaptive frame-sampling schedule.
- Convert all chunk-relative timestamps to absolute project timeline integer milliseconds.
- Deduplicate overlap results at boundaries while retaining provenance.

These values are starting defaults, not universal optimal values. Make them configurable and validate against real samples.

## 3. Checkpoints
Each processing segment stores:
- stage status,
- input hash,
- provider/model version,
- output artifact references,
- start/end time,
- retry count,
- last error.
A retry should skip completed stages if inputs/configuration are unchanged. If inputs or model configuration change, invalidate only affected downstream stages.

## 4. Progress
Report both:
- job-level progress,
- stage/segment-level progress.
Do not fake linear progress. Progress can be indeterminate during stages where exact work is unknown.
Persist job events in PostgreSQL; WebSocket can stream new events. Client reconnects and fetches durable status.

## 5. GPU and resource management
- Detect GPU and available memory.
- Configure one GPU-heavy worker by default for a 6GB-class laptop GPU.
- Use a semaphore/lock to avoid simultaneous model loads exhausting VRAM.
- Offer CPU fallback and clear settings.
- Do not hardcode the user's GPU model or VRAM in application logic.
- Record actual device/model configuration in logs.
- Release model resources after task/batch when appropriate.

## 6. Export
- SRT: simple text and timestamps.
- ASS: styling, positioning, and multiple event layers.
- MP4: FFmpeg render with original audio mapped from source by default.
- Use explicit track selection and ordering.
- Support `keep`, `cover_region`, `disable_embedded` original subtitle modes.
- `cover_region` is a user-configured rectangle/mask; it is not guaranteed OCR-based removal or AI inpainting.
- Build command arguments as arrays; never shell-interpolate user text or paths.
- Render to a temporary file, verify with ffprobe, then atomically rename.
- Never overwrite original media.
- Keep render log and effective settings.

## 7. Storage layout
Use a configurable data root outside the git repository:
```text
data/
  projects/<project-id>/
    source/
    media/
    audio/
    frames/
    asr/
    ocr/
    subtitles/
    exports/
    logs/
```
Store opaque storage keys in database, not absolute paths in public API responses. Add cleanup policies for temporary files; never automatically delete source or user-edited outputs.

## 8. v2 amendments
### Proxy, waveform, thumbnails
After analysis, generate a browser-playable proxy (H.264/AAC, reduced resolution, faststart), a waveform and sparse thumbnails as a `proxy` job. The editor plays the proxy; export and recognition always use the original.

### Preflight
Before long jobs estimate disk need (extracted audio, frames, proxy, temp render) and refuse with a clear message if free space is insufficient.

### Export additions
- `burn_mode`: `hard` (re-encode, burned in) or `soft_mux` (add subtitle track to MKV/MP4 without re-encoding video; faster for long videos).
- Optional hardware encoder (NVENC) when available, with CPU fallback; record the encoder used.
- Preview render: render a short range (default 30 s) with current style to check appearance before the full export.
- Preserve non-selected audio streams only if requested; default maps selected source audio.
- Handle rotation, HDR/10-bit and VFR metadata explicitly; warn when unsupported.
- Long render failure: keep logs and temp output for diagnosis; document that hard-sub export restarts from the beginning unless segmented rendering is implemented (then concat and verify).

### Windows FFmpeg paths
Provide one tested helper to escape paths and font directories inside `subtitles`/`ass` filter strings (colons, backslashes, quotes). Add fonts with Vietnamese diacritic coverage and pass `fontsdir`. Test with Unicode and spaced paths.

## 9. v3 amendments — orientation, clips, presets
### Orientation and display geometry
- Compute display width/height from stored width/height, rotation metadata and sample aspect ratio. Phone videos are often stored landscape with a rotation tag; treat them by their displayed orientation.
- ASS `PlayResX/PlayResY` must use display dimensions so portrait, landscape and square videos render subtitles correctly.
- Output keeps the display aspect ratio. Never auto-crop, pad or reframe. If a preset has a resolution cap, scale proportionally (even dimensions for the encoder).
- Preserve or correctly bake rotation so players show the same orientation as the source.

### Subtitle sizing
- Define font size as a fraction of display height and convert to ASS pixels at render time; margins likewise. This keeps appearance consistent across resolutions and orientations.

### Clip export
- Cut by time range with accurate seeking (re-encode; do not stream-copy when burning subtitles). Re-base subtitle times to clip start, include entries partially overlapping the range with trimmed times.
- Audio and video must stay in sync at clip boundaries; verify with ffprobe (durations within a small tolerance).
- Batch export runs sequentially under the GPU/CPU policy; one failed clip does not stop others.

### Presets
- Presets are data (`export_presets`), not code. Record source and verification date for platform-related numbers.
- Default "Source quality" preset: same resolution and frame rate, high-quality H.264/AAC (or user choice). A generic social-friendly preset is provided; platform-specific ones wait for D-017.

### Cover region
- Implement solid, blur and brand-strip fills per region with optional time range; render masks in the same filter graph before subtitles. Keep the Windows-safe filter-escaping helper.

## 10. v4 amendments — series processing and auto-split

### Series orchestration
- A series job fans out into per-episode jobs. Each episode has its own checkpoints; a failure in one episode does not stop others.
- Scheduling: episodes run in order; the next episode starts when resources allow; respect the single GPU-heavy worker policy. The user may reorder or pause.
- Disk preflight estimates need for the whole selected scope; cleanup policy runs per episode after approved clips are exported (never delete sources or edited data).

### Boundary signals for auto-split
Collect per episode (all in episode-local ms):
- Subtitle/utterance boundaries from ASR (and on-screen text events from OCR) with pause lengths.
- VAD silence intervals.
- Scene cuts (PySceneDetect or OpenCV-based detector; no longer optional for the split feature). Record detector name/version and thresholds.
- Optional: speaker-change hints if available (never required).

### Selection algorithm (deterministic, versioned)
1. Build candidate cut points (end of utterance followed by a pause, scene cuts, episode start/end). Exclude any point inside an utterance or a subtitle entry.
2. Score each candidate (longer pause and coinciding scene cut score higher; configurable weights).
3. Choose a sequence of cut points that keeps each clip within [min, max] and as close to the target as possible, maximizing total score (dynamic programming or equivalent). Episode start/end are hard boundaries.
4. Tail handling: if the last clip is shorter than min, merge it into the previous clip when that stays within max; otherwise keep it and flag `short_tail`.
5. If no valid cut exists within limits, emit the closest option and flag it (`out_of_range_duration` or `cuts_through_entry`); never hide violations.
6. Apply padding (configurable) without crossing episode bounds or overlapping the neighbor's content in a way that repeats dialogue; record final times.
7. Store the algorithm version, settings and per-cut rationale in `split_runs` and `clips.boundary_info`.

### Clip rendering with labels
- Part label and optional title card are rendered in the same ASS/filter graph as subtitles, sized relative to display height and kept inside the user's safe-zone guide.
- Clip exports stay resumable: a completed clip file with matching settings hash is skipped on retry.

### Manifest
Generated after batch export; contains file name, episode, part, start/end ms and timecode, duration, title, hashtags, rights status, review status, preset and style used.
