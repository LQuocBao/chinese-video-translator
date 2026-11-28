# API Specification

Base path: `/api/v1`. Use Pydantic request/response schemas and consistent error envelopes.

## 1. Common response conventions
Success responses use typed JSON objects. Errors:
```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Human-readable message",
    "details": {}
  }
}
```
Use HTTP status codes consistently. Never expose stack traces or secrets.

## 2. Projects
- `POST /projects` — create project.
- `GET /projects` — list projects with pagination/filter.
- `GET /projects/{project_id}` — project detail.
- `PATCH /projects/{project_id}` — rename/update settings.
- `DELETE /projects/{project_id}` — archive/delete according to policy.

## 3. Media
- `POST /projects/{project_id}/media/import` — register/import local file using a safe local-mode flow.
- `POST /projects/{project_id}/media/upload` — upload file; support streaming/chunked upload for large files.
- `GET /projects/{project_id}/media` — list media.
- `GET /media/{media_id}/metadata` — media metadata.
- `GET /media/{media_id}/stream` — controlled local video streaming with HTTP range support.
- `POST /media/{media_id}/analyze` — enqueue ffprobe/media analysis.

For local mode, avoid accepting arbitrary filesystem paths from an untrusted remote client. Local import endpoint must be restricted to configured roots or use a desktop/local file bridge.

## 4. Jobs
- `POST /projects/{project_id}/jobs` — enqueue job. Body includes `job_type`, selected source/track IDs, and validated settings.
- `GET /jobs/{job_id}` — durable status and progress.
- `GET /jobs/{job_id}/events` — paginated event history.
- `POST /jobs/{job_id}/cancel` — request cancellation.
- `POST /jobs/{job_id}/retry` — retry failed work according to idempotency rules.
- `WS /ws/jobs/{job_id}` — live progress events; reconnect then fetch status.

## 5. Recognition
- `POST /projects/{project_id}/recognition/asr` — enqueue ASR.
- `POST /projects/{project_id}/recognition/ocr` — enqueue OCR.
- `POST /projects/{project_id}/recognition/embedded-subtitles` — inspect/extract selected embedded stream.
- `GET /projects/{project_id}/recognition/summary` — source counts/status.

## 6. Subtitle tracks and entries
- `GET /projects/{project_id}/tracks`
- `POST /projects/{project_id}/tracks`
- `PATCH /tracks/{track_id}` — label/visibility/settings.
- `GET /tracks/{track_id}/entries` — paginated, time-ordered entries.
- `POST /tracks/{track_id}/entries`
- `PATCH /entries/{entry_id}` — text/timing/status.
- `DELETE /entries/{entry_id}`
- `POST /entries/{entry_id}/split`
- `POST /entries/{entry_id}/merge` — merge with validated adjacent entry.
- `POST /tracks/{track_id}/translate` — enqueue selected/all translation.
- `POST /entries/{entry_id}/retranslate` — enqueue single-entry translation.
- `GET /entries/{entry_id}/versions`

## 7. Glossary and characters
- `GET/POST/PATCH/DELETE /projects/{project_id}/glossary`
- `GET/POST/PATCH/DELETE /projects/{project_id}/characters`

## 8. Fusion
- `POST /projects/{project_id}/fusion` — enqueue matching.
- `GET /projects/{project_id}/fusion-matches`
- `PATCH /fusion-matches/{match_id}` — user review classification.

## 9. Export
- `POST /projects/{project_id}/exports` — enqueue export.
Request includes:
- selected track IDs,
- format `srt|ass|mp4`,
- original subtitle mode `keep|cover_region|disable_embedded`,
- selected region masks,
- style settings,
- video quality/preset.
- `GET /exports/{export_id}`
- `GET /exports/{export_id}/download` — controlled download/stream.

## 10. Settings and health
- `GET /health`
- `GET /system/capabilities` — detected FFmpeg, GPU, CUDA, providers, model availability.
- `GET/PATCH /settings/translation`
- `GET/PATCH /settings/recognition`
- `GET/PATCH /settings/appearance`

## 11. API rules
- Validate UUIDs, ranges, enums, pagination, file size and settings.
- Long tasks return `202 Accepted` with job ID.
- Use idempotency keys for job creation/retry where appropriate.
- Do not return local absolute paths to browser.
- Generate OpenAPI docs from FastAPI and keep frontend types synchronized.

