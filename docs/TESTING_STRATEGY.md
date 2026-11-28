# Testing Strategy

## 1. Test layers
- Unit: timestamp normalization, chunk boundary reconciliation, OCR grouping, fusion similarity, subtitle formatting, provider response validation.
- Integration: API + PostgreSQL, Celery + Redis, storage adapter, worker task persistence.
- Contract: OpenAPI schemas and frontend API types.
- E2E: import video → analyze → ASR/OCR → translate → edit → export.
- Recovery: terminate/restart worker during a multi-segment job and verify resume.
- Performance: long file streaming, bounded memory, GPU memory behavior.
- Visual: editor and timeline in light/dark themes.

## 2. Test media fixtures
Maintain legally usable synthetic or user-authorized test videos:
- short speech-only Chinese clip,
- hardcoded Chinese subtitle clip,
- speech and hard-subtitle duplicate clip,
- OCR-only signs/title cards,
- simplified and traditional Chinese samples,
- no-speech video,
- multiple audio streams,
- embedded soft subtitle stream,
- long synthetic video or repeated test segments for checkpoint testing.

Do not commit copyrighted user videos or large media fixtures. Document fixture provenance.

## 3. Quality metrics
- ASR: character error rate (CER) on labeled sample.
- OCR: character-level accuracy/precision/recall on labeled frames.
- Translation: human review rubric for meaning, fluency, names, pronouns, consistency.
- Timing: start/end alignment error on labeled samples.
- Fusion: duplicate detection precision/recall.
- Export: duration, audio preservation, subtitle render, output probe.
- Reliability: successful resume and no duplicate entries after retry.

## 4. Acceptance gates
### Phase 1
- App starts locally.
- Database migrations run.
- Redis and worker health visible.
- API health/capabilities endpoints work.
- Frontend can create/list projects.

### Phase 2
- A short Chinese test video produces timestamped ASR entries.
- A multi-chunk test reconciles timestamps correctly.
- Worker restart resumes completed/uncompleted segments correctly.

### Phase 3
- OCR returns text, timestamp, box, confidence.
- Repeated text across frames is grouped.
- Dialogue and OCR tracks remain separate.

### Phase 4
- Provider adapter supports configured API/local provider.
- Batch response validation catches missing/extra segment IDs.
- Manual edits are not overwritten silently.

### Phase 5
- Editor supports editing and timing changes.
- SRT/ASS exports validate.
- MP4 export preserves original audio and passes ffprobe checks.
- Both themes work.

### Phase 6
- Long-video recovery, resource limits, and performance are measured.
- Desktop/cloud architecture decisions are documented and smoke-tested where implemented.

## 5. Definition of done
A feature is done only when:
- implementation exists,
- tests pass,
- error states are handled,
- docs are updated,
- no secrets or runtime media are committed,
- limitations are stated.

## 6. v2 amendments
### Fixture generation
Provide `scripts/make_fixtures` that creates small synthetic videos with FFmpeg (`drawtext` for hard-sub and title cards, sine/silence tracks, multiple audio streams, an embedded soft-sub stream, a long repeated clip). For Chinese speech fixtures, use a license-clean method and document provenance; any speech synthesis is for tests only and not part of the product.

### Windows and path tests
Run import, ASR, OCR, export on paths with spaces, Vietnamese diacritics and Chinese characters. Test FFmpeg filter escaping.

### Security tests
Path traversal attempts, missing/invalid token, wrong Origin/Host, oversized uploads, hostile filenames.

### Concurrency tests
Two clients editing the same entry (`If-Match` conflict), autosave under retry, undo/redo consistency.

### Subtitle quality tests
Line wrapping, CPS flags, min/max duration, overlap handling, Vietnamese diacritics in ASS output.

### Platform spike gate (Phase 0)
Spikes S1-S5 in `PLATFORM_RISKS_WINDOWS.md` must be recorded before Phase 1 starts.

### CI
Lint, type check, unit tests on every PR; integration tests with PostgreSQL/Redis services; path-sensitive tests on a Windows runner.

## 7. v3 amendments — publishing tests
Fixtures to add: landscape, portrait (9:16-like), square, and a video stored landscape with rotation metadata that displays portrait; non-square SAR.
Tests:
- Output aspect/orientation equals source for every fixture (probe display dimensions of the output).
- ASS PlayRes uses display dimensions; subtitles are visible, correctly placed and sized in each orientation (frame comparison).
- Clip export: subtitle time re-basing, partial-overlap trimming, A/V sync tolerance, batch isolation of failures.
- Presets: resolution cap keeps aspect ratio with even dimensions.
- Validation gate: export blocked until flags are resolved or acknowledged; acknowledgements persisted.
- `ORIENTATION_MISMATCH` is returned when a conflicting output ratio is requested.
- Cover region: solid and blur fills appear only inside regions and time ranges.

## 8. v4 amendments — series and auto-split tests
Fixtures: a synthetic mini-series of 3-5 short episodes with known pauses and scene cuts; one long compilation file with several scene/pause structures; episodes with a sentence spanning a would-be cut; very short last segment; no-speech section.
Tests:
- No proposed cut falls inside a subtitle entry or utterance unless flagged `cuts_through_entry`.
- All clips are within [min, max] unless flagged; tail merge and `short_tail` behave per spec.
- Determinism: repeated runs with the same settings give identical cuts; changing a setting changes `split_runs` and cut rationale.
- Episode boundaries are hard boundaries; no clip crosses episodes.
- Subtitle re-basing and padding are correct for adjacent clips (no repeated dialogue beyond padding).
- Series import: natural ordering (for example 2 before 10), manual reorder, relabel.
- Shared glossary applies across episodes; term change produces a review list instead of silent rewrite.
- Queue: failure in episode 2 does not block episode 3; retry skips completed stages.
- Batch export: approved-only, naming template and folders, resume skips completed clips, manifest matches files and values.
- Scale: simulate 20+ episodes of synthetic content for memory, disk preflight and progress reporting.
