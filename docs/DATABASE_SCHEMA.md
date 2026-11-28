# Database Schema

Use PostgreSQL, SQLAlchemy 2.x, Alembic migrations, UUID primary keys, UTC timestamps for audit fields, and **integer milliseconds (BIGINT, suffix `_ms`) for all media timeline values** (decision D-004). Never store floating-point seconds. Store source media on disk/object storage, never as DB blobs.

## 1. Core tables

### users (DEFERRED: do not create before a multi-user phase)
- id UUID PK
- email nullable unique (future multi-user)
- display_name nullable
- created_at, updated_at

Local single-user mode may use a local profile rather than require authentication.

### projects
- id UUID PK
- name
- description nullable
- status
- source_language default `zh`
- target_language default `vi`
- settings JSONB
- created_at, updated_at, archived_at nullable

### media_files
- id UUID PK
- project_id FK projects
- role: `source_video`, `extracted_audio`, `frame`, `export`, `subtitle_file`, `intermediate`
- original_name
- storage_key (not raw arbitrary path exposed to client)
- mime_type nullable
- size_bytes
- sha256 nullable
- duration_ms nullable
- width/height nullable
- frame_rate nullable
- video_codec/audio_codec nullable
- metadata JSONB
- created_at

### processing_jobs
- id UUID PK
- project_id FK
- job_type: `analyze`, `asr`, `ocr`, `fusion`, `translate`, `export`
- status: `queued`, `running`, `waiting_for_review`, `completed`, `failed`, `cancelling`, `cancelled`
- progress_percent
- current_stage nullable
- settings JSONB
- error_code/message nullable
- retry_count
- started_at/completed_at nullable
- created_at, updated_at

### processing_segments
- id UUID PK
- job_id FK
- project_id FK
- segment_index
- start_ms, end_ms
- status
- completed_stage nullable
- input_hash nullable
- output_metadata JSONB
- error_message nullable
- retry_count
- unique(job_id, segment_index)

### subtitle_tracks
- id UUID PK
- project_id FK
- track_type: `dialogue`, `on_screen_text`, `embedded_source`, `merged`
- language
- label
- is_visible_default
- source_kind: `asr`, `ocr`, `embedded`, `manual`
- created_at, updated_at

### subtitle_entries
- id UUID PK
- track_id FK
- segment_id nullable FK processing_segments
- start_ms, end_ms
- source_text nullable
- translated_text nullable
- source_type: `audio`, `ocr`, `embedded`, `manual`
- confidence nullable
- speaker_id nullable
- status: `pending`, `translated`, `reviewed`, `edited`, `ignored`
- bounding_box JSONB nullable
- metadata JSONB
- order_index
- created_at, updated_at
Constraints: end_ms > start_ms; start_ms >= 0.

### subtitle_entry_versions
- id UUID PK
- subtitle_entry_id FK
- version_number
- source_text_snapshot
- translated_text_snapshot
- change_source: `ai`, `user`, `import`, `system`
- provider_name/model_name nullable
- prompt_version nullable
- created_at
Unique(subtitle_entry_id, version_number).

### characters
- id UUID PK
- project_id FK
- name_source
- name_translated
- description nullable
- preferred_pronouns nullable
- notes nullable

### glossary_terms
- id UUID PK
- project_id FK nullable (null = global)
- source_term
- target_term
- notes nullable
- case_sensitive boolean
- created_at, updated_at

### translation_runs
- id UUID PK
- project_id FK
- track_id FK nullable
- provider_name
- model_name
- prompt_version
- style
- status
- settings JSONB
- created_at, completed_at nullable

### translation_memories (DEFERRED: create only when a workflow and API use it)
- id UUID PK
- project_id FK
- source_text
- approved_translation
- context nullable
- created_at

