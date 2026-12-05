from __future__ import annotations

from typing import Any

from celery import Celery
from redis import Redis

from app.core.config import Settings
from app.providers.execution.base import ExecutionBackend, TaskStatus, WorkerHealth


class CeleryExecutionBackend(ExecutionBackend):
    """Celery + Redis adapter for ExecutionBackend (D-001)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._app = Celery(
            "cvt_dispatcher",
            broker=settings.celery_broker_url,
            backend=settings.celery_result_backend,
        )
        self._app.conf.update(
            task_acks_late=True,
            task_reject_on_worker_lost=True,
            worker_prefetch_multiplier=1,
            broker_connection_retry_on_startup=False,
        )

    def enqueue(
        self,
        task_name: str,
        *,
        args: tuple[Any, ...] = (),
        kwargs: dict[str, Any] | None = None,
        queue: str = "media",
    ) -> str:
        result = self._app.send_task(task_name, args=args, kwargs=kwargs or {}, queue=queue)
        return str(result.id)

    def status(self, task_id: str) -> TaskStatus:
        res = self._app.AsyncResult(task_id)
        return TaskStatus(task_id=task_id, state=str(res.state), result=res.result)

    def cancel(self, task_id: str) -> None:
        # Never force-terminate on Windows; cooperative DB cancel flags handle safe boundaries.
        self._app.control.revoke(task_id, terminate=False)

    def ping_workers(self, timeout_s: float = 1.5) -> WorkerHealth:
        broker_ok = False
        try:
            client = Redis.from_url(
                self._settings.redis_url,
                socket_connect_timeout=timeout_s,
                socket_timeout=timeout_s,
            )
            broker_ok = bool(client.ping())
            client.close()
        except Exception as exc:
            return WorkerHealth(
                backend="celery_redis",
                broker_reachable=False,
                workers_online=0,
                worker_names=[],
                detail=f"Redis unreachable: {type(exc).__name__}",
            )

        try:
            replies = self._app.control.inspect(timeout=timeout_s).ping() or {}
            names = sorted(str(name) for name in replies)
            return WorkerHealth(
                backend="celery_redis",
                broker_reachable=broker_ok,
                workers_online=len(names),
                worker_names=names,
                detail="ok" if names else "No active workers responded to ping",
            )
        except Exception as exc:
            return WorkerHealth(
                backend="celery_redis",
                broker_reachable=broker_ok,
                workers_online=0,
                worker_names=[],
                detail=f"Worker inspect failed: {type(exc).__name__}",
            )
