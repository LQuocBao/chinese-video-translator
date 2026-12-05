from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.entities import OcrObservation, SubtitleEntry, SubtitleTrack
from app.providers.fusion.matcher import FusionEntryInput, compute_fusion_matches
from app.providers.ocr.base import OCRDetection, OCROptions, OCRProvider
from app.providers.ocr.grouping import ObservationRecord, group_ocr_observations
from app.providers.subtitles.importer import parse_subtitle_file

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_ocr_temporal_grouping_and_watermark_separation() -> None:
    obs = [
        # Static watermark present on all 5 frames at top-right
        ObservationRecord("w1", 0, "某某影视", 0.95, {"x": 500, "y": 10, "w": 120, "h": 30}),
        ObservationRecord("w2", 1000, "某某影视", 0.96, {"x": 501, "y": 10, "w": 120, "h": 30}),
        ObservationRecord("w3", 2000, "某某影视", 0.94, {"x": 500, "y": 11, "w": 120, "h": 30}),
        ObservationRecord("w4", 3000, "某某影视", 0.97, {"x": 500, "y": 10, "w": 120, "h": 30}),
        ObservationRecord("w5", 4000, "某某影视", 0.95, {"x": 500, "y": 10, "w": 120, "h": 30}),
        # Transient title appearing on frames 1..2 at bottom-center
        ObservationRecord("t1", 1000, "第一章 开始", 0.91, {"x": 200, "y": 290, "w": 240, "h": 40}),
        ObservationRecord("t2", 2000, "第一章 开始", 0.93, {"x": 202, "y": 290, "w": 240, "h": 40}),
    ]
    events = group_ocr_observations(
        obs,
        total_sampled_frames=5,
        frame_interval_ms=1000,
        episode_duration_ms=5000,
    )
    assert len(events) == 2  # Never 1 subtitle per frame (7 obs -> 2 display events)

    watermarks = [e for e in events if e.is_static_watermark]
    transient = [e for e in events if not e.is_static_watermark]
    assert len(watermarks) == 1
    assert "static_watermark" in watermarks[0].flags
    assert len(watermarks[0].observation_ids) == 5

    assert len(transient) == 1
    assert transient[0].text == "第一章 开始"
    assert transient[0].start_ms == 1000
    assert transient[0].end_ms == 3000
    assert len(transient[0].observation_ids) == 2


def test_subtitle_import_utf8_gbk_and_ass() -> None:
    gbk_srt = "1\n00:00:00,500 --> 00:00:02,500\n你好世界\n".encode("gb18030")
    cues, enc = parse_subtitle_file("sample_gbk.srt", gbk_srt)
    assert enc == "gb18030"
    assert len(cues) == 1
    assert cues[0].start_ms == 500
    assert cues[0].end_ms == 2500
    assert cues[0].text == "你好世界"

    ass_raw = (
        "[Events]\nDialogue: 0,0:00:01.00,0:00:03.50,Default,,0,0,0,,{\\an8}第一行\\N第二行\n"
    ).encode()
    ass_cues, _ = parse_subtitle_file("sample.ass", ass_raw)
    assert len(ass_cues) == 1
    assert ass_cues[0].start_ms == 1000
    assert ass_cues[0].end_ms == 3500
    assert ass_cues[0].text == "第一行\n第二行"


def test_fusion_matcher_non_destructive_classification() -> None:
    audio = [
        FusionEntryInput("a1", 1000, 3000, "你好世界，欢迎收看"),
        FusionEntryInput("a2", 5000, 7000, "完全不同的句子"),
    ]
    ocr = [
        FusionEntryInput("o1", 1100, 2900, "你好世界欢迎收看"),
        FusionEntryInput("o2", 5200, 6800, "片名：江湖夜雨"),
    ]
    matches = compute_fusion_matches(audio, ocr)
    assert len(matches) == 1
    assert matches[0].audio_entry_id == "a1"
    assert matches[0].ocr_entry_id == "o1"
    assert matches[0].relation == "likely_duplicate"
    assert matches[0].similarity_score >= 0.9


