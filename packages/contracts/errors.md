# API Error Codes Catalog

All API errors follow the uniform envelope:

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable message",
    "details": {}
  }
}
```

| Code | HTTP Status | Description |
|---|---:|---|
| `VALIDATION_ERROR` | 422 | Request payload, query parameter, or domain constraint validation failed. |
| `UNAUTHORIZED` | 401 | Missing or invalid per-launch `X-App-Token`. |
| `FORBIDDEN_ORIGIN` | 403 | Request `Origin` or `Host` header is not in the local allow-list. |
| `NOT_FOUND` | 404 | Requested resource does not exist. |
| `VERSION_CONFLICT` | 409 | Optimistic concurrency mismatch (`If-Match` header does not match current `version`). |
| `ORIENTATION_MISMATCH` | 409 | Requested export aspect ratio conflicts with the source media orientation (D-016). |
| `UNSUPPORTED_MEDIA` | 400 | Input file is corrupt, unreadable, or unsupported by FFmpeg/ffprobe. |
| `PATH_NOT_ALLOWED` | 403 | Path traversal attempt or path outside configured `ALLOWED_IMPORT_ROOTS`. |
| `PROVIDER_NOT_CONFIGURED` | 503 | Requested AI or translation provider is not configured on this machine. |
| `PROVIDER_ERROR` | 502 | Upstream AI or translation provider returned an error or invalid schema. |
| `GPU_UNAVAILABLE` | 503 | Requested GPU execution is unavailable on this machine. |
| `DISK_SPACE_LOW` | 507 | Free disk space at `DATA_ROOT_DIR` is below required preflight threshold. |
| `JOB_CANCELLED` | 409 | Operation stopped because the job was cancelled at a safe boundary. |
| `INTERNAL_ERROR` | 500 | Unexpected server error (never exposes stack traces or secrets). |
