from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings


@dataclass(frozen=True)
class GpuCapability:
    available: bool
    name: str | None
    driver_version: str | None
    vram_total_mib: int | None
    vram_free_mib: int | None


@dataclass(frozen=True)
class BinaryCapability:
    available: bool
    version: str | None


@dataclass(frozen=True)
class DiskCapability:
    free_mb: int | None
    total_mb: int | None
    meets_minimum: bool


@dataclass(frozen=True)
class SystemCapabilities:
    ffmpeg: BinaryCapability
    ffprobe: BinaryCapability
    gpu: GpuCapability
    disk: DiskCapability
    asr_provider: str
    ocr_provider: str
    translation_providers_configured: list[str]
    offline_mode: bool


def _probe_binary_version(binary_name: str) -> BinaryCapability:
    resolved = shutil.which(binary_name)
    if not resolved:
        return BinaryCapability(available=False, version=None)
    try:
        proc = subprocess.run(
            [resolved, "-version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
        first_line = proc.stdout.splitlines()[0].strip() if proc.stdout else None
        return BinaryCapability(available=proc.returncode == 0, version=first_line)
    except (OSError, subprocess.SubprocessError):
        return BinaryCapability(available=False, version=None)


def _probe_nvidia_gpu() -> GpuCapability:
    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi:
        return GpuCapability(False, None, None, None, None)
    try:
        proc = subprocess.run(
            [
                nvidia_smi,
                "--query-gpu=name,driver_version,memory.total,memory.free",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return GpuCapability(False, None, None, None, None)
        parts = [p.strip() for p in proc.stdout.splitlines()[0].split(",")]
        if len(parts) < 4:
            return GpuCapability(False, None, None, None, None)
        return GpuCapability(
            available=True,
            name=parts[0],
            driver_version=parts[1],
            vram_total_mib=int(parts[2]),
            vram_free_mib=int(parts[3]),
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return GpuCapability(False, None, None, None, None)


def _probe_disk(settings: Settings) -> DiskCapability:
    target = settings.data_root_dir
    probe_dir = target if target.exists() else target.parent
    if not probe_dir.exists():
        probe_dir = target.anchor and Path(target.anchor) or Path(".")
    try:
        usage = shutil.disk_usage(probe_dir if probe_dir.exists() else Path("."))
        free_mb = usage.free // (1024 * 1024)
        total_mb = usage.total // (1024 * 1024)
        return DiskCapability(
            free_mb=free_mb,
            total_mb=total_mb,
            meets_minimum=free_mb >= settings.min_free_disk_mb,
        )
    except OSError:
        return DiskCapability(free_mb=None, total_mb=None, meets_minimum=False)


def detect_capabilities(settings: Settings) -> SystemCapabilities:
    configured: list[str] = []
    if settings.openai_api_key:
        configured.append("openai")
    if settings.gemini_api_key:
        configured.append("gemini")
    if settings.deepseek_api_key:
        configured.append("deepseek")
    if settings.local_translation_base_url:
        configured.append("local")

    return SystemCapabilities(
        ffmpeg=_probe_binary_version(settings.ffmpeg_bin),
        ffprobe=_probe_binary_version(settings.ffprobe_bin),
        gpu=_probe_nvidia_gpu(),
        disk=_probe_disk(settings),
        asr_provider="faster-whisper",
        ocr_provider="paddleocr",
        translation_providers_configured=configured,
        offline_mode=settings.offline_mode,
    )
