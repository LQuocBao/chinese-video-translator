from __future__ import annotations

import csv
import io
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.entities import Episode, SubtitleEntry, SubtitleTrack
from app.services.splitter import SubtitleSpan, compute_split_proposals

REPO_ROOT = Path(__file__).resolve().parents[3]


def _make_tiny_mp4(out_path: Path, *, duration_s: float = 2.0) -> None:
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
            f"color=c=black:s=320x180:d={duration_s}",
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
def test_series_folder_import_natural_order_reorder_and_relabel(
    client: TestClient,
    auth_headers: dict[str, str],
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    folder = tmp_path / "Phim Test"
    folder.mkdir(parents=True)
    base_mp4 = tmp_path / "base.mp4"
    _make_tiny_mp4(base_mp4, duration_s=1.5)
    for name in ("Tập 10.mp4", "Tập 2.mp4", "Tập 1.mp4"):
        shutil.copy2(base_mp4, folder / name)

    test_settings.allowed_import_roots = str(tmp_path)
    proj = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": "Series Natural Order", "kind": "single"},
    ).json()
    pid = proj["id"]

    imp = client.post(
        f"/api/v1/projects/{pid}/episodes/import-folder",
        headers=auth_headers,
        json={"folder_path": str(folder)},
    )
    assert imp.status_code == 200
    eps = imp.json()["episodes"]
    assert [e["label"] for e in eps] == ["Tập 1", "Tập 2", "Tập 10"]

    # Reorder and relabel
    reordered_ids = [eps[2]["id"], eps[0]["id"], eps[1]["id"]]
    ro = client.patch(
        f"/api/v1/projects/{pid}/episodes/reorder",
        headers=auth_headers,
        json={"episode_ids": reordered_ids},
    )
    assert ro.status_code == 200
    assert [e["id"] for e in ro.json()] == reordered_ids

    relab = client.patch(
        f"/api/v1/episodes/{eps[0]['id']}",
        headers=auth_headers,
        json={"label": "Tập Mở Đầu"},
    )
    assert relab.status_code == 200
    assert relab.json()["label"] == "Tập Mở Đầu"


def test_deterministic_auto_split_no_cut_subtitles_and_flags() -> None:
    spans = [
        SubtitleSpan(start_ms=1_000, end_ms=18_000),
        SubtitleSpan(start_ms=20_000, end_ms=48_000),
        SubtitleSpan(start_ms=52_000, end_ms=74_000),  # gap 74_000..76_000 near 75s target!
        SubtitleSpan(start_ms=76_000, end_ms=110_000),
        SubtitleSpan(start_ms=112_000, end_ms=145_000),
        SubtitleSpan(start_ms=148_000, end_ms=160_000),
    ]
    run1 = compute_split_proposals(
        duration_ms=165_000,
        entries=spans,
        silence_points_ms=[75_000],
        scene_cuts_ms=[75_200],
        min_ms=45_000,
        target_ms=75_000,
        max_ms=120_000,
        padding_ms=300,
    )
    run2 = compute_split_proposals(
        duration_ms=165_000,
        entries=spans,
        silence_points_ms=[75_000],
        scene_cuts_ms=[75_200],
        min_ms=45_000,
        target_ms=75_000,
        max_ms=120_000,
        padding_ms=300,
    )
    assert run1 == run2
    assert len(run1) == 2
    # Verify no cut falls inside any subtitle span
    for clip in run1:
        for sp in spans:
            assert not (sp.start_ms < clip.end_ms < sp.end_ms)
    assert run1[0].end_ms == 75_200
    assert run1[0].boundary_info["signal"] == "scene_cut"

    # Giant single entry exceeding max_ms gets flagged EXCEEDS_MAX_DURATION
    giant = compute_split_proposals(
        duration_ms=200_000,
        entries=[SubtitleSpan(start_ms=1_000, end_ms=150_000)],
        min_ms=45_000,
        target_ms=75_000,
        max_ms=120_000,
    )
    assert any("EXCEEDS_MAX_DURATION" in c.flags for c in giant)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_bulk_approve_part_label_naming_resume_skip_and_manifest(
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

    folder = tmp_path / "Series Export"
    folder.mkdir(parents=True)
    base_mp4 = tmp_path / "ep_base.mp4"
    _make_tiny_mp4(base_mp4, duration_s=6.0)
    shutil.copy2(base_mp4, folder / "Ep 1.mp4")
    shutil.copy2(base_mp4, folder / "Ep 2.mp4")

    test_settings.allowed_import_roots = str(tmp_path)
    proj = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={
            "name": "Kiếm Hiệp",
            "kind": "series",
            "rights_status": "own",
        },
    ).json()
    pid = uuid.UUID(proj["id"])
    imp = client.post(
        f"/api/v1/projects/{pid}/episodes/import-folder",
        headers=auth_headers,
        json={"folder_path": str(folder)},
    )
    assert imp.status_code == 200
    eps = imp.json()["episodes"]

    track_ids: list[str] = []
    for ep in eps:
        tr = SubtitleTrack(
            project_id=pid,
            episode_id=uuid.UUID(ep["id"]),
            track_type="dialogue",
            label="Lời thoại",
            source_kind="asr",
        )
        db_session.add(tr)
        db_session.flush()
        db_session.add(
            SubtitleEntry(
                track_id=tr.id,
                start_ms=500,
                end_ms=4500,
                source_text="你好",
                translated_text="Xin chào đại hiệp",
                source_type="asr",
                order_index=0,
            )
        )
        track_ids.append(str(tr.id))
    db_session.commit()

    split_res = client.post(
        f"/api/v1/projects/{pid}/auto-split",
        headers=auth_headers,
        json={"min_ms": 3000, "target_ms": 6000, "max_ms": 10000, "padding_ms": 200},
    )
    assert split_res.status_code == 200
    clips = split_res.json()["clips"]
    assert len(clips) == 2

    bulk = client.post(
        f"/api/v1/projects/{pid}/clips/bulk-review",
        headers=auth_headers,
        json={"clip_ids": [c["id"] for c in clips], "review_status": "approved"},
    )
    assert bulk.status_code == 200
    assert bulk.json()["updated_count"] == 2

    batch = client.post(
        f"/api/v1/projects/{pid}/exports/batch",
        headers=auth_headers,
        json={
            "clip_ids": [c["id"] for c in clips],
            "selected_track_ids": track_ids,
            "use_nvenc": False,
            "burn_part_label": True,
            "validation_ack": {"acknowledged": True},
        },
    )
    assert batch.status_code == 202
    job_ids = [uuid.UUID(j["id"]) for j in batch.json()["jobs"]]
    for jid in job_ids:
        res = worker_export.run_export_job_core(db_session, jid, use_gpu_lock=False)
        assert res["status"] == "completed"

    # Resume with skip_completed=True reuses completed jobs
    resumed = client.post(
        f"/api/v1/projects/{pid}/exports/batch",
        headers=auth_headers,
        json={
            "clip_ids": [c["id"] for c in clips],
            "selected_track_ids": track_ids,
            "use_nvenc": False,
            "skip_completed": True,
            "validation_ack": {"acknowledged": True},
        },
    )
    assert resumed.status_code == 202
    assert {uuid.UUID(j["id"]) for j in resumed.json()["jobs"]} == set(job_ids)

    # Manifest JSON & CSV match files on disk
    man_json = client.get(
        f"/api/v1/projects/{pid}/exports/manifest?format=json", headers=auth_headers
    ).json()
    assert man_json["total_files"] == 2
    for item in man_json["items"]:
        assert (test_settings.data_root_dir / item["storage_key"]).is_file()
        assert "Phần 1/1" in item["part_label"]

    man_csv = client.get(
        f"/api/v1/projects/{pid}/exports/manifest?format=csv", headers=auth_headers
    )
    assert man_csv.status_code == 200
    rows = list(csv.reader(io.StringIO(man_csv.content.decode("utf-8-sig"))))
    assert len(rows) == 3  # header + 2 clips


