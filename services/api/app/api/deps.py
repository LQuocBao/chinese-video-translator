from __future__ import annotations

from functools import lru_cache

from app.core.config import get_settings
from app.providers.execution.base import ExecutionBackend
from app.providers.execution.celery_backend import CeleryExecutionBackend
from app.providers.storage.base import StorageProvider
from app.providers.storage.local import LocalFilesystemStorage


@lru_cache(maxsize=1)
def get_execution_backend() -> ExecutionBackend:
    return CeleryExecutionBackend(get_settings())


@lru_cache(maxsize=1)
def get_storage_provider() -> StorageProvider:
    return LocalFilesystemStorage(get_settings().data_root_dir)
