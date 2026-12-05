from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.entities import Clip, Episode, Project, SubtitleEntry, SubtitleTrack
from tests.conftest import run_alembic


def test_project_crud_and_single_auto_episode(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    # Create single project -> auto-creates Episode 1
    resp = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={
            "name": "Phim Ngắn Tiếng Trung — 第1集",
            "description": "Dự án thử nghiệm",
            "kind": "single",
            "rights_status": "own",
            "rights_note": "Tự quay",
        },
    )
    assert resp.status_code == 201
    created = resp.json()
    project_id = created["id"]
    assert created["kind"] == "single"
    assert created["rights_status"] == "own"
    assert len(created["episodes"]) == 1
    assert created["episodes"][0]["episode_index"] == 1

    # List projects
    list_resp = client.get("/api/v1/projects", headers=auth_headers)
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    # Update project
    patch_resp = client.patch(
        f"/api/v1/projects/{project_id}",
        headers=auth_headers,
        json={"name": "Phim Đã Đổi Tên", "rights_status": "licensed"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["name"] == "Phim Đã Đổi Tên"
    assert patch_resp.json()["rights_status"] == "licensed"

    # Default DELETE archives (soft-delete)
    del_resp = client.delete(f"/api/v1/projects/{project_id}", headers=auth_headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["action"] == "archived"
    assert del_resp.json()["archived_at"] is not None

    # Hidden from default list, visible with include_archived=true
    assert client.get("/api/v1/projects", headers=auth_headers).json()["total"] == 0
    assert (
        client.get("/api/v1/projects?include_archived=true", headers=auth_headers).json()["total"]
        == 1
    )

    # Permanent delete requires explicit confirmation
    bad_perm = client.delete(f"/api/v1/projects/{project_id}?permanent=true", headers=auth_headers)
    assert bad_perm.status_code == 422

    ok_perm = client.delete(
        f"/api/v1/projects/{project_id}?permanent=true&confirm_permanent=true",
        headers=auth_headers,
    )
    assert ok_perm.status_code == 200
    assert ok_perm.json()["action"] == "deleted"


def test_db_time_range_constraints_and_alembic_downgrade(
    db_session: Session,
    test_db_url: str,
) -> None:
    project = Project(name="Constraint Check", kind="series")
    db_session.add(project)
    db_session.flush()

    ep = Episode(project_id=project.id, episode_index=1, label="Tập 1")
    db_session.add(ep)
    db_session.flush()

    track = SubtitleTrack(
        project_id=project.id,
        episode_id=ep.id,
        track_type="dialogue",
        label="Dialogue",
        source_kind="asr",
    )
    db_session.add(track)
    db_session.flush()

    # Invalid subtitle entry (end_ms <= start_ms) must fail DB check constraint
    bad_entry = SubtitleEntry(
        track_id=track.id,
        start_ms=2000,
        end_ms=1000,
        source_type="audio",
    )
    db_session.add(bad_entry)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Invalid clip (start_ms < 0) must fail DB check constraint
    project2 = Project(name="Clip Check", kind="single")
    db_session.add(project2)
    db_session.flush()
    ep2 = Episode(project_id=project2.id, episode_index=1, label="Tập 1")
    db_session.add(ep2)
    db_session.flush()
    bad_clip = Clip(
        project_id=project2.id,
        episode_id=ep2.id,
        name="Clip 1",
        start_ms=-10,
        end_ms=1000,
    )
    db_session.add(bad_clip)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Verify Alembic downgrade base -> upgrade head cleanly
    run_alembic(test_db_url, "downgrade", "base")
    run_alembic(test_db_url, "upgrade", "head")
