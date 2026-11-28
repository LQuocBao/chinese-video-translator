# System Architecture

## 1. Architectural style
Use a modular monolith for the API plus independently running worker processes. Do not split into many microservices initially. Keep clear module boundaries so workers and providers can be moved to separate machines later.

## 2. Components
### Web frontend
Next.js App Router + TypeScript. Responsibilities:
- Project dashboard and settings.
- Upload/import workflow.
- Job progress and event display.
- Video preview and subtitle editor.
- Export configuration and download/open output.

### API server
FastAPI. Responsibilities:
- Validation and orchestration.
- Project/media/job CRUD.
- Translation and provider configuration endpoints.
- Editor operations and versioning.
- Job enqueue/cancel/status.
- WebSocket events and polling fallback.

### Workers
Celery workers, separated by queue:
- `media`: ffprobe, audio extraction, chunking, frame extraction.
- `asr`: faster-whisper tasks.
- `ocr`: PaddleOCR tasks.
- `translation`: provider API/local inference.
- `export`: FFmpeg render.
Use queue routing and concurrency limits. On a 6GB VRAM GPU, start with one GPU-intensive worker at a time unless measured memory use supports more.

### Data services
- PostgreSQL: durable metadata and structured records.
- Redis: Celery broker/result coordination and short-lived progress pub/sub; do not treat Redis as the source of truth.
- Storage adapter: local filesystem now; object storage later.

## 3. Recommended repository layout
```text
chinese-video-translator/
  apps/
    web/
      app/
      components/
      features/
      hooks/
      lib/
      public/
  services/
    api/
      app/
        api/v1/
        core/
        db/
        models/
        schemas/
        repositories/
        services/
        providers/
        workers/
        main.py
      alembic/
      tests/
  workers/
    video_worker/
      tasks/
      pipelines/
      adapters/
      tests/
  packages/
    contracts/          # OpenAPI-generated or shared typed contracts
  storage/              # runtime data; gitignored
  docker/
  docs/
  scripts/
  docker-compose.yml
  .env.example
  README.md
```

AI and media modules may live within the worker package initially. Avoid duplicate implementations of the same pipeline in API and worker.

## 4. Communication
- Frontend → API: REST/JSON.
- Progress: WebSocket; polling fallback.
- API → workers: Celery task messages.
- Workers → DB: persist durable results using shared domain/service layer.
- Workers → storage: use StorageService interface.
- Translation providers: common TranslationProvider interface.

## 5. Deployment modes
### Local mode (initial)
- Browser: `http://localhost:3000`.
- API: `http://127.0.0.1:8000`.
- PostgreSQL/Redis: Docker Compose.
- Python workers: native Windows process initially for GPU/CUDA simplicity.
- Storage: configurable local data directory, not inside source repository.

### Desktop mode (future)
- Tauri shell hosts or opens the frontend.
- Python API/worker launched and supervised as child processes.
- App shutdown must request graceful worker stop.
- Package FFmpeg and model dependencies according to licensing and distribution requirements.

### Cloud mode (future)
- Next.js hosted separately.
- API and worker containers on server.
- GPU worker pool.
- Object storage for source and output.
- Authentication, authorization, upload limits, retention and security controls required before public exposure.

## 6. Provider interfaces
Define interfaces for:
- `ASRProvider.transcribe(audio_path, options)`.
- `OCRProvider.detect(frame, options)`.
- `TranslationProvider.translate(segments, context, glossary, options)`.
- `StorageProvider.put/get/open/delete/exists`.
- `ExecutionBackend.enqueue/status/cancel`.

Concrete providers must not leak vendor-specific response shapes into domain models.

## 7. GPU resource policy
- Detect CUDA availability at startup and report it.
- Support CPU fallback.
- Configure model size, compute type, batch size and worker concurrency.
- Use a single GPU semaphore/lock across GPU-heavy tasks by default.
- Release model resources cleanly.
- Log GPU/model initialization failures with actionable guidance.
- Never assume RTX 4050 VRAM size; detect it at runtime.

## 8. Security and safety
- Bind local services to loopback by default.
- CORS allow only configured frontend origin.
- Validate local paths against configured import roots where possible.
- Avoid arbitrary path reads/writes through API.
- Sanitize filenames.
- Never pass user text directly into shell command strings; use subprocess argument arrays.
- Keep secrets in environment variables; never commit `.env`.
- Do not expose API keys to frontend.

## 9. v2 amendments
### Worker environments
ASR (CTranslate2/faster-whisper), OCR (PaddlePaddle) and local translation each get their own virtual environment and requirements file (D-003). Workers communicate only through the queue, database and storage, never by importing each other's AI packages.

### Execution backend risk
Celery is not officially supported on Windows (D-001, spike S1). All job dispatch goes through `ExecutionBackend`. No Celery imports in domain or API route code outside the backend adapter.

### Local API protection
- Bind to 127.0.0.1.
- Generate a random token at API start, share it with the frontend through a safe local channel, require it on every request and WebSocket.
- Validate `Origin` and `Host` against an allow-list.
- Return no absolute paths.

### Heavy-stack mitigation
Docker + PostgreSQL + Redis is accepted for the first release (D-002), but repositories and `ExecutionBackend` must keep a SQLite plus DB-queue build possible for the future desktop package.

### Model management
A model manager lists required models, sizes, download state, cache directory and offline mode, reported by `/system/capabilities` and a settings screen. No model downloads at API startup.
