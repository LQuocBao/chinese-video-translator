from __future__ import annotations

import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.entities import Episode, MediaFile, ProcessingJob, SubtitleEntry, SubtitleTrack
from app.providers.asr.base import ASROptions, ASRProvider, ASRResult, ASRSegment
from app.providers.asr.reconcile import (
    detect_asr_flags,
    plan_audio_chunks,
    reconcile_chunk_segments,
    to_absolute_segment,
)
from app.providers.media.ffmpeg import check_disk_preflight
from app.providers.media.ffprobe import probe_media
from app.providers.media.path_escape import escape_ffmpeg_filter_path

REPO_ROOT = Path(__file__).resolve().parents[3]


def _make_video(
    out_path: Path,
    *,
    width: int = 640,
    height: int = 360,
    duration_s: int = 4,
    rot: int | None = None,
) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size={width}x{height}:rate=25:duration={duration_s}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:sample_rate=44100:duration={duration_s}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
    ]
    if rot is not None:
        raw_path = out_path.with_name(f".{out_path.stem}.raw{out_path.suffix}")
        cmd.append(str(raw_path))
        subprocess.run(cmd, check=True)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-display_rotation:v:0",
                str(rot),
                "-i",
                str(raw_path),
                "-c",
                "copy",
                str(out_path),
            ],
            check=True,
        )
        raw_path.unlink(missing_ok=True)
        return out_path
    cmd.append(str(out_path))
    subprocess.run(cmd, check=True)
    return out_path


def test_escape_ffmpeg_filter_path_windows_unicode() -> None:
    p = Path(r"D:\Video Thử Nghiệm\视频 01 [test]'s,a;b.ass")
    escaped = escape_ffmpeg_filter_path(p)
    assert escaped.endswith(r"/Video Thử Nghiệm/视频 01 \[test\]\'s\,a\;b.ass")
    assert r"\:" in escaped


def test_chunk_planning_and_boundary_reconciliation() -> None:
    chunks = plan_audio_chunks(100_000, chunk_ms=45_000, overlap_ms=3_000)
    assert chunks == [(0, 0, 45_000), (1, 42_000, 87_000), (2, 84_000, 100_000)]

    s0 = to_absolute_segment(
        chunk_index=0,
        chunk_start_ms=0,
        rel_start_s=10.0,
        rel_end_s=13.5,
        episode_duration_ms=100_000,
        text="你好，欢迎收看",
    )
    # Duplicate boundary utterance in chunk 0 and chunk 1 overlap [42s..45s]
    s_ov0 = to_absolute_segment(
        chunk_index=0,
        chunk_start_ms=0,
        rel_start_s=42.5,
        rel_end_s=44.8,
        episode_duration_ms=100_000,
        text="今天我们继续讲故事",
    )
    s_ov1 = to_absolute_segment(
        chunk_index=1,
        chunk_start_ms=42_000,
        rel_start_s=0.4,
        rel_end_s=3.0,
        episode_duration_ms=100_000,
        text="今天我们继续讲故事吧",
    )
    s2 = to_absolute_segment(
        chunk_index=1,
        chunk_start_ms=42_000,
        rel_start_s=10.0,
        rel_end_s=14.0,
        episode_duration_ms=100_000,
        text="下一段内容",
    )

    merged = reconcile_chunk_segments([s0, s_ov0, s_ov1, s2])
    assert len(merged) == 3
    assert merged[0].start_ms == 10_000
    assert merged[1].text == "今天我们继续讲故事吧"
    assert merged[1].metadata["source_chunks"] == [0, 1]
    assert merged[2].start_ms == 52_000


def test_asr_hallucination_and_low_confidence_flags() -> None:
    opts = ASROptions()
    flags = detect_asr_flags(
        "中文字幕小組",
        avg_logprob=-1.5,
        no_speech_prob=0.85,
        options=opts,
    )
    assert "low_confidence" in flags
    assert "suspected_hallucination" in flags

    loop_flags = detect_asr_flags(
        "啊啊啊啊啊啊啊啊啊啊啊啊啊啊",
        avg_logprob=-0.2,
        no_speech_prob=0.1,
        options=opts,
    )
    assert "suspected_hallucination" in loop_flags


def test_disk_preflight_blocks_when_low(tmp_path: Path) -> None:
    with pytest.raises(AppError) as exc_info:
        check_disk_preflight(tmp_path, required_mb=10_000_000_000)
    assert exc_info.value.code == "DISK_SPACE_LOW"
    assert exc_info.value.status_code == 507


