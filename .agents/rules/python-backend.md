---
trigger: glob
globs: "*.py"
description: "Python backend and worker conventions for the Chinese Video Translator."
---

# Python rules
- Type hints everywhere; Pydantic at API boundaries; SQLAlchemy 2.x style; `pathlib` for paths; structured logging.
- Media times are integer milliseconds, fields end with `_ms`. Never use float seconds in domain or DB code.
- Never load AI models at import time or API startup. Load inside worker tasks behind the GPU semaphore and release afterward.
- Use subprocess argument lists, never shell strings. FFmpeg paths go through the shared escape helper.
- Domain code must not import Celery, PaddleOCR, faster-whisper or any vendor SDK directly. Use the provider/`ExecutionBackend` interfaces.
- Every task is idempotent: retry must not duplicate rows or output files. Persist stage status and checkpoints.
- Handle cancellation at safe boundaries; clean temp files; use timeouts.
- Run `ruff`, `mypy`, `pytest` for what you changed and report the exact results. Never claim they pass if you did not run them.
