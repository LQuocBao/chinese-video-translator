from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import uuid
import wave
from pathlib import Path

from fastapi import status

from app.core.errors import AppError


def check_disk_preflight(target_dir: Path, required_mb: int) -> int:
    """Verify free disk space before long media jobs; returns free MB or raises DISK_SPACE_LOW."""
    probe_dir = target_dir if target_dir.exists() else target_dir.parent
    if not probe_dir.exists():
        probe_dir = Path(target_dir.anchor) if target_dir.anchor else Path(".")
    free_mb = shutil.disk_usage(probe_dir).free // (1024 * 1024)
    if free_mb < required_mb:
        raise AppError(
            "DISK_SPACE_LOW",
            f"Insufficient free disk space ({free_mb} MB free, need at least {required_mb} MB).",
            status_code=status.HTTP_507_INSUFFICIENT_STORAGE,
            details={"free_mb": free_mb, "required_mb": required_mb},
        )
    return free_mb


def _run_ffmpeg(args: list[str], timeout_s: int = 3600) -> None:
    proc = subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg failed ({proc.returncode}): {proc.stderr[-1000:]}")


def _atomic_temp_path(final_path: Path) -> Path:
    final_path.parent.mkdir(parents=True, exist_ok=True)
    return final_path.with_name(f".{final_path.stem}.{uuid.uuid4().hex}.tmp{final_path.suffix}")


def extract_audio_16k_mono(
    source_path: Path,
    output_wav: Path,
    *,
    audio_stream_index: int | None = None,
    ffmpeg_bin: str = "ffmpeg",
    timeout_s: int = 1800,
) -> Path:
    """Extract selected audio stream to 16 kHz mono PCM WAV atomically."""
    tmp = _atomic_temp_path(output_wav)
    map_spec = f"0:{audio_stream_index}" if audio_stream_index is not None else "0:a:0"
    cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(source_path),
        "-map",
        map_spec,
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(tmp),
    ]
    try:
        _run_ffmpeg(cmd, timeout_s=timeout_s)
        os.replace(tmp, output_wav)
        return output_wav
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def slice_audio_chunk(
    source_wav: Path,
    chunk_wav: Path,
    *,
    start_ms: int,
    end_ms: int,
    ffmpeg_bin: str = "ffmpeg",
    timeout_s: int = 120,
) -> Path:
    """Slice a [start_ms, end_ms] chunk from an extracted 16 kHz mono WAV atomically."""
    tmp = _atomic_temp_path(chunk_wav)
    duration_s = max(0.05, (end_ms - start_ms) / 1000.0)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{start_ms / 1000.0:.3f}",
        "-t",
        f"{duration_s:.3f}",
        "-i",
        str(source_wav),
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(tmp),
    ]
    try:
        _run_ffmpeg(cmd, timeout_s=timeout_s)
        os.replace(tmp, chunk_wav)
        return chunk_wav
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def generate_proxy_mp4(
    source_path: Path,
    output_mp4: Path,
    *,
    max_height: int = 720,
    audio_stream_index: int | None = None,
    ffmpeg_bin: str = "ffmpeg",
    timeout_s: int = 3600,
) -> Path:
    """Generate browser-playable H.264/AAC +faststart proxy preserving source aspect ratio."""
    tmp = _atomic_temp_path(output_mp4)
    # Keep source orientation/aspect ratio; scale down only if height > max_height, even dims.
    scale_vf = f"scale=-2:'min({max_height},ih)'"
    cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(source_path),
        "-map",
        "0:v:0",
        "-map",
        f"0:{audio_stream_index}" if audio_stream_index is not None else "0:a:0?",
        "-vf",
        scale_vf,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "24",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(tmp),
    ]
    try:
        _run_ffmpeg(cmd, timeout_s=timeout_s)
        os.replace(tmp, output_mp4)
        return output_mp4
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def generate_waveform_json(
    wav_path: Path,
    output_json: Path,
    *,
    buckets: int = 400,
) -> Path:
    """Stream 16-bit mono WAV in fixed blocks to compute normalized peak waveform JSON."""
    tmp = _atomic_temp_path(output_json)
    peaks: list[float] = []
    with wave.open(str(wav_path), "rb") as wf:
        total_frames = wf.getnframes()
        sample_rate = wf.getframerate()
        duration_ms = int(round((total_frames / max(sample_rate, 1)) * 1000))
        bucket_frames = max(1, total_frames // max(buckets, 1))
        while True:
            raw = wf.readframes(bucket_frames)
            if not raw:
                break
            count = len(raw) // 2
            if count == 0:
                break
            samples = struct.unpack(f"<{count}h", raw[: count * 2])
            peak = max(abs(s) for s in samples) / 32768.0
            peaks.append(round(peak, 4))

    payload = {"duration_ms": duration_ms, "peaks": peaks[:buckets]}
    try:
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, output_json)
        return output_json
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def generate_thumbnails(
    source_path: Path,
    output_dir: Path,
    *,
    duration_ms: int,
    max_thumbs: int = 12,
    ffmpeg_bin: str = "ffmpeg",
    timeout_s: int = 300,
) -> list[Path]:
    """Generate sparse JPEG thumbnails along the video timeline."""
    output_dir.mkdir(parents=True, exist_ok=True)
    duration_s = max(1.0, duration_ms / 1000.0)
    interval_s = max(1.0, duration_s / max(1, max_thumbs))
    pattern = output_dir / "thumb_%04d.jpg"
    cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(source_path),
        "-vf",
        f"fps=1/{interval_s:.3f},scale=320:-2",
        "-frames:v",
        str(max_thumbs),
        "-q:v",
        "5",
        str(pattern),
    ]
    _run_ffmpeg(cmd, timeout_s=timeout_s)
    return sorted(output_dir.glob("thumb_*.jpg"))
