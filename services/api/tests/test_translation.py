from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.entities import (
    Episode,
    SubtitleEntry,
    SubtitleEntryVersion,
    SubtitleTrack,
    TranslationMemory,
)
from app.providers.subtitles.qa_flags import compute_entry_qa_flags
from app.providers.translation.base import (
    ProviderHealth,
    TranslatedSegmentOutput,
    TranslationProvider,
    TranslationRequest,
    TranslationResponse,
    TranslationSegmentInput,
)
from app.providers.translation.validator import validate_translation_batch_output
from app.schemas.translation import RetranslateEntryRequest, TranslateTrackRequest
from app.services.translation import TranslationService


def test_validator_catches_missing_extra_and_duplicate_ids() -> None:
    expected = [
        TranslationSegmentInput("id-1", "你好", 0, 1500, "dialogue"),
        TranslationSegmentInput("id-2", "再见", 1600, 3000, "dialogue"),
    ]

    # Missing id-2
    with pytest.raises(AppError) as exc_missing:
        validate_translation_batch_output(
            expected,
            {"translations": [{"segment_id": "id-1", "translated_text": "Xin chào"}]},
        )
    assert exc_missing.value.code == "PROVIDER_ERROR"
    assert exc_missing.value.details["missing_ids"] == ["id-2"]

    # Extra unknown id-99
    with pytest.raises(AppError) as exc_extra:
        validate_translation_batch_output(
            expected,
            {
                "translations": [
                    {"segment_id": "id-1", "translated_text": "Xin chào"},
                    {"segment_id": "id-2", "translated_text": "Tạm biệt"},
                    {"segment_id": "id-99", "translated_text": "Thừa"},
                ]
            },
        )
    assert exc_extra.value.code == "PROVIDER_ERROR"
    assert exc_extra.value.details["extra_ids"] == ["id-99"]

    # Duplicate id-1
    with pytest.raises(AppError) as exc_dup:
        validate_translation_batch_output(
            expected,
            {
                "translations": [
                    {"segment_id": "id-1", "translated_text": "Xin chào"},
                    {"segment_id": "id-1", "translated_text": "Lặp"},
                    {"segment_id": "id-2", "translated_text": "Tạm biệt"},
                ]
            },
        )
    assert exc_dup.value.code == "PROVIDER_ERROR"
    assert exc_dup.value.details["duplicate_ids"] == ["id-1"]


def test_vietnamese_qa_flags_nfc_and_rules() -> None:
    # > 42 chars per line, > 2 lines, untranslated Chinese, short duration, overlap
    text_3_lines = (
        "Đây là dòng phụ đề tiếng Việt có dấu rất dài vượt quá bốn mươi hai ký tự\n"
        "Dòng thứ hai còn sót chữ 中文\n"
        "Dòng thứ ba"
    )
    flags = compute_entry_qa_flags(
        source_text="你好",
        translated_text=text_3_lines,
        start_ms=1000,
        end_ms=1500,  # 500 ms -> too_short + cps_high
        prev_end_ms=1200,  # overlap
    )
    assert "too_short" in flags
    assert "overlap" in flags
    assert "too_many_lines" in flags
    assert "line_too_long" in flags
    assert "cps_high" in flags
    assert "untranslated" in flags
    assert "suspicious_length" in flags

    # Clean Vietnamese entry with diacritics (NFC) <= 42 chars
    clean_flags = compute_entry_qa_flags(
        source_text="你好世界",
        translated_text="Xin chào thế giới!",
        start_ms=2000,
        end_ms=4000,
        prev_end_ms=1500,
        next_start_ms=4500,
    )
    assert clean_flags == []


