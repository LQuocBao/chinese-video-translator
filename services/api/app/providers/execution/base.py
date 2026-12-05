from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class WorkerHealth:
    backend: str
    broker_reachable: bool
    workers_online: int
    worker_names: list[str]
    detail: str | None = None


@dataclass(frozen=True)
class TaskStatus:
    task_id: str
    state: str
    result: Any = None


class ExecutionBackend(ABC):
    """Domain-facing job dispatch interface (Celery is only an adapter behind this)."""

    @abstractmethod
    def enqueue(
        self,
        task_name: str,
        *,
        args: tuple[Any, ...] = (),
        kwargs: dict[str, Any] | None = None,
        queue: str = "media",
    ) -> str:
        """Enqueue a task and return its backend task ID."""

    @abstractmethod
    def status(self, task_id: str) -> TaskStatus:
        """Query backend status for a task ID."""

    @abstractmethod
    def cancel(self, task_id: str) -> None:
        """Request safe-boundary cancellation for a task ID."""

    @abstractmethod
    def ping_workers(self, timeout_s: float = 1.5) -> WorkerHealth:
        """Check broker connectivity and active workers."""
