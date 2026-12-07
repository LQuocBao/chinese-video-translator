from __future__ import annotations

import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.entities import SubtitleEntry, SubtitleTrack
from app.providers.media.ffprobe import probe_media
from app.providers.subtitles.exporter import ExportEntry, render_ass, render_srt

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_editor_if_match_split_merge_bulk_and_undo_restore(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session: Session,
) -> None:
    proj = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": "Editor Test", "kind": "single"},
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
    db_session.commit()

    # Create 1 entry via API
    e1 = client.post(
        f"/api/v1/tracks/{track.id}/entries",
        headers=auth_headers,
        json={
            "start_ms": 1000,
            "end_ms": 5000,
            "source_text": "你好世界",
            "translated_text": "Xin chào thế giới",
        },
    ).json()
    e1_id = e1["id"]
    assert e1["version"] == 1

    # Wrong If-Match -> 409 VERSION_CONFLICT
    conflict = client.patch(
        f"/api/v1/entries/{e1_id}",
        headers={**auth_headers, "If-Match": "99"},
        json={"translated_text": "Sửa sai version"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "VERSION_CONFLICT"

    # Valid If-Match -> version increments
    patched = client.patch(
        f"/api/v1/entries/{e1_id}",
        headers={**auth_headers, "If-Match": "1"},
        json={"translated_text": "Xin chào Việt Nam"},
    )
    assert patched.status_code == 200
    assert patched.json()["version"] == 2

    # Split at 3000ms
    split_resp = client.post(
        f"/api/v1/entries/{e1_id}/split",
        headers=auth_headers,
        json={
            "split_at_ms": 3000,
            "first_translated_text": "Xin chào",
            "second_translated_text": "Việt Nam",
        },
    )
    assert split_resp.status_code == 200
    first = split_resp.json()["first"]
    second = split_resp.json()["second"]
    assert first["end_ms"] == 3000
    assert second["start_ms"] == 3000

    # Bulk shift +500ms & find/replace
    bulk = client.post(
        f"/api/v1/tracks/{track.id}/entries/bulk",
        headers=auth_headers,
        json={"shift_ms": 500, "find_text": "Việt Nam", "replace_text": "Sài Gòn"},
    )
    assert bulk.status_code == 200
    assert bulk.json()["updated_count"] == 2

    # Merge back
    merged = client.post(
        f"/api/v1/entries/{first['id']}/merge",
        headers=auth_headers,
        json={"other_entry_id": second["id"]},
    )
    assert merged.status_code == 200
    assert merged.json()["start_ms"] == 1500
    assert merged.json()["end_ms"] == 5500
    assert "Sài Gòn" in merged.json()["translated_text"]

    # Soft delete + restore (undo)
    ver = merged.json()["version"]
    deleted = client.delete(
        f"/api/v1/entries/{first['id']}",
        headers={**auth_headers, "If-Match": str(ver)},
    )
    assert deleted.status_code == 200
    restored = client.patch(
        f"/api/v1/entries/{first['id']}",
        headers={**auth_headers, "If-Match": str(deleted.json()["version"])},
        json={"restore": True},
    )
    assert restored.status_code == 200


def test_srt_ass_vietnamese_diacritics_and_portrait_playres() -> None:
    entries = [
        ExportEntry(1000, 3500, "Đặng Văn Trường — ă â đ ê ô ơ ư ệ ử ỹ", "dialogue"),
        ExportEntry(1200, 3000, "Tập 1: Khởi đầu", "on_screen_text"),
    ]
    srt = render_srt(entries)
    assert "00:00:01,000 --> 00:00:03,500" in srt
    assert "Đặng Văn Trường — ă â đ ê ô ơ ư ệ ử ỹ" in srt

    ass = render_ass(entries, display_width=720, display_height=1280)
    assert "PlayResX: 720" in ass
    assert "PlayResY: 1280" in ass
    assert "Style: Dialogue,Noto Sans" in ass
    assert "Style: OnScreen,Noto Sans" in ass
    assert "Đặng Văn Trường" in ass


def test_export_mp4_hard_soft_preview_and_orientation_verification(
    client: TestClient,
    auth_headers: dict[str, str],
    test_settings: Settings,
    db_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vw_root = REPO_ROOT / "workers" / "video_worker"
    if str(vw_root) not in sys.path:
        sys.path.insert(0, str(vw_root))
    from video_worker.tasks.export import run_export_job_core

    fixtures_dir = REPO_ROOT / "tmp" / "fixtures"
    uni_video = fixtures_dir / "Video Thử Nghiệm" / "视频 01.mp4"
    rot_video = fixtures_dir / "rotated_portrait.mp4"
    assert uni_video.is_file() and rot_video.is_file(), "Run scripts/make_fixtures.py first"

    test_settings.allowed_import_roots = str(fixtures_dir)
    monkeypatch.setenv("DATA_ROOT_DIR", str(test_settings.data_root_dir))
    get_settings.cache_clear()

    # --- Case 1: Landscape Unicode -> SRT, ASS, Hard MP4, Soft MP4, Preview ---
    proj = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": "Export Unicode MP4", "kind": "single"},
    ).json()
    pid = proj["id"]
    ep_id = proj["episodes"][0]["id"]

    imp = client.post(
        f"/api/v1/projects/{pid}/media/import",
        headers=auth_headers,
        json={"local_path": str(uni_video)},
    ).json()

    # Orientation mismatch guard (D-016)
    mismatch = client.post(
        f"/api/v1/projects/{pid}/exports",
        headers=auth_headers,
        json={
            "selected_track_ids": [str(uuid.uuid4())],
            "format": "mp4",
            "requested_aspect_ratio": "9:16",
        },
    )
    # Track check runs first or orientation check; create real track to test ORIENTATION_MISMATCH
    track = SubtitleTrack(
        project_id=uuid.UUID(pid),
        episode_id=uuid.UUID(ep_id),
        track_type="dialogue",
        label="Lời thoại",
        source_kind="asr",
    )
    db_session.add(track)
    db_session.flush()
    db_session.add(
        SubtitleEntry(
            track_id=track.id,
            start_ms=500,
            end_ms=4200,
            source_text="你好世界",
            translated_text="Xin chào! Tiếng Việt: ă â đ ê ô ơ ư ệ ử ỹ",
            source_type="audio",
            status="translated",
            flags=[],
            extra_metadata={},
            order_index=0,
            version=1,
        )
    )
    db_session.commit()

    mismatch = client.post(
        f"/api/v1/projects/{pid}/exports",
        headers=auth_headers,
        json={
            "selected_track_ids": [str(track.id)],
            "format": "mp4",
            "requested_aspect_ratio": "9:16",
        },
    )
    assert mismatch.status_code == 409
    assert mismatch.json()["error"]["code"] == "ORIENTATION_MISMATCH"

    # SRT & ASS immediate export
    srt_exp = client.post(
        f"/api/v1/projects/{pid}/exports",
        headers=auth_headers,
        json={"selected_track_ids": [str(track.id)], "format": "srt"},
    )
    assert srt_exp.status_code == 202
    assert srt_exp.json()["status"] == "completed"
    dl_srt = client.get(f"/api/v1/exports/{srt_exp.json()['id']}/download", headers=auth_headers)
    assert dl_srt.status_code == 200
    assert "Tiếng Việt" in dl_srt.text

    # Hard-sub MP4 with cover_region + disable_embedded
    hard_exp = client.post(
        f"/api/v1/projects/{pid}/exports",
        headers=auth_headers,
        json={
            "selected_track_ids": [str(track.id)],
            "format": "mp4",
            "burn_mode": "hard",
            "original_subtitle_mode": "cover_region",
            "region_masks": [{"x": 0.1, "y": 0.8, "w": 0.8, "h": 0.15, "fill": "solid"}],
            "use_nvenc": False,
        },
    ).json()
    res_hard = run_export_job_core(db_session, uuid.UUID(hard_exp["id"]), use_gpu_lock=False)
    assert res_hard["status"] == "completed"

    dl_mp4 = client.get(f"/api/v1/exports/{hard_exp['id']}/download", headers=auth_headers)
    assert dl_mp4.status_code == 200
    out_mp4 = tmp_path / "verify_hard.mp4"
    out_mp4.write_bytes(dl_mp4.content)
    out_probe = probe_media(out_mp4)
    assert out_probe.display_width == 640
    assert out_probe.display_height == 360
    assert out_probe.audio_codec == "aac"
    assert abs(out_probe.duration_ms - imp["duration_ms"]) <= 300

    # Extract sample frame at t=2.0s per verify-export-output skill
    frame_png = tmp_path / "verify_frame.png"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            "2.0",
            "-i",
            str(out_mp4),
            "-frames:v",
            "1",
            str(frame_png),
        ],
        check=True,
    )
    assert frame_png.is_file() and frame_png.stat().st_size > 1000

    # Soft-mux MP4 export
    soft_exp = client.post(
        f"/api/v1/projects/{pid}/exports",
        headers=auth_headers,
        json={
            "selected_track_ids": [str(track.id)],
            "format": "mp4",
            "burn_mode": "soft_mux",
        },
    ).json()
    res_soft = run_export_job_core(db_session, uuid.UUID(soft_exp["id"]), use_gpu_lock=False)
    assert res_soft["status"] == "completed"
    assert res_soft["encoder"] == "copy"

    # Preview 3s render
    prev_exp = client.post(
        f"/api/v1/projects/{pid}/exports/preview",
        headers=auth_headers,
        json={
            "selected_track_ids": [str(track.id)],
            "start_ms": 1000,
            "duration_ms": 2000,
            "use_nvenc": False,
        },
    ).json()
    res_prev = run_export_job_core(db_session, uuid.UUID(prev_exp["id"]), use_gpu_lock=False)
    assert res_prev["status"] == "completed"
    assert 1500 <= res_prev["duration_ms"] <= 2600

    # --- Case 2: Rotated portrait fixture preserves portrait display geometry ---
    proj_rot = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": "Rotated Portrait", "kind": "single"},
    ).json()
    rpid = proj_rot["id"]
    rep_id = proj_rot["episodes"][0]["id"]
    client.post(
        f"/api/v1/projects/{rpid}/media/import",
        headers=auth_headers,
        json={"local_path": str(rot_video)},
    )
    rtrack = SubtitleTrack(
        project_id=uuid.UUID(rpid),
        episode_id=uuid.UUID(rep_id),
        track_type="dialogue",
        label="Dọc",
        source_kind="asr",
    )
    db_session.add(rtrack)
    db_session.flush()
    db_session.add(
        SubtitleEntry(
            track_id=rtrack.id,
            start_ms=200,
            end_ms=2500,
            source_text="竖屏测试",
            translated_text="Kiểm tra video dọc",
            source_type="audio",
            status="translated",
            flags=[],
            extra_metadata={},
            order_index=0,
            version=1,
        )
    )
    db_session.commit()

    rot_exp = client.post(
        f"/api/v1/projects/{rpid}/exports",
        headers=auth_headers,
        json={
            "selected_track_ids": [str(rtrack.id)],
            "format": "mp4",
            "burn_mode": "hard",
            "use_nvenc": False,
        },
    ).json()
    res_rot = run_export_job_core(db_session, uuid.UUID(rot_exp["id"]), use_gpu_lock=False)
    assert res_rot["status"] == "completed"
    dl_rot = client.get(f"/api/v1/exports/{rot_exp['id']}/download", headers=auth_headers)
    rot_out = tmp_path / "verify_rot.mp4"
    rot_out.write_bytes(dl_rot.content)
    rot_probe = probe_media(rot_out)
    assert (rot_probe.display_width or 0) < (rot_probe.display_height or 0)