def test_series_22_episodes_synthetic_scale(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session: Session,
) -> None:
    proj = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": "22-Episode Scale Series", "kind": "series"},
    ).json()
    pid = uuid.UUID(proj["id"])
    ep_ids: list[uuid.UUID] = []
    for idx in range(0, 22):
        ep = Episode(
            project_id=pid,
            episode_index=idx,
            label=f"Tập {idx + 1}",
            duration_ms=180_000,
            status="ready_for_recognition",
        )
        db_session.add(ep)
        db_session.flush()
        ep_ids.append(ep.id)

    for eid in ep_ids:
        tr = SubtitleTrack(
            project_id=pid,
            episode_id=eid,
            track_type="dialogue",
            label="Lời thoại",
            source_kind="asr",
        )
        db_session.add(tr)
        db_session.flush()
        db_session.add_all(
            [
                SubtitleEntry(
                    track_id=tr.id,
                    start_ms=1_000,
                    end_ms=70_000,
                    source_text="一",
                    translated_text="Một",
                    source_type="asr",
                    order_index=0,
                ),
                SubtitleEntry(
                    track_id=tr.id,
                    start_ms=72_000,
                    end_ms=175_000,
                    source_text="二",
                    translated_text="Hai",
                    source_type="asr",
                    order_index=1,
                ),
            ]
        )
    db_session.commit()

    split_res = client.post(
        f"/api/v1/projects/{pid}/auto-split",
        headers=auth_headers,
        json={"min_ms": 45_000, "target_ms": 75_000, "max_ms": 120_000, "padding_ms": 300},
    )
    assert split_res.status_code == 200
    clips = split_res.json()["clips"]
    assert len(clips) == 44  # 22 episodes * 2 clips each

    bulk = client.post(
        f"/api/v1/projects/{pid}/clips/bulk-review",
        headers=auth_headers,
        json={"clip_ids": [c["id"] for c in clips], "review_status": "approved"},
    )
    assert bulk.status_code == 200
    assert bulk.json()["updated_count"] == 44

    st = client.get(f"/api/v1/projects/{pid}/series/status", headers=auth_headers).json()
    assert st["total_episodes"] == 22
    assert st["total_clips"] == 44
    assert st["approved_clips"] == 44
