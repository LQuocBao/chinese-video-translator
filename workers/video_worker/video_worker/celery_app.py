from __future__ import annotations

import os
from pathlib import Path

from celery import Celery
from dotenv import load_dotenv

_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"
load_dotenv(_ROOT_ENV)

BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://127.0.0.1:6379/0")
RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", "redis://127.0.0.1:6379/1")

celery_app = Celery(
    "cvt_video_worker",
    broker=BROKER_URL,
    backend=RESULT_BACKEND,
    include=["video_worker.tasks.health", "video_worker.tasks.media", "video_worker.tasks.export"],
)

celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    task_default_queue="media",
)
