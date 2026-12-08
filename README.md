# Chinese Video Translator

A **local-first Windows web application** that translates Chinese-language videos (Mandarin audio + on-screen text) into natural Vietnamese subtitles while **preserving original audio** and **source aspect ratio/orientation**. Designed for both single long-form videos (2h+) and multi-episode series workflows ready for social media publishing.

---

## Key Features

- **Dual-Track Recognition & Non-Destructive Fusion**
  - **ASR Track (`dialogue`)**: Isolated CUDA 12 worker (`faster-whisper`) with checkpointed chunking, boundary reconciliation, and anti-hallucination filtering.
  - **OCR Track (`on_screen_text`)**: Isolated CUDA 12.6 worker (`PaddleOCR`) with PTS-accurate VFR frame sampling (`-fps_mode vfr`), temporal grouping, and static watermark separation.
  - **External & Embedded Subtitles**: Import `.srt` / `.ass` (UTF-8 / GBK) or extract soft streams via `ffprobe`/`ffmpeg`.
  - **Fusion**: Non-destructive matching (`likely_duplicate`, `complementary`, `conflict`) without deleting original tracks.

- **Context-Aware Chinese → Vietnamese Translation**
  - Unified `TranslationProvider` supporting **Google Gemini**, **Groq / OpenAI / DeepSeek** (OpenAI-compatible), and local **Ollama** (`qwen2.5:7b`) with strict 1-to-1 `segment_id` validation.
  - Per-project **Glossary**, **Character Name Registry**, **Translation Memory (TM)** across episodes, manual-edit protection with version history, and Vietnamese **QA flags** (NFC normalization, CPS, line length, untranslated Chinese).

- **Subtitle Editor & Live WASM Preview**
  - Virtualized subtitle editor with inline editing, autosave, `If-Match` optimistic concurrency, split/merge/bulk time-shift, and Undo/Redo.
  - **JASSUB WASM** live ASS overlay matching FFmpeg `libass` output using bundled **SIL OFL 1.1** Vietnamese fonts (`Noto Sans`, `Be Vietnam Pro`).
  - Vietnamese (default) & English UI (`i18n`) with Light & Dark themes.

- **Publishing Workflow & Series Auto-Split**
  - **D-016 Geometry Guarantee**: Output aspect ratio & orientation always match source (never crops, pads, or reframes); orientation-aware sizing (`min(display_w, display_h)`) and SAR/rotation normalization.
  - **Platform Presets**: Built-in verified presets (`2026-12-07`) for **TikTok, YouTube Shorts, Facebook Reels, Telegram, X (Twitter)**, plus `Source Quality` and `Generic Social`.
  - **Pre-Publish Validation Gate**, **Batch Export** with subtitle re-basing/trimming, `boxblur`/`solid`/`brand_strip` **Cover Regions** with time ranges, Safe-Zone overlay, and AI-assisted **Post Metadata** + Rights tracking.
  - **Series & Auto-Split (`split_algo_v1.0`)**: Natural-sort folder import (`Tập 1..10`), episode reordering, utterance/VAD/scene-cut boundary signals, bulk clip approval, `Phần {part}/{total}` label burning, per-episode output folders, resume-skip, and **CSV/JSON Publishing Manifest**.

- **Long-Video Hardening (2h+)**
  - Hybrid **D-013** render strategy: fast single render under 60 min, automatic **10-min segmented render + lossless FFmpeg concat** with segment-level crash resume for 60 min+ videos.
  - Redis `cvt:gpu_lock` VRAM serialization, automatic `h264_nvenc` → `libx264` CPU fallback, disk-space preflight (`507 DISK_SPACE_LOW`), and `CleanupService` preserving immutable source media.

---

## Architecture

```mermaid
flowchart LR
    Web["Next.js 15 Web App<br/>(JASSUB WASM + i18n)"] -->|"Loopback + X-App-Token"| API["FastAPI REST API<br/>(SQLAlchemy + Alembic)"]
    API --> PG[("PostgreSQL 16")]
    API --> Redis[("Redis 7<br/>Broker + GPU Lock")]
    Redis --> VideoW["Video/Export Worker<br/>(FFmpeg + NVENC/x264)"]
    Redis --> ASRW["ASR Worker (Python 3.12)<br/>(faster-whisper + CUDA 12)"]
    Redis --> OCRW["OCR Worker (Python 3.11)<br/>(PaddleOCR + CUDA 12.6)"]
```

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend** | Next.js 15 (App Router), React, TypeScript (strict), Tailwind CSS, JASSUB WASM, Vitest |
| **Backend API** | Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, `uv`, Ruff, Mypy, Pytest |
| **Data & Queue** | PostgreSQL 16 (`PortableJSON` SQLite-compatible), Redis 7, Celery (`ExecutionBackend`) |
| **Media & AI** | FFmpeg / ffprobe, `faster-whisper` (CTranslate2), `PaddleOCR` (`paddlepaddle-gpu`), Gemini / Groq / Ollama |