def test_ffprobe_unicode_and_rotated_display_dimensions(tmp_path: Path) -> None:
    uni_video = _make_video(
        tmp_path / "Video Thử Nghiệm" / "视频 01.mp4", width=640, height=360, duration_s=3
    )
    probe = probe_media(uni_video)
    assert 2500 <= probe.duration_ms <= 3500
    assert probe.display_width == 640
    assert probe.display_height == 360
    assert len(probe.audio_streams) == 1

    rot_video = _make_video(tmp_path / "rotated.mp4", width=640, height=360, duration_s=2, rot=90)
    rot_probe = probe_media(rot_video)
    assert rot_probe.rotation_deg in (90, 270)
    assert rot_probe.display_width == 360
    assert rot_probe.display_height == 640


def test_media_import_range_stream_and_series_asr_fanout(
    client: TestClient,
    auth_headers: dict[str, str],
    test_settings: Settings,
    db_session: Session,
    tmp_path: Path,
) -> None:
    allowed_dir = tmp_path / "Allowed Import"
    disallowed_dir = tmp_path / "Outside"
    ok_video = _make_video(allowed_dir / "Video Thử Nghiệm" / "视频 01.mp4", duration_s=3)
    bad_video = _make_video(disallowed_dir / "blocked.mp4", duration_s=2)

    test_settings.allowed_import_roots = str(allowed_dir)

    # Create single project
    p = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": "Import Test", "kind": "single"},
    ).json()
    project_id = p["id"]

    # Outside allowed root -> 403 PATH_NOT_ALLOWED
    blocked = client.post(
        f"/api/v1/projects/{project_id}/media/import",
        headers=auth_headers,
        json={"local_path": str(bad_video)},
    )
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "PATH_NOT_ALLOWED"

    # Inside allowed root with Unicode path -> 201 Created
    imp = client.post(
        f"/api/v1/projects/{project_id}/media/import",
        headers=auth_headers,
        json={"local_path": str(ok_video)},
    )
    assert imp.status_code == 201
    media = imp.json()
    media_id = media["id"]
    assert media["role"] == "source_video"
    assert media["duration_ms"] >= 2500
    assert str(allowed_dir) not in imp.text  # Never leak absolute paths

    # HTTP Range 206 stream
    stream_resp = client.get(
        f"/api/v1/media/{media_id}/stream",
        headers={**auth_headers, "Range": "bytes=0-1023"},
    )
    assert stream_resp.status_code == 206
    assert stream_resp.headers["accept-ranges"] == "bytes"
    assert stream_resp.headers["content-range"].startswith("bytes 0-1023/")
    assert len(stream_resp.content) == 1024

    # Enqueue proxy & analyze jobs (202 Accepted)
    proxy_job = client.post(f"/api/v1/media/{media_id}/proxy", headers=auth_headers)
    assert proxy_job.status_code == 202
    job_id = proxy_job.json()["id"]
    events = client.get(f"/api/v1/jobs/{job_id}/events", headers=auth_headers)
    assert events.status_code == 200
    assert events.json()["total"] >= 1

    # Cancel and retry
    cancelled = client.post(f"/api/v1/jobs/{job_id}/cancel", headers=auth_headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelling"

    # Series fan-out ASR (2 episodes)
    series_proj = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": "Mini Series", "kind": "series"},
    ).json()
    sp_id = uuid.UUID(series_proj["id"])
    ep1 = Episode(project_id=sp_id, episode_index=1, label="Tập 1")
    ep2 = Episode(project_id=sp_id, episode_index=2, label="Tập 2")
    db_session.add_all([ep1, ep2])
    db_session.commit()

    for ep in (ep1, ep2):
        r = client.post(
            f"/api/v1/projects/{sp_id}/media/import",
            headers=auth_headers,
            json={"local_path": str(ok_video), "episode_id": str(ep.id)},
        )
        assert r.status_code == 201

    fanout = client.post(
        f"/api/v1/projects/{sp_id}/recognition/asr",
        headers=auth_headers,
        json={"chunk_ms": 10_000, "overlap_ms": 2_000},
    )
    assert fanout.status_code == 202
    assert fanout.json()["total"] == 2
    ep_ids = {j["episode_id"] for j in fanout.json()["jobs"]}
    assert ep_ids == {str(ep1.id), str(ep2.id)}


