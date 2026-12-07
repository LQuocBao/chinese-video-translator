from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
API_ROOT = REPO_ROOT / "services" / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.providers.asr.reconcile import plan_audio_chunks  # noqa: E402
from app.providers.media.export_renderer import (  # noqa: E402
    RenderOptions,
    render_exported_video,
)
from app.providers.media.ffprobe import probe_media  # noqa: E402
from app.providers.subtitles.exporter import ExportEntry, render_ass  # noqa: E402


def _query_gpu_vram_mib() -> int | None:
    try:
        proc = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return int(proc.stdout.strip().splitlines()[0])
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def main() -> None:
    tracemalloc.start()
    two_hours_ms = 7_200_000
    fonts_dir = API_ROOT / "assets" / "fonts"

    # 1. ASR Chunk Planning for 2h (7,200,000 ms)
    t0 = time.perf_counter()
    chunks = plan_audio_chunks(two_hours_ms, chunk_ms=300_000, overlap_ms=5_000)
    t_chunk = time.perf_counter() - t0

    # 2. Render 2,000 ASS subtitle entries (2h dialogue)
    entries = [
        ExportEntry(
            start_ms=i * 3500 + 200,
            end_ms=i * 3500 + 3200,
            text=f"Câu thoại số {i + 1}: Kiểm tra hiệu năng phụ đề tiếng Việt cho video dài 2 giờ.",
        )
        for i in range(2000)
    ]
    t0 = time.perf_counter()
    ass_text = render_ass(entries, display_width=1920, display_height=1080)
    t_ass = time.perf_counter() - t0

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        src = tmp / "sample_60s_1080p.mp4"
        ass_file = tmp / "sub.ass"
        ass_file.write_text(ass_text, encoding="utf-8-sig")

        # Generate 30s 1080p synthetic clip (fast testsrc2)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=1920x1080:rate=30:duration=30",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=30",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                str(src),
            ],
            check=True,
        )

        t0 = time.perf_counter()
        probe = probe_media(src)
        t_probe = time.perf_counter() - t0

        # 3. Single render (30s 1080p)
        vram_before = _query_gpu_vram_mib()
        t0 = time.perf_counter()
        res_single = render_exported_video(
            source_video=src,
            ass_path=ass_file,
            fonts_dir=fonts_dir,
            output_path=tmp / "out_single.mp4",
            options=RenderOptions(burn_mode="hard", use_nvenc=True, segment_threshold_ms=10**9),
        )
        t_single = time.perf_counter() - t0
        vram_after_single = _query_gpu_vram_mib()

        # 4. Segmented + Concat render (3x 10s segments -> concat)
        t0 = time.perf_counter()
        res_seg = render_exported_video(
            source_video=src,
            ass_path=ass_file,
            fonts_dir=fonts_dir,
            output_path=tmp / "out_segmented.mp4",
            options=RenderOptions(
                burn_mode="hard",
                use_nvenc=True,
                segment_threshold_ms=15_000,
                segment_duration_ms=10_000,
            ),
        )
        t_seg = time.perf_counter() - t0

    _, peak_py_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    report = {
        "two_hour_chunk_count": len(chunks),
        "chunk_plan_ms": round(t_chunk * 1000, 2),
        "ass_2000_entries_ms": round(t_ass * 1000, 2),
        "ffprobe_ms": round(t_probe * 1000, 2),
        "single_30s_1080p_s": round(t_single, 2),
        "single_encoder": res_single.encoder_used,
        "segmented_30s_1080p_s": round(t_seg, 2),
        "segmented_encoder": res_seg.encoder_used,
        "segmented_duration_ms": res_seg.probe.duration_ms,
        "source_duration_ms": probe.duration_ms,
        "peak_python_heap_mib": round(peak_py_bytes / (1024 * 1024), 2),
        "gpu_vram_before_mib": vram_before,
        "gpu_vram_after_single_mib": vram_after_single,
        "projected_2h_single_min": round((t_single * 240) / 60, 1),
        "projected_2h_segmented_min": round((t_seg * 240) / 60, 1),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
