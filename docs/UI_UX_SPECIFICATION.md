# UI/UX Specification

## 1. Visual direction
A professional desktop-oriented video tool. Dark theme is the default recommendation for editing, but both light and dark themes are required. Persist theme preference locally/user settings. Use accessible contrast and avoid relying on color alone for status.

## 2. Main navigation
- Dashboard
- Projects
- Translation glossary
- Settings
- About / system diagnostics

## 3. Dashboard
Show:
- Create project action.
- Recent projects.
- Processing jobs and status.
- Recent exports.
- System capability summary (GPU/CPU, FFmpeg, configured providers).
Do not expose sensitive API keys.

## 4. New project flow
Steps:
1. Select/import video.
2. Show metadata and detected subtitle/audio streams.
3. Choose recognition: audio, OCR, both (default both).
4. Configure OCR profile/ROI.
5. Confirm project and start.

## 5. Project workspace
Suggested layout:
- Header: project name, save state, job state, export action.
- Main preview: video player.
- Side/bottom panel: subtitle editor.
- Timeline: time ruler and track lanes.
- Track controls: Dialogue, On-screen Text, Embedded Source; visibility toggles.
- Search/filter: source text, translated text, status, track.
The layout must adapt to common laptop resolutions and remain usable without horizontal overflow.

## 6. Subtitle editor interactions
- Select row → seek video to start time.
- Double click text → inline edit or focused editor.
- Keyboard shortcuts: play/pause, previous/next subtitle, save, undo/redo; provide discoverable shortcut help.
- Timing fields validate start/end.
- Split/merge operations require clear boundaries and preserve history.
- Autosave shows saving/saved/error state.
- Virtualize long subtitle lists for multi-hour videos.
- Pagination or windowing must not break time ordering.
- Use stable IDs, not array indexes, for editing.

## 7. Translation review
- Show Chinese source and Vietnamese output side-by-side.
- Display source type and confidence.
- Highlight untranslated, low-confidence, and manually edited entries.
- Allow selected-row retranslation.
- Never silently overwrite manual edits.

## 8. OCR controls
- Toggle OCR track visibility.
- Toggle OCR track inclusion in export.
- Show OCR bounding box overlay in preview when enabled.
- Allow region-of-interest editing.
- Group repeated detections; do not show frame-by-frame duplicates in normal editor view.

## 9. Export dialog
- Format: SRT, ASS, MP4.
- Track selection.
- Original hard-subtitle mode: keep, cover configured region, disable embedded soft-subtitle stream.
- Subtitle style: font, size, color, outline, background, alignment, margins.
- Output directory/name and quality preset.
- Show warning when `keep` may display both hardcoded Chinese and Vietnamese.
- Show warning that `cover_region` only covers configured regions and is not automatic text removal.

## 10. Themes
- Light and dark themes across all screens.
- Store preference and honor system preference on first run if user has not chosen.
- Test editor, timeline, dialogs, tables, and video overlays in both themes.

## 11. v2 amendments
- UI language: Vietnamese default, English available; all strings via i18n resources from Phase 1.
- Preview plays the proxy; subtitle overlay is rendered from the same ASS data as export (JASSUB or an equivalent verified to match libass output). Style edits update the preview live.
- Editor shows quality flags (too long, reading speed, too short, overlap, untranslated) as icons plus text, not color only.
- Bulk tools: shift timing, find/replace, set status for selection.
- Timeline: waveform, thumbnails, track lanes, zoom.
- First-run setup screen: checks FFmpeg, GPU, models, disk; offers model download.
- Wireframes: before Phase 5 the agent must produce low-fidelity wireframes (Markdown or image) of Workspace, New Project, Export dialog and Settings in `docs/wireframes/`, and get user approval.
- Cloud translation notice dialog on first use.

## 12. v3 amendments — publishing
- Clip panel: set in/out from the playhead, name clips, reorder, jump to clip, duration shown.
- Export dialog: choose whole video or clips, preset, style preset, original-subtitle mode; shows output size equal to the source aspect (read-only) and any resolution cap.
- Safe-zone guide: optional overlay in preview, adjustable by the user, off by default; labeled as a guide, not a platform guarantee.
- Pre-publish review screen: lists QA flag counts with jump-to-entry links; user resolves or acknowledges each category before the final export.
- Style presets: save/apply/duplicate; live preview for portrait and landscape sources.
- Post metadata panel: title/description/hashtags per clip with AI suggestion and manual edit.
- Rights note field on project settings with a clear label that it is the user's own record.
- Cover-region editor: draw multiple rectangles, choose fill (solid/blur/brand strip), optional time range, preview on the video.
- Wireframes (Phase 5) must also cover the clip panel, export dialog, and pre-publish review screen, for both a landscape and a portrait source.

## 13. v4 amendments — series and clips workspace
- Series view: episode list with per-stage status (analyze, ASR, OCR, translate, review), pause/reorder, overall progress and disk usage.
- Clips board per episode and across the series: list/cards with thumbnail, part number, duration, flags, review status; filters (flagged, unapproved, exported); bulk approve and bulk export.
- Split settings dialog: min/target/max duration, padding, tail handling, boundary preference; shows how many clips and how many flagged before accepting proposals.
- Timeline: proposed cut markers with rationale tooltip; drag to adjust within valid bounds; snap to pauses and scene cuts; warn when a cut would go through a subtitle entry.
- Review by clip: previous/next clip, per-clip flag list, "approve and next"; keyboard shortcuts.
- Part label editor: template, position, style, preview on the clip.
- Manifest screen: table preview and CSV/JSON download; column set matches the manifest definition.
- Series-level glossary/character screens reachable from any episode.
- Wireframes (Phase 5) must also cover the series view, clips board, split dialog and per-clip review for landscape and portrait sources.
