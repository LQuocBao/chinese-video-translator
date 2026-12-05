from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

from redis import Redis


def register_windows_cuda_dlls() -> list[str]:
    """Register pip-installed NVIDIA cuBLAS/cuDNN DLL folders on Windows."""
    added: list[str] = []
    if sys.platform != "win32":
        return added
    nvidia_root = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    if nvidia_root.exists():
        for bin_dir in sorted(nvidia_root.glob("*/bin")):
            if bin_dir.is_dir():
                os.add_dll_directory(str(bin_dir))
                os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
                added.append(str(bin_dir))
    return added


@contextmanager
def gpu_semaphore(
    redis_url: str, *, lock_name: str = "cvt:gpu_lock", timeout_s: int = 3600
) -> Iterator[None]:
    """Ensure only one GPU-heavy task runs at a time on 6 GB class GPUs."""
    client = Redis.from_url(redis_url)
    lock = client.lock(lock_name, timeout=timeout_s, blocking_timeout=timeout_s)
    acquired = lock.acquire(blocking=True)
    if not acquired:
        client.close()
        raise TimeoutError("Timed out waiting for shared GPU lock.")
    try:
        yield
    finally:
        with suppress(Exception):
            lock.release()
        client.close()
