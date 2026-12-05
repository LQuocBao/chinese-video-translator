from __future__ import annotations

import platform
from datetime import UTC, datetime

from video_worker.celery_app import celery_app


@celery_app.task(name="worker.health.ping")
def ping_task() -> dict[str, str]:
    return {
        "status": "ok",
        "hostname": platform.node(),
        "ts": datetime.now(UTC).isoformat(),
    }
