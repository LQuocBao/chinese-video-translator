from __future__ import annotations

import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings


@dataclass(frozen=True)
class CleanupSummary:
    removed_files: int
    removed_dirs: int
    reclaimed_bytes: int


class CleanupService:
    """Safely removes stale temporary artifacts while never touching source media or exports."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def run_cleanup(self, *, max_age_hours: float = 24.0) -> CleanupSummary:
        projects_root = self._settings.data_root_dir / "projects"
        if not projects_root.is_dir():
            return CleanupSummary(removed_files=0, removed_dirs=0, reclaimed_bytes=0)

        cutoff = time.time() - max(0.0, max_age_hours) * 3600.0
        removed_files = 0
        removed_dirs = 0
        reclaimed_bytes = 0

        def _is_stale(p: Path) -> bool:
            if max_age_hours <= 0:
                return True
            try:
                return p.stat().st_mtime <= cutoff
            except OSError:
                return False

        for proj_dir in projects_root.iterdir():
            if not proj_dir.is_dir():
                continue

            # 1. Remove orphan .tmp files outside source/
            for item in proj_dir.rglob("*.tmp*"):
                if "source" in item.parts:
                    continue
                if item.is_file() and _is_stale(item):
                    try:
                        size = item.stat().st_size
                        item.unlink(missing_ok=True)
                        removed_files += 1
                        reclaimed_bytes += size
                    except OSError:
                        pass

            # 2. Remove stale .segs directories
            exports_dir = proj_dir / "exports"
            if exports_dir.is_dir():
                for item in exports_dir.iterdir():
                    if item.is_dir() and item.name.endswith(".segs") and _is_stale(item):
                        size = sum(f.stat().st_size for f in item.rglob("*") if f.is_file())
                        shutil.rmtree(item, ignore_errors=True)
                        removed_dirs += 1
                        reclaimed_bytes += size
                    elif item.is_file() and "_preview." in item.name and _is_stale(item):
                        try:
                            size = item.stat().st_size
                            item.unlink(missing_ok=True)
                            removed_files += 1
                            reclaimed_bytes += size
                        except OSError:
                            pass

            # 3. Remove stale OCR/ASR temp caches
            for cache_name in ("ocr_frames", "asr_chunks"):
                cache_dir = proj_dir / cache_name
                if cache_dir.is_dir() and _is_stale(cache_dir):
                    size = sum(f.stat().st_size for f in cache_dir.rglob("*") if f.is_file())
                    shutil.rmtree(cache_dir, ignore_errors=True)
                    removed_dirs += 1
                    reclaimed_bytes += size

        return CleanupSummary(
            removed_files=removed_files,
            removed_dirs=removed_dirs,
            reclaimed_bytes=reclaimed_bytes,
        )