def test_translation_settings_truthful_local_and_secrets_hidden(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    resp = client.get("/api/v1/settings/translation", headers=auth_headers)
    assert resp.status_code == 200
    assert "sk-secret-must-never-leak" not in resp.text
    providers = {p["provider_name"]: p for p in resp.json()["providers"]}
    assert providers["local"]["is_cloud"] is False
    assert providers["local"]["status"] == "not_configured"
    assert providers["gemini"]["is_cloud"] is True
    assert providers["groq"]["is_cloud"] is True


def test_glossary_characters_cost_estimate_and_term_review_list(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session: Session,
) -> None:
    proj = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": "Series Cổ Trang", "kind": "series"},
    ).json()
    pid = uuid.UUID(proj["id"])

    ep1 = Episode(project_id=pid, episode_index=1, label="Tập 1")
    db_session.add(ep1)
    db_session.flush()
    track = SubtitleTrack(
        project_id=pid,
        episode_id=ep1.id,
        track_type="dialogue",
        label="Dialogue",
        source_kind="asr",
    )
    db_session.add(track)
    db_session.flush()
    db_session.add(
        SubtitleEntry(
            track_id=track.id,
            start_ms=0,
            end_ms=2500,
            source_text="江湖夜雨十年灯",
            source_type="audio",
            status="pending",
            flags=[],
            extra_metadata={},
            order_index=0,
            version=1,
        )
    )
    db_session.commit()

    # Add character with name_convention & glossary term
    char_resp = client.post(
        f"/api/v1/projects/{pid}/characters",
        headers=auth_headers,
        json={
            "name_source": "林清",
            "name_translated": "Lâm Thanh",
            "name_convention": "han_viet",
            "preferred_pronouns": "huynh / muội",
        },
    )
    assert char_resp.status_code == 201
    assert char_resp.json()["name_convention"] == "han_viet"

    term_resp = client.post(
        f"/api/v1/projects/{pid}/glossary",
        headers=auth_headers,
        json={"source_term": "江湖", "target_term": "Giang hồ"},
    )
    assert term_resp.status_code == 201
    term_id = term_resp.json()["id"]

    # Affected entries review list (never silent rewrite)
    affected = client.get(
        f"/api/v1/projects/{pid}/glossary/{term_id}/affected-entries",
        headers=auth_headers,
    )
    assert affected.status_code == 200
    assert affected.json()["total"] == 1

    # Cost estimate
    est = client.post(
        f"/api/v1/projects/{pid}/translation/estimate",
        headers=auth_headers,
        json={"provider_name": "gemini"},
    )
    assert est.status_code == 200
    assert est.json()["entry_count"] == 1
    assert est.json()["is_cloud"] is True
    assert est.json()["estimated_input_tokens"] > 0


