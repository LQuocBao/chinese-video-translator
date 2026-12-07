# Packaging, Security & Licensing Review (Phase 6)

## 1. Tauri Desktop Packaging Feasibility Spike
The current v1 stack uses Docker Compose (PostgreSQL 16 + Redis 7) + FastAPI + Celery workers + Next.js. Migrating to a standalone Windows Tauri desktop installer is **feasible with low architectural friction** because the core abstractions were designed for it from Phase 1:

| Layer | Current v1 (Docker + Celery) | Desktop / Tauri Equivalent | Readiness |
|---|---|---|---|
| **Database** | PostgreSQL 16 | SQLite (WAL mode) via SQLAlchemy; `PortableJSON` (`JSON().with_variant(JSONB, "postgresql")`) already verified in all 42+ pytest tests | **Ready** |
| **Migrations** | Alembic (`0001_initial_schema.py`) | Same Alembic script runs identically on SQLite & PostgreSQL | **Ready** |
| **Job Queue** | `CeleryExecutionBackend` + Redis | Implement `SqliteExecutionBackend` (DB-backed job polling table) behind `ExecutionBackend` interface; zero domain changes | **Ready** |
| **GPU Lock** | Redis `cvt:gpu_lock` | In-process/file lock (`msvcrt` / `filelock`) when running single-machine desktop workers | **Straightforward** |
| **AI Workers** | Separate Python venvs (`asr_worker`, `ocr_worker`, `video_worker`) | Bundle portable Python / PyInstaller sidecars per worker to preserve `D-003` isolation (`faster-whisper` vs `paddleocr` DLL isolation) | **Medium effort** (large bundle ~3–5 GB with CUDA DLLs) |
| **Frontend** | Next.js (`apps/web`) | Static export (`next build` + Tauri `webview2`) calling loopback FastAPI sidecar | **Ready** |

**Conclusion**: No schema or domain rewrite is required to adopt Tauri in v2; only a `SqliteExecutionBackend` adapter and sidecar packaging are needed.

---

## 2. Security & Cloud Design Review

### 2.1. Local API Hardening
- **Loopback bind**: FastAPI binds strictly to `127.0.0.1:8000` (never `0.0.0.0`).
- **Per-launch token**: `LocalSecurityMiddleware` enforces `X-App-Token` on `/api/v1/*` (except `/health`), and Next.js `/api/proxy/[...path]` injects the token server-side so secrets never reach browser JS.
- **Origin / Host validation**: Rejects disallowed `Origin` and `Host` headers (`403`) to prevent DNS rebinding and CSRF from third-party websites.
- **Filesystem confinement**:
  - `LocalFilesystemStorage` rejects `..`, absolute/drive paths, and unsafe characters (`PATH_NOT_ALLOWED`).
  - Media and series folder imports require explicit `ALLOWED_IMPORT_ROOTS` configuration (`403 PATH_NOT_ALLOWED` outside roots).
  - Source media is immutable; outputs use temp files + `ffprobe` validation + atomic `os.replace`.

### 2.2. Cloud Translation Privacy & Secrets
- All cloud provider keys (`GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENAI_API_KEY`, `DEEPSEEK_API_KEY`) live solely in backend `.env` and are **never** returned in `/health`, `/system/capabilities`, or `/translation/settings`.
- Cloud translation requests require explicit `cloud_privacy_confirmed=true` from the user before sending subtitle text externally.
- Local-only operation is supported via **Ollama** (`http://127.0.0.1:11434/v1`).
- Per **D-018**, the app never downloads videos from URLs and never auto-posts to social platforms.

---

## 3. Licensing & Attribution Notes
| Component | License | Distribution Requirement |
|---|---|---|
| **FFmpeg / ffprobe** | LGPL v2.1+ or GPL v2+/v3+ (depending on `--enable-gpl` / `libx264` build flags; `9.1-full_build` includes GPL components) | If redistributing `ffmpeg.exe`/`ffprobe.exe` binaries (e.g. in a Tauri bundle), comply with GPL/LGPL source-offer & license notice requirements, or let the user supply their own `FFMPEG_BIN`. |
| **Noto Sans & Be Vietnam Pro** | SIL Open Font License 1.1 (OFL) | Bundled in `services/api/assets/fonts/` alongside `OFL.txt`. Free for commercial and personal use; do not sell fonts standalone. |
| **faster-whisper / CTranslate2** | MIT | Retain copyright & MIT notice. |
| **PaddleOCR / PaddlePaddle** | Apache-2.0 | Retain Apache-2.0 notice. |

---

## 4. Measured Long-Video Capabilities & Known Limitations
- **Benchmark (2026-12-07, Windows 11, RTX 4050 6 GB VRAM)**:
  - `plan_audio_chunks(7,200,000 ms)` (2h): `25` chunks in `0.06 ms`.
  - `render_ass` (2,000 entries): `62.5 ms`.
  - 30s 1080p hard-sub NVENC: `2.53 s` single vs `3.66 s` segmented (3x 10s + concat), peak Python heap `2.86 MiB`.
  - Hybrid **D-013** policy: single render for `< 60 min`, automatic 10-min segmented render + lossless concat with segment-level crash resume for `>= 60 min`.
- **Known Limitations**:
  - Windows Celery (`--pool=solo`) does not enforce hard `time_limit`; subprocess timeouts (`timeout_s=7200`) and cooperative cancellation are enforced in worker tasks.
  - `h264_nvenc` falls back automatically to `libx264` (CPU) if GPU/driver is unavailable or fails; CPU fallback is slower (~4–8x) on 1080p+ long videos.
  - `boxblur` cover regions require `pw >= 12px` and `ph >= 12px` for `yuv420p` chroma subsampling.