def test_asr_checkpoint_crash_resume_idempotent(
    client: TestClient,
    auth_headers: dict[str, str],
    test_settings: Settings,
    db_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulate a mid-job crash on chunk 1, restart, and verify zero duplicate entries."""
    asr_worker_root = REPO_ROOT / "workers" / "asr_worker"
    if str(asr_worker_root) not in sys.path:
        sys.path.insert(0, str(asr_worker_root))

    from asr_worker.tasks.asr import run_asr_job_core

    allowed_dir = tmp_path / "Allowed"
    video_12s = _make_video(allowed_dir / "long_12s.mp4", duration_s=12)
    test_settings.allowed_import_roots = str(allowed_dir)
    monkeypatch.setenv("DATA_ROOT_DIR", str(test_settings.data_root_dir))
    from app.core.config import get_settings

    get_settings.cache_clear()

    proj = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": "Resume ASR Test", "kind": "single"},
    ).json()
    imp = client.post(
        f"/api/v1/projects/{proj['id']}/media/import",
        headers=auth_headers,
        json={"local_path": str(video_12s)},
    ).json()

    asr_resp = client.post(
        f"/api/v1/projects/{proj['id']}/recognition/asr",
        headers=auth_headers,
        json={"chunk_ms": 6_000, "overlap_ms": 2_000},
    )
    assert asr_resp.status_code == 202
    job_id = uuid.UUID(asr_resp.json()["jobs"][0]["id"])

    class CrashOnceProvider(ASRProvider):
        def __init__(self) -> None:
            self.calls = 0
            self.crashed = False

        def transcribe(self, audio_path: Path, options: ASROptions) -> ASRResult:
            self.calls += 1
            if self.calls == 2 and not self.crashed:
                self.crashed = True
                raise RuntimeError("Simulated worker crash mid-job")
            # Emit boundary-overlapping text between chunk 0 [0..6s] and chunk 1 [4..10s]
            if audio_path.stem.endswith("0000"):
                segs = [
                    {
                        "start": 0.5,
                        "end": 2.5,
                        "text": "第一句话",
                        "avg_logprob": -0.2,
                        "no_speech_prob": 0.05,
                    },
                    {
                        "start": 4.2,
                        "end": 5.8,
                        "text": "跨界重复台词",
                        "avg_logprob": -0.2,
                        "no_speech_prob": 0.05,
                    },
                ]
            elif audio_path.stem.endswith("0001"):
                segs = [
                    {
                        "start": 0.2,
                        "end": 1.9,
                        "text": "跨界重复台词",
                        "avg_logprob": -0.2,
                        "no_speech_prob": 0.05,
                    },
                    {
                        "start": 3.0,
                        "end": 5.0,
                        "text": "第二段台词",
                        "avg_logprob": -0.2,
                        "no_speech_prob": 0.05,
                    },
                ]
            else:
                segs = [
                    {
                        "start": 0.5,
                        "end": 2.0,
                        "text": "结尾台词",
                        "avg_logprob": -0.2,
                        "no_speech_prob": 0.05,
                    },
                ]
            return ASRResult(
                provider_name="mock-asr",
                model_name="mock",
                compute_type="int8",
                device="cpu",
                language="zh",
                duration_ms=6000,
                segments=[
                    ASRSegment(
                        start_ms=int(s["start"] * 1000),
                        end_ms=int(s["end"] * 1000),
                        text=str(s["text"]),
                    )
                    for s in segs
                ],
                raw_payload={"segments": segs},
            )

    provider = CrashOnceProvider()
    with pytest.raises(RuntimeError, match="Simulated worker crash"):
        run_asr_job_core(db_session, job_id, provider=provider, use_gpu_lock=False)

    # Resume same job -> chunk 0 must be skipped, remaining chunks complete, 0 duplicates
    res = run_asr_job_core(db_session, job_id, provider=provider, use_gpu_lock=False)
    assert res["status"] == "completed"
    assert res["skipped_chunks"] == 1
    assert res["entries"] == 4  # Overlap duplicate between chunk 0 and chunk 1 merged!

    # Verify via API tracks & entries
    tracks = client.get(f"/api/v1/projects/{proj['id']}/tracks", headers=auth_headers).json()
    assert tracks["total"] == 1
    track_id = tracks["items"][0]["id"]
    entries = client.get(f"/api/v1/tracks/{track_id}/entries", headers=auth_headers).json()
    assert entries["total"] == 4
    texts = [e["source_text"] for e in entries["items"]]
    assert texts == ["第一句话", "跨界重复台词", "第二段台词", "结尾台词"]
    assert imp["id"] is not None
    # Verify raw ASR artifact persisted
    raw_files = db_session.scalars(
        select(MediaFile).where(
            MediaFile.project_id == uuid.UUID(proj["id"]), MediaFile.role == "asr_raw"
        )
    ).all()
    assert len(raw_files) == 1
    assert db_session.get(ProcessingJob, job_id) is not None
    assert db_session.get(SubtitleTrack, uuid.UUID(track_id)) is not None
    assert db_session.scalars(
        select(SubtitleEntry).where(SubtitleEntry.track_id == uuid.UUID(track_id))
    ).all()