def test_batch_translation_tm_cross_episode_retry_and_manual_edit_protection(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session: Session,
    test_settings: Settings,
) -> None:
    proj = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": "Translation Workflow Test", "kind": "series"},
    ).json()
    pid = uuid.UUID(proj["id"])

    ep1 = Episode(project_id=pid, episode_index=1, label="Tập 1")
    ep2 = Episode(project_id=pid, episode_index=2, label="Tập 2")
    db_session.add_all([ep1, ep2])
    db_session.flush()

    t1 = SubtitleTrack(
        project_id=pid,
        episode_id=ep1.id,
        track_type="dialogue",
        label="Ep1",
        source_kind="asr",
    )
    t2 = SubtitleTrack(
        project_id=pid,
        episode_id=ep2.id,
        track_type="dialogue",
        label="Ep2",
        source_kind="asr",
    )
    db_session.add_all([t1, t2])
    db_session.flush()

    e1_ep1 = SubtitleEntry(
        track_id=t1.id,
        start_ms=0,
        end_ms=2000,
        source_text="你好，请问你是谁？",
        translated_text="Xin chào, xin hỏi bạn là ai?",
        source_type="audio",
        status="translated",
        flags=[],
        extra_metadata={},
        order_index=0,
        version=1,
    )
    e1_ep2 = SubtitleEntry(
        track_id=t2.id,
        start_ms=0,
        end_ms=2000,
        source_text="谢谢大家",
        source_type="audio",
        status="pending",
        flags=[],
        extra_metadata={},
        order_index=0,
        version=1,
    )
    e2_ep2 = SubtitleEntry(
        track_id=t2.id,
        start_ms=2200,
        end_ms=4200,
        source_text="我们走吧",
        source_type="audio",
        status="pending",
        flags=[],
        extra_metadata={},
        order_index=1,
        version=1,
    )
    e3_manual = SubtitleEntry(
        track_id=t2.id,
        start_ms=4500,
        end_ms=6500,
        source_text="不要走",
        translated_text="Đừng đi mà (bản sửa tay)",
        source_type="audio",
        status="edited",
        flags=[],
        extra_metadata={},
        order_index=2,
        version=2,
    )
    db_session.add_all([e1_ep1, e1_ep2, e2_ep2, e3_manual])
    db_session.add(
        TranslationMemory(
            project_id=pid,
            source_text="谢谢大家",
            approved_translation="Cảm ơn mọi người",
        )
    )
    db_session.commit()

    captured_requests: list[TranslationRequest] = []

    class FlakyMockCloudProvider(TranslationProvider):
        def __init__(self) -> None:
            self.attempts = 0

        @property
        def provider_name(self) -> str:
            return "gemini"

        @property
        def model_name(self) -> str:
            return "gemini-2.5-flash"

        @property
        def is_cloud(self) -> bool:
            return True

        def health(self) -> ProviderHealth:
            return ProviderHealth("gemini", True, True, True, "ready", self.model_name)

        def translate(self, request: TranslationRequest) -> TranslationResponse:
            self.attempts += 1
            captured_requests.append(request)
            if self.attempts == 1:
                raise AppError("PROVIDER_ERROR", "Transient 502 error", status_code=502)
            return TranslationResponse(
                request_id=request.request_id,
                provider_name=self.provider_name,
                model_name=self.model_name,
                prompt_version="v1",
                translations=[
                    TranslatedSegmentOutput(
                        segment_id=seg.segment_id,
                        translated_text="Chúng ta đi thôi",
                    )
                    for seg in request.segments
                ],
            )

    svc = TranslationService(db_session, test_settings)
    mock_provider = FlakyMockCloudProvider()

    # Must block cloud run if privacy not confirmed
    with pytest.raises(AppError) as exc_priv:
        svc.translate_track(
            t2.id,
            TranslateTrackRequest(cloud_privacy_confirmed=False),
            provider_override=mock_provider,
        )
    assert exc_priv.value.code == "VALIDATION_ERROR"

    # Run with privacy confirmed -> retries transient failure, uses TM for e1_ep2,
    # includes cross-episode context from Ep1, and protects e3_manual
    run = svc.translate_track(
        t2.id,
        TranslateTrackRequest(cloud_privacy_confirmed=True, overwrite_manual=False),
        provider_override=mock_provider,
    )
    assert run.status == "completed"
    assert mock_provider.attempts == 2
    assert len(captured_requests[0].segments) == 1
    assert captured_requests[0].segments[0].segment_id == str(e2_ep2.id)
    assert any(c.is_cross_episode for c in captured_requests[0].context_before)

    db_session.refresh(e1_ep2)
    db_session.refresh(e2_ep2)
    db_session.refresh(e3_manual)
    assert e1_ep2.translated_text == "Cảm ơn mọi người"
    assert e2_ep2.translated_text == "Chúng ta đi thôi"
    assert e3_manual.translated_text == "Đừng đi mà (bản sửa tay)"

    # Retranslate manual entry without overwrite_manual -> 409 VERSION_CONFLICT
    with pytest.raises(AppError) as exc_conflict:
        svc.retranslate_entry(
            e3_manual.id,
            RetranslateEntryRequest(cloud_privacy_confirmed=True, overwrite_manual=False),
            provider_override=mock_provider,
        )
    assert exc_conflict.value.code == "VERSION_CONFLICT"

    # Version history persisted and QA flags summary endpoint works
    vers = db_session.scalars(
        select(SubtitleEntryVersion).where(SubtitleEntryVersion.subtitle_entry_id == e2_ep2.id)
    ).all()
    assert len(vers) == 1
    qa = client.get(f"/api/v1/projects/{pid}/qa-flags", headers=auth_headers)
    assert qa.status_code == 200
