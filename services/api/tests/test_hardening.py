from __future__ import annotations

import shutil
import subprocess
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.entities import Episode, MediaFile, SubtitleEntry, SubtitleTrack
from app.providers.media import export_renderer
from app.providers.media.export_renderer import RenderOptions, render_exported_video
from app.providers.subtitles.exporter import ExportEntry, render_ass

REPO_ROOT = Path(__file__).resolve().parents[3]


def _make_video(out_path: Path, *, duration_s: float = 6.0) -> None:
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
            f"color=c=darkblue:s=320x180:d={duration_s}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={duration_s}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(out_path),
        ],
        check=True,
    )


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_segmented_render_concat_and_segment_resume(tmp_path: Path) -> None:
    src = tmp_path / "long_src.mp4"
    _make_video(src, duration_s=6.0)
    fonts_dir = REPO_ROOT / "services" / "api" / "assets" / "fonts"
    ass_file = tmp_path / "sub.ass"
    ass_file.write_text(
        render_ass(
            [
                ExportEntry(start_ms=500, end_ms=1500, text="Đoạn 1"),
                ExportEntry(start_ms=2500, end_ms=3500, text="Đoạn 2"),
                ExportEntry(start_ms=4500, end_ms=5500, text="Đoạn 3"),
            ],
            display_width=320,
            display_height=180,
        ),
        encoding="utf-8-sig",
    )

    out_path = tmp_path / "out_segmented.mp4"
    res = render_exported_video(
        source_video=src,
        ass_path=ass_file,
        fonts_dir=fonts_dir,
        output_path=out_path,
        options=RenderOptions(
            burn_mode="hard",
            use_nvenc=False,
            segment_threshold_ms=3000,
            segment_duration_ms=2000,
        ),
    )
    assert out_path.is_file()
    assert not out_path.with_name(f".{out_path.stem}.segs").exists()
    assert 5700 <= res.probe.duration_ms <= 6300
    assert res.probe.display_width == 320
    assert res.probe.display_height == 180


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_cpu_fallback_when_nvenc_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    src = tmp_path / "src.mp4"
    _make_video(src, duration_s=2.0)
    fonts_dir = REPO_ROOT / "services" / "api" / "assets" / "fonts"
    ass_file = tmp_path / "sub.ass"
    ass_file.write_text(
        render_ass([ExportEntry(start_ms=100, end_ms=1500, text="Fallback CPU")]),
        encoding="utf-8-sig",
    )

    # Pretend NVENC exists even if not, and force h264_nvenc command to fail
    monkeypatch.setattr(export_renderer, "_nvenc_available", lambda _bin: True)
    real_run = subprocess.run

    def _fake_run(
        cmd: list[str], *args: object, **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        if isinstance(cmd, list) and "h264_nvenc" in cmd:
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="simulated nvenc OOM")
        return real_run(cmd, *args, **kwargs)  # type: ignore[call-overload]

    monkeypatch.setattr(export_renderer.subprocess, "run", _fake_run)

    out_path = tmp_path / "out_cpu.mp4"
    res = render_exported_video(
        source_video=src,
        ass_path=ass_file,
        fonts_dir=fonts_dir,
        output_path=out_path,
        options=RenderOptions(burn_mode="hard", use_nvenc=True),
    )
    assert res.encoder_used == "libx264"
    assert out_path.is_file()


def test_cleanup_service_removes_stale_tmp_and_preserves_source_and_exports(
    client: TestClient,
    auth_headers: dict[str, str],
    test_settings: Settings,
) -> None:
    proj_dir = test_settings.data_root_dir / "projects" / str(uuid.uuid4())
    (proj_dir / "source").mkdir(parents=True)
    (proj_dir / "exports" / "job1.segs").mkdir(parents=True)
    (proj_dir / "ocr_frames").mkdir(parents=True)

    src_file = proj_dir / "source" / "original.mp4"
    src_file.write_bytes(b"SOURCE_IMMUTABLE")
    final_export = proj_dir / "exports" / "final.mp4"
    final_export.write_bytes(b"FINAL_EXPORT")

    orphan_tmp = proj_dir / "exports" / "abc.tmp.mp4"
    orphan_tmp.write_bytes(b"TMP")
    preview_file = proj_dir / "exports" / "job1_preview.mp4"
    preview_file.write_bytes(b"PREVIEW")
    seg_file = proj_dir / "exports" / "job1.segs" / "seg_0000.mp4"
    seg_file.write_bytes(b"SEG")
    ocr_file = proj_dir / "ocr_frames" / "frame_001.png"
    ocr_file.write_bytes(b"PNG")

    res = client.post("/api/v1/system/cleanup?max_age_hours=0", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["removed_files"] >= 2
    assert data["removed_dirs"] >= 2
    assert src_file.is_file()
    assert final_export.is_file()
    assert not orphan_tmp.exists()
    assert not preview_file.exists()
    assert not seg_file.exists()
    assert not ocr_file.exists()


def test_disk_full_preflight_blocks_export_without_corrupt_file(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session: Session,
    test_settings: Settings,
) -> None:
    proj = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": "Disk Full Test", "kind": "single"},
    ).json()
    pid = uuid.UUID(proj["id"])
    ep_id = uuid.UUID(proj["episodes"][0]["id"])

    media = MediaFile(
        project_id=pid,
        episode_id=ep_id,
        role="source_video",
        original_name="vid.mp4",
        storage_key=f"projects/{pid}/source/vid.mp4",
        mime_type="video/mp4",
        size_bytes=1024,
        duration_ms=5000,
        width=640,
        height=360,
    )
    db_session.add(media)
    db_session.flush()
    ep = db_session.get(Episode, ep_id)
    assert ep is not None
    ep.source_media_id = media.id

    tr = SubtitleTrack(
        project_id=pid,
        episode_id=ep_id,
        track_type="dialogue",
        label="Lời thoại",
        source_kind="asr",
    )
    db_session.add(tr)
    db_session.flush()
    db_session.add(
        SubtitleEntry(
            track_id=tr.id,
            start_ms=100,
            end_ms=1500,
            source_text="你好",
            translated_text="Xin chào",
            source_type="asr",
            order_index=0,
        )
    )
    db_session.commit()

    # Simulate insufficient disk space (10 TB required)
    test_settings.min_free_disk_mb = 10_000_000
    resp = client.post(
        f"/api/v1/projects/{pid}/exports",
        headers=auth_headers,
        json={"selected_track_ids": [str(tr.id)], "format": "mp4"},
    )
    assert resp.status_code == 507
    assert resp.json()["error"]["code"] == "DISK_SPACE_LOW"
    exports_dir = test_settings.data_root_dir / "projects" / str(pid) / "exports"
    assert not exports_dir.exists()
