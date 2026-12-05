# Chinese Video Translator — Implementation Blueprint

## Product goal
A local-first application that translates Chinese-language videos into Vietnamese subtitles while preserving original audio. It processes both spoken dialogue (ASR) and on-screen Chinese text (OCR), keeps the two sources in separate subtitle tracks, supports optional display/export of each track, and can export SRT, ASS, and MP4.

## Locked product decisions
- Source: Mandarin Chinese, simplified and traditional; target: Vietnamese.
- Audio: preserve original audio; no dubbing/TTS in the initial product.
- Time unit: integer milliseconds. UI language: Vietnamese default, English available.
- Recognition: audio ASR + visual OCR.
- OCR display: optional, controlled by track visibility and export settings.
- Translation: provider abstraction supporting cloud APIs and local models.
- Original Chinese hard subtitles: optional handling. Default is non-destructive; export can either retain them, cover them, or apply a configured region mask before rendering Vietnamese overlays.
- Output orientation and aspect ratio always match the input; never crop/reframe. Primary use: prepare videos to post on social media (hard-sub MP4 first).
- Input is one episode or a whole series; default output is many short clips (hard-sub MP4), each reviewed and approved by the user before export.
- UI: light and dark themes.
- Video duration: long-form, including files over two hours; no arbitrary product-level duration cap.
- Initial platform: Windows local web app in a browser.
- Future: Tauri desktop packaging and cloud/GPU deployment.

## Recommended stack
- Frontend: Next.js App Router, TypeScript, Tailwind CSS, shadcn/ui.
- Backend API: Python FastAPI, Pydantic.
- Persistence: PostgreSQL, SQLAlchemy 2.x, Alembic.
- Queue: Celery + Redis (or a documented compatible alternative only if justified).
- Media: FFmpeg/ffprobe, OpenCV, optional PySceneDetect.
- ASR: faster-whisper, with a provider interface to allow alternatives.
- OCR: PaddleOCR, with a provider interface.
- Translation: API and local-model adapters behind one interface.
- Realtime: WebSocket for job progress; polling fallback.
- Storage: local filesystem adapter first; object-storage adapter later.
- Packaging: Docker Compose for PostgreSQL/Redis; Python AI workers may run natively on Windows initially to simplify NVIDIA GPU access.

## Documentation map
- `PRD.md`: product requirements and acceptance criteria.
- `BUSINESS_WORKFLOWS.md`: user journeys and business rules.
- `SYSTEM_ARCHITECTURE.md`: components, boundaries, deployment modes.
- `DATABASE_SCHEMA.md`: entities, relationships, constraints.
- `AI_PIPELINE.md`: ASR, OCR, fusion, translation.
- `VIDEO_PROCESSING.md`: long-video chunking, timestamps, checkpoints, export.
- `API_SPECIFICATION.md`: API endpoints and contracts.
- `UI_UX_SPECIFICATION.md`: screens and editor behavior.
- `DEVELOPMENT_RULES.md`: agent coding rules and conventions.
- `TESTING_STRATEGY.md`: test plan and quality gates.
- `MASTER_PROMPT.md`: single prompt to give the coding agent (also contains Amendments v2).
- `DECISIONS.md`: decision log with OPEN items the user must answer.
- `PROGRESS.md`: running status for agent sessions.
- `SUBTITLE_STYLE_RULES.md`: Vietnamese subtitle limits and quality flags.
- `PLATFORM_RISKS_WINDOWS.md`: Phase 0 spikes S1-S5 and known risks.
- `phases/phase-N.md`: per-phase checklists and gates (includes `phase-5b.md` publishing workflow and `phase-5c.md` series and auto-split).
- Root `AGENTS.md`: short rules file the agent reads each session (copy or rename to `CLAUDE.md` if your tool expects that name).

## Important implementation principle
Do not attempt to build all phases in one pass. The agent must first inspect the repository, produce/validate the documents, implement Phase 1 foundation, run checks, and stop for review at each phase gate. Do not claim a feature works unless it has been implemented and tested.

## Local Run Steps (Windows)

### Prerequisites
- Windows 11 (64-bit) with Docker Desktop running
- Python 3.11+ and `uv` (`uv --version`)
- Node.js 22+ and `npm`
- FFmpeg / ffprobe (`winget install --id Gyan.FFmpeg -e`)

### 1. Configure environment
```powershell
Copy-Item .env.example .env
# Edit .env if you want to customize DATA_ROOT_DIR or ports
```

### 2. Start PostgreSQL and Redis
```powershell
docker compose up -d
```

### 3. Run database migrations
```powershell
Set-Location services\api
uv sync --dev
uv run alembic upgrade head
```

### 4. Start the FastAPI server (loopback only)
```powershell
Set-Location services\api
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 5. Start the Celery workers (Windows `--pool=solo` / `--pool=threads`)
```powershell
# Media worker (ffprobe, proxy, waveform, thumbnails)
Set-Location workers\video_worker
uv sync --dev
uv run celery -A video_worker.celery_app worker --pool=solo --loglevel=INFO -Q media

# Isolated ASR GPU worker (faster-whisper + CUDA 12, Python 3.12)
Set-Location workers\asr_worker
uv sync --dev --python 3.12
uv run celery -A asr_worker.celery_app worker --pool=solo --loglevel=INFO -Q asr

# Isolated OCR GPU worker (PaddleOCR + CUDA 12.6, Python 3.11)
Set-Location workers\ocr_worker
uv sync --dev --python 3.11
uv run celery -A ocr_worker.celery_app worker --pool=solo --loglevel=INFO -Q ocr
```

### 6. Start the Next.js web app
```powershell
Set-Location apps\web
npm install
npm run dev
# Open http://localhost:3000
```

### Lint, Type Check & Tests
```powershell
# Backend API
Set-Location services\api
uv run ruff check .
uv run ruff format --check .
uv run mypy app
uv run pytest -v

# Worker
Set-Location workers\video_worker
uv run ruff check .

# Frontend Web
Set-Location apps\web
npm run typecheck
npm run lint
npm run test
npm run build
```

## How to use with a coding agent
1. Copy `AGENTS.md`, the `.agents/` folder (hidden folder: rules and skills) and the whole `docs/` folder into the root of your project repository.
2. Give the agent the text of `docs/MASTER_PROMPT.md` for the first session. Later sessions can start with: "Read AGENTS.md and docs/PROGRESS.md, then continue the current phase."
3. Answer the OPEN items in `docs/DECISIONS.md` when the agent asks.
4. Review at every phase gate before saying "continue".
