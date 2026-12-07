from __future__ import annotations

import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.entities import ExportJob, SubtitleEntry, SubtitleTrack
from app.providers.media.export_renderer import (
    RegionMask,
    RenderOptions,
    build_video_filter_graph,
    compute_target_display_dimensions,
    render_exported_video,
)
from app.providers.media.ffprobe import probe_media
from app.providers.subtitles.exporter import (
    ExportEntry,
    rebase_entries_for_clip,
    render_ass,
)

REPO_ROOT = Path(__file__).resolve().parents[3]


def _make_synthetic_video(
    out_path: Path,
    *,
    width: int,
    height: int,
    sar: str = "1:1",
    rotation: int | None = None,
    duration_s: float = 3.0,
) -> None:
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"color=c=navy:s={width}x{height}:d={duration_s}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={duration_s}",
        "-vf",
        f"setsar={sar.replace(':', '/')}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(out_path),
    ]
    subprocess.run(cmd, check=True)
    if rotation is not None:
        rot_path = out_path.with_name(f"rot_{out_path.name}")
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-display_rotation",
                str(rotation),
                "-i",
                str(out_path),
                "-c",
                "copy",
                str(rot_path),
            ],
            check=True,
        )
        rot_path.replace(out_path)


def test_presets_seeding_and_readonly_builtin_guard(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    exp_res = client.get("/api/v1/export-presets", headers=auth_headers)
    assert exp_res.status_code == 200
    exp_presets = exp_res.json()
    keys = {p["settings"].get("key") for p in exp_presets}
    assert {
        "source_quality",
        "generic_social",
        "tiktok",
        "youtube_shorts",
        "facebook_reels",
        "telegram",
        "x_twitter",
    }.issubset(keys)

    tiktok = next(p for p in exp_presets if p["settings"].get("key") == "tiktok")
    assert tiktok["scope"] == "builtin"
    assert tiktok["verified_on"] == "2026-12-07"
    assert "TikTok" in (tiktok["source_note"] or "")

    # Built-in preset cannot be edited or deleted
    patch_res = client.patch(
        f"/api/v1/export-presets/{tiktok['id']}",
        headers=auth_headers,
        json={"name": "Hacked"},
    )
    assert patch_res.status_code == 403

    # User preset can be created, updated, and deleted
    created = client.post(
        "/api/v1/export-presets",
        headers=auth_headers,
        json={"name": "My TikTok Copy", "settings": {"key": "custom", "crf": 19}},
    )
    assert created.status_code == 201
    uid = created.json()["id"]
    assert (
        client.patch(
            f"/api/v1/export-presets/{uid}",
            headers=auth_headers,
            json={"name": "My TikTok v2"},
        ).status_code
        == 200
    )
    assert client.delete(f"/api/v1/export-presets/{uid}", headers=auth_headers).status_code == 204

    sty_res = client.get("/api/v1/style-presets", headers=auth_headers)
    assert sty_res.status_code == 200
    assert len(sty_res.json()) >= 4


def test_clip_boundary_protection_auto_snap_and_subtitle_rebasing(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session: Session,
) -> None:
    proj = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": "Clip Boundary Test", "kind": "single"},
    ).json()
    pid = uuid.UUID(proj["id"])
    ep_id = uuid.UUID(proj["episodes"][0]["id"])

    track = SubtitleTrack(
        project_id=pid,
        episode_id=ep_id,
        track_type="dialogue",
        label="Lời thoại",
        source_kind="asr",
    )
    db_session.add(track)
    db_session.flush()
    db_session.add_all(
        [
            SubtitleEntry(
                track_id=track.id,
                start_ms=1000,
                end_ms=3000,
                source_text="你好",
                translated_text="Xin chào",
                source_type="asr",
                order_index=0,
            ),
            SubtitleEntry(
                track_id=track.id,
                start_ms=4000,
                end_ms=7000,
                source_text="再见",
                translated_text="Tạm biệt",
                source_type="asr",
                order_index=1,
            ),
        ]
    )
    db_session.commit()

    # Cutting through [1000..3000] without auto_snap is rejected
    bad = client.post(
        f"/api/v1/projects/{pid}/clips",
        headers=auth_headers,
        json={"name": "Bad Cut", "start_ms": 2000, "end_ms": 5000, "auto_snap_subtitles": False},
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "CLIP_CUTS_SUBTITLE"

    # With auto_snap_subtitles=True, boundaries snap cleanly to [1000..7000]
    snapped = client.post(
        f"/api/v1/projects/{pid}/clips",
        headers=auth_headers,
        json={"name": "Snapped Cut", "start_ms": 2000, "end_ms": 5000, "auto_snap_subtitles": True},
    )
    assert snapped.status_code == 201
    data = snapped.json()
    assert data["start_ms"] == 1000
    assert data["end_ms"] == 7000
    assert data["boundary_info"]["snapped"] is True

    # Pure re-basing & partial trim check
    rebased = rebase_entries_for_clip(
        [
            ExportEntry(start_ms=500, end_ms=1500, text="A"),
            ExportEntry(start_ms=2000, end_ms=3500, text="B"),
            ExportEntry(start_ms=5000, end_ms=6000, text="C"),
        ],
        clip_start_ms=1000,
        clip_end_ms=4000,
    )
    assert [(e.start_ms, e.end_ms, e.text) for e in rebased] == [
        (0, 500, "A"),
        (1000, 2500, "B"),
    ]


def test_orientation_aware_sizing_and_cover_region_filtergraph(tmp_path: Path) -> None:
    ass_path = tmp_path / "sub.ass"
    fonts_dir = REPO_ROOT / "services" / "api" / "assets" / "fonts"
    entries = [ExportEntry(start_ms=0, end_ms=2000, text="Xin chào Việt Nam")]

    ass_landscape = render_ass(entries, display_width=1920, display_height=1080)
    ass_portrait = render_ass(entries, display_width=1080, display_height=1920)
    assert "PlayResX: 1920" in ass_landscape
    assert "PlayResX: 1080" in ass_portrait
    # Both use min(w,h)=1080 as reference so portrait does not get ~2x oversized font
    assert "Style: Dialogue,Noto Sans,52," in ass_landscape
    assert "Style: Dialogue,Noto Sans,52," in ass_portrait

    # Proportional scaling preserves aspect ratio (D-016)
    assert compute_target_display_dimensions(1920, 1080, 1280, 1280) == (1280, 720)
    assert compute_target_display_dimensions(1080, 1920, 720, 1280) == (720, 1280)

    # Filtergraph with blur + brand_strip + time ranges uses filter_complex
    flag, spec = build_video_filter_graph(
        ass_path=ass_path,
        fonts_dir=fonts_dir,
        display_w=1080,
        display_h=1920,
        target_w=1080,
        target_h=1920,
        sar="1:1",
        original_subtitle_mode="cover_region",
        region_masks=[
            RegionMask(x=0.1, y=0.8, w=0.8, h=0.1, fill="blur", start_ms=500, end_ms=2500),
            RegionMask(x=0.0, y=0.0, w=1.0, h=0.08, fill="brand_strip", color="navy"),
        ],
    )
    assert flag == "-filter_complex"
    assert "boxblur=" in spec
    assert "between(t,0.500,2.500)" in spec
    assert "drawbox=" in spec


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_geometry_orientation_sar_and_batch_export_pipeline(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session: Session,
    test_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    worker_root = REPO_ROOT / "workers" / "video_worker"
    if str(worker_root) not in sys.path:
        sys.path.insert(0, str(worker_root))
    import video_worker.tasks.export as worker_export

    monkeypatch.setattr(worker_export, "get_settings", lambda: test_settings)
    run_export_job_core = worker_export.run_export_job_core

    fonts_dir = REPO_ROOT / "services" / "api" / "assets" / "fonts"

    # 1. Verify geometry preservation across portrait, square, rotated portrait, and non-square SAR
    variants = [
        ("landscape.mp4", 640, 360, "1:1", None, (640, 360)),
        ("portrait.mp4", 360, 640, "1:1", None, (360, 640)),
        ("square.mp4", 480, 480, "1:1", None, (480, 480)),
        ("rotated_portrait.mp4", 640, 360, "1:1", 90, (360, 640)),
        ("non_square_sar.mp4", 480, 360, "4:3", None, (640, 360)),
    ]
    ass_file = tmp_path / "sample.ass"
    for fname, w, h, sar, rot, (exp_w, exp_h) in variants:
        src = tmp_path / fname
        out = tmp_path / f"out_{fname}"
        _make_synthetic_video(src, width=w, height=h, sar=sar, rotation=rot, duration_s=2.5)
        ass_file.write_text(
            render_ass(
                [ExportEntry(start_ms=200, end_ms=1800, text="Kiểm tra hình học")],
                display_width=exp_w,
                display_height=exp_h,
            ),
            encoding="utf-8-sig",
        )
        res = render_exported_video(
            source_video=src,
            ass_path=ass_file,
            fonts_dir=fonts_dir,
            output_path=out,
            options=RenderOptions(
                burn_mode="hard",
                original_subtitle_mode="cover_region",
                region_masks=[
                    RegionMask(x=0.1, y=0.78, w=0.8, h=0.12, fill="blur", start_ms=0, end_ms=1500)
                ],
                use_nvenc=False,
                clip_start_ms=200,
                clip_end_ms=2200,
            ),
        )
        assert res.probe.display_width == exp_w
        assert res.probe.display_height == exp_h
        if res.probe.video_duration_ms is not None and res.probe.audio_duration_ms is not None:
            assert abs(res.probe.video_duration_ms - res.probe.audio_duration_ms) <= 150

    # 2. Full API flow: import -> clip -> validate -> batch export -> post_metadata
    landscape_src = tmp_path / "landscape.mp4"
    proj = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": "Batch Publish Test", "kind": "single", "rights_status": "own"},
    ).json()
    pid = uuid.UUID(proj["id"])
    ep_id = uuid.UUID(proj["episodes"][0]["id"])

    test_settings.allowed_import_roots = str(tmp_path)
    imp = client.post(
        f"/api/v1/projects/{pid}/media/import",
        headers=auth_headers,
        json={"local_path": str(landscape_src)},
    )
    assert imp.status_code == 201

    track = SubtitleTrack(
        project_id=pid,
        episode_id=ep_id,
        track_type="dialogue",
        label="Lời thoại",
        source_kind="asr",
    )
    db_session.add(track)
    db_session.flush()
    db_session.add(
        SubtitleEntry(
            track_id=track.id,
            start_ms=300,
            end_ms=1800,
            source_text="测试",
            translated_text="Thử nghiệm",
            source_type="asr",
            order_index=0,
        )
    )
    db_session.commit()

    clip = client.post(
        f"/api/v1/projects/{pid}/clips",
        headers=auth_headers,
        json={"name": "Clip 1", "start_ms": 0, "end_ms": 2200, "review_status": "proposed"},
    ).json()

    tiktok_preset = next(
        p
        for p in client.get("/api/v1/export-presets", headers=auth_headers).json()
        if p["settings"].get("key") == "tiktok"
    )

    # Proposed clip is blocked by validation gate
    val_blocked = client.post(
        f"/api/v1/projects/{pid}/exports/validate",
        headers=auth_headers,
        json={
            "clip_ids": [clip["id"]],
            "selected_track_ids": [str(track.id)],
            "preset_id": tiktok_preset["id"],
        },
    ).json()
    assert val_blocked["valid"] is False
    assert any(b["code"] == "CLIP_NOT_APPROVED" for b in val_blocked["blockers"])

    # Approve clip -> blocker cleared, ORIENTATION_MISMATCH warning remains
    client.patch(
        f"/api/v1/clips/{clip['id']}",
        headers=auth_headers,
        json={"review_status": "approved"},
    )
    val_warn = client.post(
        f"/api/v1/projects/{pid}/exports/validate",
        headers=auth_headers,
        json={
            "clip_ids": [clip["id"]],
            "selected_track_ids": [str(track.id)],
            "preset_id": tiktok_preset["id"],
        },
    ).json()
    assert val_warn["valid"] is True
    assert any(w["code"] == "ORIENTATION_MISMATCH" for w in val_warn["warnings"])

    # Batch export without validation_ack fails with 409
    no_ack = client.post(
        f"/api/v1/projects/{pid}/exports/batch",
        headers=auth_headers,
        json={
            "clip_ids": [clip["id"]],
            "selected_track_ids": [str(track.id)],
            "preset_id": tiktok_preset["id"],
            "use_nvenc": False,
        },
    )
    assert no_ack.status_code == 409

    # Batch export with validation_ack succeeds and renders cleanly
    batch = client.post(
        f"/api/v1/projects/{pid}/exports/batch",
        headers=auth_headers,
        json={
            "clip_ids": [clip["id"]],
            "selected_track_ids": [str(track.id)],
            "preset_id": tiktok_preset["id"],
            "use_nvenc": False,
            "validation_ack": {"acknowledged": True},
        },
    )
    assert batch.status_code == 202
    batch_data = batch.json()
    job_id = uuid.UUID(batch_data["jobs"][0]["id"])
    res = run_export_job_core(db_session, job_id, use_gpu_lock=False)
    assert res["status"] == "completed"

    batch_status = client.get(
        f"/api/v1/export-batches/{batch_data['batch_id']}", headers=auth_headers
    ).json()
    assert batch_status["completed"] == 1
    job_row = db_session.get(ExportJob, job_id)
    assert job_row is not None and job_row.output_media_file_id is not None

    out_dl = client.get(f"/api/v1/exports/{job_id}/download", headers=auth_headers)
    assert out_dl.status_code == 200
    tmp_dl = tmp_path / "downloaded_clip.mp4"
    tmp_dl.write_bytes(out_dl.content)
    dl_probe = probe_media(tmp_dl, ffprobe_bin=get_settings().ffprobe_bin)
    assert dl_probe.display_width == 640 and dl_probe.display_height == 360

    # Post metadata suggest + upsert
    suggest = client.post(
        f"/api/v1/projects/{pid}/post-metadata/suggest",
        headers=auth_headers,
        json={"clip_id": clip["id"], "platform_label": "tiktok"},
    )
    assert suggest.status_code == 200
    sdata = suggest.json()
    assert "Thử nghiệm" in sdata["description"]
    upserted = client.post(
        f"/api/v1/projects/{pid}/post-metadata",
        headers=auth_headers,
        json={
            "clip_id": clip["id"],
            "platform_label": "tiktok",
            "title": sdata["title"],
            "description": sdata["description"],
            "hashtags": sdata["hashtags"],
            "status": "ready",
        },
    )
    assert upserted.status_code == 200
    assert len(
        client.get(f"/api/v1/projects/{pid}/post-metadata", headers=auth_headers).json()
    ) == 1