### fusion_matches
- id UUID PK
- project_id FK
- audio_entry_id FK subtitle_entries nullable
- ocr_entry_id FK subtitle_entries nullable
- relation: `likely_duplicate`, `related`, `unrelated`, `unreviewed`
- similarity_score nullable
- reviewed_by_user boolean
- created_at

### export_jobs
- id UUID PK
- project_id FK
- status
- selected_track_ids JSONB
- format: `srt`, `ass`, `mp4`
- original_subtitle_mode: `keep`, `cover_region`, `disable_embedded`
- style_settings JSONB
- output_media_file_id FK media_files nullable
- error_message nullable
- created_at, completed_at nullable

### job_events
- id UUID PK
- job_id FK
- event_type
- stage nullable
- progress_percent nullable
- message
- payload JSONB
- created_at

## 2. Relationships
- Project 1:N media_files, processing_jobs, subtitle_tracks, characters, glossary_terms, translation_runs, export_jobs.
- Processing job 1:N processing_segments and job_events.
- Subtitle track 1:N subtitle_entries.
- Subtitle entry 1:N subtitle_entry_versions.
- Export job may reference one output media_file.
- Fusion match links one audio entry and one OCR entry.

## 3. Indexes
- projects(status, updated_at)
- media_files(project_id, role)
- processing_jobs(project_id, status, created_at)
- processing_segments(job_id, segment_index)
- subtitle_tracks(project_id, track_type)
- subtitle_entries(track_id, order_index)
- subtitle_entries(track_id, start_ms)
- glossary_terms(project_id, source_term)
- job_events(job_id, created_at)

## 4. Migration rules
- Use Alembic migrations; do not use `create_all` as production schema management.
- Avoid destructive migrations without explicit data migration.
- Add FK constraints and indexes deliberately.
- JSONB is for flexible metadata/settings, not a replacement for relational fields.
- Use soft-delete/archive for projects where recovery is useful.

## 5. v2 amendments (mandatory)

### Portability rule
Keep PostgreSQL as the target, but do not depend on PostgreSQL-only features beyond JSONB. Declare JSON columns as `JSON().with_variant(JSONB, "postgresql")`. All data access goes through repositories so that SQLite remains a feasible fallback for a future desktop build (see D-002).

### Additional columns
- `subtitle_entries.version` INTEGER NOT NULL DEFAULT 1, incremented on every mutation (optimistic concurrency, used with `If-Match`).
- `subtitle_entries.deleted_at` nullable (soft delete so undo and history work).
- `subtitle_entries.flags` JSONB: computed quality flags (`too_long`, `cps_high`, `too_short`, `untranslated`, `low_confidence`, `overlap`).
- `subtitle_entry_versions.translation_run_id` nullable FK translation_runs.
- `media_files.role` additional values: `asr_raw`, `ocr_raw`, `proxy`, `waveform`, `thumbnail`.
- `export_jobs`: add `container` (`mp4`,`mkv`), `video_encoder`, `is_preview` boolean, `time_range_ms` JSONB nullable, `region_masks` JSONB, `burn_mode` (`hard`,`soft_mux`).
- `characters`: add `name_convention` (`han_viet`,`pinyin`,`keep_original`,`custom`).
- `glossary_terms`: add `track_scope` nullable (`dialogue`,`on_screen_text`, null = both).

### Additional tables
- `ocr_observations`: id, project_id, job_id, frame_pts_ms, frame_media_file_id nullable, text, confidence, polygon JSONB, bbox JSONB, language_script, group_id nullable. Raw per-frame detections. `subtitle_entries` for the OCR track are grouped display events derived from these; link via `metadata.observation_ids` or a join table.
- `app_settings`: key (PK), scope (`global`|`project`), project_id nullable, value JSONB, updated_at. Holds non-secret settings only. API keys stay in environment variables or an OS keychain, never in this table.
- `idempotency_keys`: key, endpoint, request_hash, response_ref, created_at, expires_at.
- `installed_models`: id, kind (`asr`,`ocr`,`translation_local`), name, version, path_key, size_bytes, status, checksum nullable, last_verified_at.
- `translation_run_items` (optional, if needed for retry): run_id, entry_id, status, error.