---

## Measured Benchmarks (Windows 11 · RTX 4050 6 GB VRAM)

| Stage / Workload | Measured Result |
|---|---|
| **ASR** (`faster-whisper medium`, `int8_float16`, 120s audio) | Peak VRAM `1,115 MiB` · `2.64s` (`RTF 0.022`) |
| **OCR** (`PaddleOCR 3.7.0`, `640×240` frame) | Peak VRAM `423 MiB` · `0.75s` / frame |
| **2h Chunk Planning** (`7,200,000 ms`, 25 chunks) | `0.06 ms` |
| **2,000-Entry ASS Generation** | `62.5 ms` |
| **1080p Hard-Sub Render** (`30s` clip, `h264_nvenc`) | `2.53s` single · `3.66s` segmented (3×10s + concat) · `2.86 MiB` Python heap |

---

## Quick Start (Windows 11)

### Prerequisites
- Windows 11 (64-bit) with **Docker Desktop** running
- **Python 3.11+** (and Python 3.12 for `asr_worker`) + [`uv`](https://docs.astral.sh/uv/)
- **Node.js 22+** and `npm`
- **FFmpeg / ffprobe** on `PATH` (`winget install --id Gyan.FFmpeg -e`)
- *(Optional)* NVIDIA GPU with CUDA drivers for NVENC / faster-whisper / PaddleOCR

### Quick 1-Command Launch (All Services)
```powershell
.\scripts\start_dev.ps1   # Starts Docker, migrations, API, Workers, and Next.js
.\scripts\stop_dev.ps1    # Stops all launched local processes
```

### 1. Configure Environment
```powershell
Copy-Item .env.example .env
# Optional: set GEMINI_API_KEY / GROQ_API_KEY / ALLOWED_IMPORT_ROOTS in .env
```

### 2. Start PostgreSQL & Redis
```powershell
docker compose up -d
```

### 3. Run Database Migrations
```powershell
uv --directory services/api sync --dev
uv --directory services/api run alembic upgrade head
```

### 4. Start Backend API & Workers (separate PowerShell terminals)
```powershell
# Terminal 1: FastAPI (loopback only)
uv --directory services/api run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2: Media & Export Worker
uv --directory workers/video_worker sync --dev
uv --directory workers/video_worker run celery -A video_worker.celery_app worker --pool=solo --loglevel=INFO -Q media,export

# Terminal 3 (optional, for ASR): Isolated ASR Worker (Python 3.12)
uv --directory workers/asr_worker sync --dev --python 3.12
uv --directory workers/asr_worker run celery -A asr_worker.celery_app worker --pool=solo --loglevel=INFO -Q asr

# Terminal 4 (optional, for OCR): Isolated OCR Worker (Python 3.11)
uv --directory workers/ocr_worker sync --dev --python 3.11
uv --directory workers/ocr_worker run celery -A ocr_worker.celery_app worker --pool=solo --loglevel=INFO -Q ocr
```

### 5. Start the Web UI
```powershell
npm --prefix apps/web install
npm --prefix apps/web run dev
# Open http://localhost:3000
```

---

## Verification & Tests

```powershell
# Backend API (46/46 tests)
uv --directory services/api run ruff check .
uv --directory services/api run mypy app
uv --directory services/api run pytest -v

# Frontend Web (4/4 tests + production build)
npm --prefix apps/web run typecheck
npm --prefix apps/web run lint
npm --prefix apps/web run test
npm --prefix apps/web run build
```

---

## Documentation
- [Architecture Overview](docs/SYSTEM_ARCHITECTURE.md) · [Database Schema](docs/DATABASE_SCHEMA.md) · [API Specification](docs/API_SPECIFICATION.md)
- [AI Pipeline](docs/AI_PIPELINE.md) · [Video Processing](docs/VIDEO_PROCESSING.md) · [Subtitle Style Rules](docs/SUBTITLE_STYLE_RULES.md)
- [Decisions Log](docs/DECISIONS.md) · [Packaging, Security & Licensing Review](docs/PACKAGING_AND_SECURITY_REVIEW.md)
- [User Acceptance Test Checklist (Vietnamese)](docs/USER_ACCEPTANCE_TEST.md)