def test_ocr_worker_separate_tracks_embedded_sub_and_fusion_api(
    client: TestClient,
    auth_headers: dict[str, str],
    test_settings: Settings,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ocr_worker_root = REPO_ROOT / "workers" / "ocr_worker"
    if str(ocr_worker_root) not in sys.path:
        sys.path.insert(0, str(ocr_worker_root))

    from ocr_worker.tasks.ocr import run_ocr_job_core

    fixtures_dir = REPO_ROOT / "tmp" / "fixtures"
    multi_video = fixtures_dir / "multi_audio_softsub.mp4"
    assert multi_video.is_file(), "Run scripts/make_fixtures.py first"

    test_settings.allowed_import_roots = str(fixtures_dir)
    monkeypatch.setenv("DATA_ROOT_DIR", str(test_settings.data_root_dir))
    get_settings.cache_clear()

    proj = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": "OCR & Fusion API Test", "kind": "single"},
    ).json()
    project_id = proj["id"]
    ep_id = proj["episodes"][0]["id"]

    # 1. Import video with embedded soft-sub
    imp = client.post(
        f"/api/v1/projects/{project_id}/media/import",
        headers=auth_headers,
        json={"local_path": str(multi_video)},
    )
    assert imp.status_code == 201
    sub_streams = imp.json()["metadata"]["subtitle_streams"]
    assert len(sub_streams) == 1
    sub_stream_idx = sub_streams[0]["index"]

    # 2. Extract embedded subtitle stream -> separate embedded_source track
    emb = client.post(
        f"/api/v1/projects/{project_id}/recognition/embedded-subtitles",
        headers=auth_headers,
        json={"stream_index": sub_stream_idx},
    )
    assert emb.status_code == 201
    assert emb.json()["source_kind"] == "embedded"

    # 3. Import external GBK SRT -> separate imported track
    gbk_bytes = "1\n00:00:00,500 --> 00:00:02,000\n外部导入字幕\n".encode("gb18030")
    ext_imp = client.post(
        f"/api/v1/projects/{project_id}/subtitles/import",
        headers=auth_headers,
        files={"file": ("external_gbk.srt", gbk_bytes, "application/x-subrip")},
    )
    assert ext_imp.status_code == 201
    assert ext_imp.json()["source_kind"] == "imported"

    # 4. Seed a dialogue (ASR) track so we can test Fusion against OCR
    asr_track = SubtitleTrack(
        project_id=uuid.UUID(project_id),
        episode_id=uuid.UUID(ep_id),
        track_type="dialogue",
        language="zh",
        label="Lời thoại (ASR)",
        source_kind="asr",
    )
    db_session.add(asr_track)
    db_session.flush()
    db_session.add(
        SubtitleEntry(
            track_id=asr_track.id,
            start_ms=0,
            end_ms=3500,
            source_text="你好世界 中文测试",
            source_type="audio",
            status="pending",
            flags=[],
            extra_metadata={},
            order_index=0,
            version=1,
        )
    )
    db_session.commit()

    # 5. Enqueue OCR job & execute with mock provider
    ocr_resp = client.post(
        f"/api/v1/projects/{project_id}/recognition/ocr",
        headers=auth_headers,
        json={"profile": "balanced", "roi_mode": "bottom_band"},
    )
    assert ocr_resp.status_code == 202
    ocr_job_id = uuid.UUID(ocr_resp.json()["jobs"][0]["id"])

    class MockOCRProvider(OCRProvider):
        def detect(self, frame_path: Path, options: OCROptions) -> list[OCRDetection]:
            return [
                OCRDetection(
                    text="你好世界 中文测试",
                    confidence=0.94,
                    polygon=[[100, 280], [500, 280], [500, 330], [100, 330]],
                    bbox={"x": 100.0, "y": 280.0, "w": 400.0, "h": 50.0},
                )
            ]

    ocr_out = run_ocr_job_core(
        db_session,
        ocr_job_id,
        provider=MockOCRProvider(),
        use_gpu_lock=False,
    )
    assert ocr_out["status"] == "completed"
    assert ocr_out["observations"] >= 2
    assert ocr_out["entries"] == 1  # Grouped into 1 display event!

    # Verify observations persisted in DB
    obs_rows = db_session.scalars(
        select(OcrObservation).where(OcrObservation.job_id == ocr_job_id)
    ).all()
    assert len(obs_rows) == ocr_out["observations"]

    # 6. Run Fusion -> detects likely_duplicate without deleting ASR or OCR entries
    fusion_resp = client.post(f"/api/v1/projects/{project_id}/fusion", headers=auth_headers)
    assert fusion_resp.status_code == 200
    assert fusion_resp.json()["total"] == 1
    match_id = fusion_resp.json()["items"][0]["id"]
    assert fusion_resp.json()["items"][0]["relation"] == "likely_duplicate"

    # Review match
    rev = client.patch(
        f"/api/v1/fusion-matches/{match_id}",
        headers=auth_headers,
        json={"relation": "likely_duplicate", "reviewed_by_user": True},
    )
    assert rev.status_code == 200
    assert rev.json()["reviewed_by_user"] is True

    # Summary confirms all source tracks remain separate and intact
    summary = client.get(
        f"/api/v1/projects/{project_id}/recognition/summary",
        headers=auth_headers,
    ).json()
    assert summary["dialogue_entries"] == 1
    assert summary["ocr_entries"] == 1
    assert summary["ocr_observations"] >= 2
    assert summary["embedded_or_imported_entries"] == 3
    assert summary["fusion_matches"] == 1
