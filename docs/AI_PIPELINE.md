# AI Pipeline Specification

## 1. Pipeline overview
Independent source pipelines:
- Audio: media extraction → ASR → transcript normalization.
- Visual: frame sampling → OCR detection/recognition → temporal grouping.
- Optional embedded subtitle extraction.
Then:
- Fusion/dedup suggestions → translation → human review → export.

## 2. ASR pipeline
Recommended initial provider: faster-whisper.
- Detect GPU/CPU at runtime.
- Configure model size and compute type via settings.
- Default language hint: Chinese (`zh`), but allow auto-detection.
- Preserve segment start/end, text, average log probability/no-speech probability where available, and model metadata.
- Optional VAD filtering; expose settings but use safe defaults.
- Do not claim word-level timestamps unless the selected model/feature actually provides them.
- For long files, chunk audio with overlap and reconcile boundary duplicates.
- Store raw provider output for debugging/reproducibility.

## 3. OCR pipeline
Recommended initial provider: PaddleOCR.
- Configurable sampling profile: fast, balanced, accurate.
- Configurable ROI: full frame, bottom band, custom rectangle.
- Preprocess frames only when useful; do not apply destructive enhancement blindly.
- Store recognized text, confidence, polygon/bounding box, frame timestamp, frame reference, language/script metadata.
- Group repeated detections over time into display events.
- Filter likely static watermark/logo separately from transient text.
- Support simplified/traditional Chinese recognition.
- Never assume OCR sees all text in every frame.

## 4. Embedded subtitles
Use ffprobe to enumerate subtitle streams.
If a stream is present, allow user to select/extract it. Record codec, language metadata, stream index, and extracted format. Imported subtitles remain a separate source track and should not be silently treated as OCR.

## 5. Fusion
Normalize text for comparison (Unicode normalization, whitespace/punctuation normalization, optional simplified/traditional conversion only for comparison).
Compare:
- Temporal overlap.
- Text similarity.
- Bounding region/location when useful.
Output a relationship classification and confidence. Fusion must not delete original ASR/OCR records.
Default policy: keep both tracks and mark likely duplicates; user can choose to suppress duplicate OCR entries in the combined export view.

## 6. Translation interface
Define provider-neutral request:
- request_id
- source_language
- target_language
- segments: [{id, text, start, end, track_type}]
- context_before/context_after (bounded)
- glossary
- character_dictionary
- style
- max_output_tokens/settings

Provider response must map each input segment ID to exactly one translation or explicit error. Validate IDs, missing items, extra items, and output types. Never trust free-form model output without schema validation.

## 7. Translation context
- Batch by configurable segment count/token budget.
- Include bounded preceding/following context.
- Preserve segment ordering and IDs.
- Include glossary and character names.
- Do not include an entire multi-hour transcript in every prompt.
- Keep prompts versioned.
- Retry malformed/partial batches safely.
- Allow local models through an adapter (for example, a local inference server) without coupling domain code to one runtime.
- API keys remain backend-only.

## 8. Quality controls
- Flag empty translations, suspiciously long translations, unchanged untranslated Chinese, and missing segment IDs.
- Preserve original text.
- Let user retranslate selected entries.
- Manual edits take precedence unless user explicitly chooses overwrite.
- Store provider/model/version and translation run metadata.

## 9. v2 amendments
### ASR quality
- VAD on by default. Filter segments by `no_speech_prob` and average log-prob thresholds (configurable); mark rather than delete suspicious ones (`flags`).
- Expose `condition_on_previous_text` (default off for long files to reduce repetition loops) and initial prompt.
- Detect known hallucination patterns on silence/music; flag them.
- Normalize output script: optional OpenCC conversion (simplified/traditional), recorded in metadata; original text preserved.
- Audio stream selection when multiple streams exist; extract to 16 kHz mono for ASR.
- Chunking: benchmark (a) 30-60 s windows with overlap, (b) longer pieces (e.g. several minutes) cut at VAD silences. Choose by measured boundary-loss and speed. Chunks exist mainly for checkpointing.
- Dialects (e.g. Cantonese) are out of scope; report low-confidence instead of claiming support.

### Model defaults by VRAM (starting hypotheses, to be verified in Phase 2 benchmark)
| Detected VRAM | ASR candidate | Notes |
|---|---|---|
| >= 10 GB | large model, fp16 | verify memory |
| ~6 GB | large model with int8_float16, or medium | run GPU tasks sequentially |
| CPU only | small/medium int8 | slow; warn user |
Do not hardcode; select from detected capability and record the choice.

### OCR specifics
- Use PTS-based frame times.
- Group per observations -> display events (see `ocr_observations`).
- Separate static watermark/logo by persistence and position.

### Translation specifics
- `name_convention` per character: Han-Viet, pinyin, keep original, custom. Applied in glossary injection and prompt.
- Style is configured per track (dialogue vs on-screen text such as titles/signs).
- Optional pre-pass: scan source text to suggest glossary/character candidates for user approval (never auto-apply).
- Enforce `SUBTITLE_STYLE_RULES.md` limits in the prompt and flag overruns after translation.
- Privacy: cloud providers send text to a third party. First use requires explicit confirmation; local providers are labeled as local.
- Cost: show estimated token/cost before large cloud runs.
- Default provider and local model: OPEN decisions (D-005, D-009).

## 10. v4 amendments — series translation consistency
- Glossary, characters and style are project-level and used for every episode. After episode 1 is recognized, an optional pre-pass suggests candidate names and terms (proposals only; the user approves).
- `translation_memories` stores approved translations and is consulted before calling a provider for repeated lines (for example recurring catchphrases); never overrides manual edits.
- Bounded cross-episode context: for the first lines of an episode, include the last few lines of the previous episode as context only.
- Translate per episode and per clip scope; support "translate only unapproved/flagged clips".
- Name convention (Han-Viet/pinyin) is enforced consistently across the whole series; changes to a glossary term offer a project-wide find-and-review list rather than silent rewrite.
- Series-level cost/time estimate before large runs; resumable at batch level.
- Auto-split uses ASR/OCR boundaries only; it does not use translation output to decide cuts.