### Overlap policy
Entries inside one track may overlap in time only if flagged `overlap`. ASR boundary-duplicate reconciliation must remove true duplicates and keep provenance in `metadata`. Export resolves remaining overlaps explicitly (stack as two lines or shift), never silently.

### Project deletion policy
`DELETE /projects/{id}` archives by default. Permanent deletion requires an explicit confirmation parameter, lists what files will be removed, and never touches the original source video file outside the data root.

## 6. v3 amendments — publishing

- `projects`: add `rights_status` (`own`,`licensed`,`other`,`unspecified`, default `unspecified`) and `rights_note` text nullable.
- `clips`: id UUID PK, project_id FK, name, start_ms, end_ms, order_index, notes nullable, created_at, updated_at. Constraint end_ms > start_ms >= 0. Index (project_id, order_index).
- `export_jobs`: add `clip_id` nullable FK clips, `preset_id` nullable FK export_presets, `batch_id` nullable UUID, `validation_ack` JSONB (which QA categories the user acknowledged).
- `export_presets`: id, name, scope (`builtin`,`user`), settings JSONB (codec, rate control, bitrate/CRF, resolution cap, fps cap, audio settings, max duration/size hints, default subtitle margins), source_note (where the numbers came from), verified_on date nullable. Built-in presets are read-only seeds; users duplicate to edit.
- `style_presets`: id, name, scope (`builtin`,`user`), orientation_hint nullable, settings JSONB (font, size as fraction of display height, colors, outline, background, alignment, margins).
- `post_metadata`: id, project_id FK, clip_id nullable FK, platform_label (free text), title, description, hashtags JSONB, status (`draft`,`reviewed`), created_at, updated_at.
- `media_files.metadata` for `source_video` must store display dimensions after rotation and SAR (`display_width`, `display_height`, `rotation_deg`, `sar`).

## 7. v4 amendments — series and clips

Phase 1 must create these structures (not later) so no destructive migration is needed.

- `projects`: add `kind` (`single`,`series`), `series_title` nullable, `naming_template` text nullable, `part_label_template` text nullable (default `Phần {part}/{total}`, configurable; D-023).
- `episodes`: id UUID PK, project_id FK, episode_index (unique within project), label, source_media_id FK media_files, duration_ms, status, created_at, updated_at. Timeline of an episode starts at 0 (D-021).
- Add nullable `episode_id` FK to: `media_files` (for episode-bound media), `processing_jobs`, `subtitle_tracks`, `clips`. For `single` projects the app creates exactly one episode so code paths are identical.
- Shared project-level: `characters`, `glossary_terms`, `translation_runs`, style and export presets. `translation_memories` is activated (no longer deferred) from Phase 4 for cross-episode reuse.
- `clips`: add `episode_id` FK NOT NULL, `source` (`manual`,`auto`), `part_index` int, `review_status` (`proposed`,`needs_review`,`approved`,`exported`), `boundary_info` JSONB (why this cut: pause length, scene cut, score), `flags` JSONB (`out_of_range_duration`, `cuts_through_entry`, `short_tail`), `title` nullable, `padding_start_ms`, `padding_end_ms`. A clip never crosses an episode boundary.
- `split_runs`: id, project_id, episode_id, settings JSONB (min/target/max/padding/preferences), algorithm_version, created_at, summary JSONB. Proposals reference the run via `clips.metadata.split_run_id`.
- `export_jobs.clip_id` already exists; clip exports carry `part_label_text` in `style_settings` snapshot.
- Manifest is generated from `clips`, `post_metadata`, `projects.rights_status` and `export_jobs`; no separate table required.
- Indexes: clips(episode_id, order_index), clips(project_id, review_status), episodes(project_id, episode_index).