## 12. v2 amendments
### Conventions
- Time fields are integer milliseconds (`start_ms`, `end_ms`).
- Pagination: cursor-based (`cursor`, `limit`, default 100, max 500); responses include `next_cursor`.
- Concurrency: `PATCH/DELETE /entries/{id}` require `If-Match: <version>`; mismatch returns `409 VERSION_CONFLICT` with the current entry.
- Auth: every request and WebSocket carries the per-launch token (header `X-App-Token`, WS query/subprotocol); Origin/Host are validated.
- Idempotency: header `Idempotency-Key` on job/export creation and retry.
- Error codes catalog lives in `packages/contracts/errors.md`; at minimum: VALIDATION_ERROR, NOT_FOUND, VERSION_CONFLICT, UNSUPPORTED_MEDIA, PROVIDER_NOT_CONFIGURED, PROVIDER_ERROR, GPU_UNAVAILABLE, DISK_SPACE_LOW, JOB_CANCELLED, PATH_NOT_ALLOWED.
- WebSocket message schema: `{ "type": "job_event", "job_id", "seq", "event_type", "stage", "progress_percent|null", "message", "ts" }`. Client resumes from `seq` via `GET /jobs/{id}/events?after_seq=`.

### New endpoints
- `POST /projects/{id}/subtitles/import` : import external `.srt/.ass/.vtt` as a track (source_kind `imported`), with encoding detection (UTF-8/GBK/Big5).
- `POST /tracks/{id}/entries/bulk` : bulk patch (shift all by N ms, find/replace, set status).
- `POST /tracks/{id}/entries/shift` : shift a range by an offset.
- `POST /media/{id}/proxy` : enqueue proxy/waveform/thumbnail generation; `GET /media/{id}/waveform`, `GET /media/{id}/thumbnails`.
- `POST /projects/{id}/exports/preview` : preview render of a time range.
- `POST /projects/{id}/translation/estimate` : token/cost estimate before a run.
- `GET /translation-runs`, `GET /translation-runs/{id}`, `POST /translation-runs/{id}/cancel`.
- `GET /system/models`, `POST /system/models/{kind}/download`, `GET /system/disk` : model manager and disk preflight.
- `GET /projects/{id}/qa-flags` : subtitle quality flags summary (too long, CPS, untranslated, overlap).

## 13. v3 amendments — publishing
- `GET/POST/PATCH/DELETE /projects/{id}/clips` — manage clips (times in ms).
- `GET /export-presets`, `POST /export-presets`, `PATCH/DELETE /export-presets/{id}` — built-ins read-only; users create/duplicate.
- `GET /style-presets`, `POST /style-presets`, `PATCH/DELETE /style-presets/{id}`.
- `POST /projects/{id}/exports/validate` — pre-publish validation; returns QA flag counts and what must be acknowledged.
- `POST /projects/{id}/exports/batch` — body: clip IDs (or `whole_video`), preset ID, style preset ID, original-subtitle mode, region masks, validation acknowledgements. Returns 202 with a batch ID and job IDs.
- `GET /export-batches/{batch_id}` — aggregate status.
- `GET/POST/PATCH/DELETE /projects/{id}/post-metadata` and `POST /projects/{id}/post-metadata/suggest` (enqueue AI suggestion, never auto-applied).
- `PATCH /projects/{id}` accepts `rights_status` and `rights_note`.
- Export creation fails with `409 ORIENTATION_MISMATCH` if a request tries to set an output aspect ratio different from the source (decision D-016).

## 14. v4 amendments — series and auto-split
- `POST /projects/{id}/series/import` — register a folder (restricted roots) or file list; returns episodes in natural order. Parses episode numbers from names; user can reorder.
- `GET/PATCH /projects/{id}/episodes`, `PATCH /episodes/{id}` (label, order), `DELETE /episodes/{id}` (archive).
- `POST /projects/{id}/jobs` accepts `episode_ids` and a `scope` (`all`, `selected`, `next_pending`) for analyze/asr/ocr/translate/proxy; returns one job per episode with aggregate status.
- `GET /projects/{id}/series/status` — per-episode, per-stage progress and flags.
- `POST /episodes/{id}/split/propose` and `POST /projects/{id}/split/propose` — enqueue proposal generation with settings (min/target/max duration, padding, tail handling, boundary preference). Returns 202; result is clips with `source=auto`, `review_status=proposed`.
- `PATCH /clips/{id}` — adjust start/end, title, status; the server re-validates (inside one episode, end > start, entry-crossing and duration flags recomputed).
- `POST /clips/{id}/approve`, `POST /clips/bulk-approve` (only unflagged or acknowledged clips).
- `POST /clips/{id}/split` and `POST /clips/merge` — manual refinement within an episode (merge only adjacent clips).
- `GET /projects/{id}/manifest?format=csv|json` — publishing manifest (see PRD).
- `POST /projects/{id}/exports/batch` accepts clip IDs or `scope=approved`; per-clip output paths follow the naming template and per-episode folders; response includes batch ID.
- `POST /projects/{id}/translation/estimate` supports `episode_ids` for series-level cost estimates.
