from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.entities import (
    Character,
    Episode,
    GlossaryTerm,
    Project,
    SubtitleEntry,
    SubtitleEntryVersion,
    SubtitleTrack,
    TranslationMemory,
    TranslationRun,
)
from app.providers.subtitles.qa_flags import compute_entry_qa_flags
from app.providers.translation.base import (
    CharacterInput,
    GlossaryEntryInput,
    ProviderHealth,
    TranslationContextItem,
    TranslationProvider,
    TranslationRequest,
    TranslationSegmentInput,
)
from app.providers.translation.gemini import GeminiTranslationProvider
from app.providers.translation.openai_compat import OpenAICompatibleTranslationProvider
from app.providers.translation.prompt import PROMPT_VERSION
from app.schemas.translation import (
    QAFlagSummaryResponse,
    RetranslateEntryRequest,
    TranslateTrackRequest,
    TranslationEstimateRequest,
    TranslationEstimateResponse,
)


def build_translation_provider(
    settings: Settings,
    provider_name: str | None = None,
) -> TranslationProvider:
    name = (provider_name or settings.translation_provider_default or "gemini").strip().lower()
    if name == "gemini":
        return GeminiTranslationProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
        )
    if name == "groq":
        return OpenAICompatibleTranslationProvider(
            name="groq",
            base_url=settings.groq_base_url,
            api_key=settings.groq_api_key,
            model=settings.groq_model,
            is_cloud=True,
        )
    if name == "openai":
        return OpenAICompatibleTranslationProvider(
            name="openai",
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key,
            model=settings.openai_model,
            is_cloud=True,
        )
    if name == "deepseek":
        return OpenAICompatibleTranslationProvider(
            name="deepseek",
            base_url=settings.deepseek_base_url,
            api_key=settings.deepseek_api_key,
            model=settings.deepseek_model,
            is_cloud=True,
        )
    if name == "local":
        return OpenAICompatibleTranslationProvider(
            name="local",
            base_url=settings.local_translation_base_url,
            api_key="",
            model=settings.local_translation_model,
            is_cloud=False,
        )
    raise AppError(
        "VALIDATION_ERROR",
        f"Unsupported translation provider '{name}'.",
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
    )


def list_provider_health(settings: Settings) -> list[ProviderHealth]:
    names = ("gemini", "groq", "openai", "deepseek", "local")
    return [build_translation_provider(settings, n).health() for n in names]


class TranslationService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self._db = db
        self._settings = settings

    def _get_project(self, project_id: uuid.UUID) -> Project:
        project = self._db.get(Project, project_id)
        if project is None:
            raise AppError("NOT_FOUND", "Project not found.", status_code=status.HTTP_404_NOT_FOUND)
        return project

    def _load_glossary(self, project_id: uuid.UUID, track_type: str) -> list[GlossaryEntryInput]:
        terms = self._db.scalars(
            select(GlossaryTerm).where(
                (GlossaryTerm.project_id == project_id) | (GlossaryTerm.project_id.is_(None)),
                (GlossaryTerm.track_scope == track_type) | (GlossaryTerm.track_scope.is_(None)),
            )
        ).all()
        return [
            GlossaryEntryInput(
                source_term=t.source_term,
                target_term=t.target_term,
                track_scope=t.track_scope,
                notes=t.notes,
                case_sensitive=t.case_sensitive,
            )
            for t in terms
        ]

    def _load_characters(self, project_id: uuid.UUID) -> list[CharacterInput]:
        chars = self._db.scalars(select(Character).where(Character.project_id == project_id)).all()
        return [
            CharacterInput(
                name_source=c.name_source,
                name_translated=c.name_translated,
                name_convention=c.name_convention,
                preferred_pronouns=c.preferred_pronouns,
                notes=c.notes,
            )
            for c in chars
        ]

    def _previous_episode_tail_context(
        self,
        track: SubtitleTrack,
        limit: int = 3,
    ) -> list[TranslationContextItem]:
        if track.episode_id is None or limit <= 0:
            return []
        ep = self._db.get(Episode, track.episode_id)
        if ep is None or ep.episode_index <= 1:
            return []
        prev_ep = self._db.scalar(
            select(Episode).where(
                Episode.project_id == track.project_id,
                Episode.episode_index == ep.episode_index - 1,
            )
        )
        if prev_ep is None:
            return []
        prev_track = self._db.scalar(
            select(SubtitleTrack).where(
                SubtitleTrack.project_id == track.project_id,
                SubtitleTrack.episode_id == prev_ep.id,
                SubtitleTrack.track_type == track.track_type,
            )
        )
        if prev_track is None:
            return []
        tail = list(
            self._db.scalars(
                select(SubtitleEntry)
                .where(
                    SubtitleEntry.track_id == prev_track.id,
                    SubtitleEntry.deleted_at.is_(None),
                )
                .order_by(SubtitleEntry.start_ms.desc())
                .limit(limit)
            ).all()
        )
        tail.reverse()
        return [
            TranslationContextItem(
                text=e.source_text or "",
                translated_text=e.translated_text,
                is_cross_episode=True,
            )
            for e in tail
            if e.source_text
        ]

    def estimate_cost(
        self,
        project_id: uuid.UUID,
        req: TranslationEstimateRequest,
    ) -> TranslationEstimateResponse:
        self._get_project(project_id)
        provider = build_translation_provider(self._settings, req.provider_name)

        stmt = (
            select(SubtitleEntry)
            .join(SubtitleTrack, SubtitleEntry.track_id == SubtitleTrack.id)
            .where(
                SubtitleTrack.project_id == project_id,
                SubtitleTrack.track_type.in_(req.track_types),
                SubtitleEntry.deleted_at.is_(None),
            )
        )
        if req.episode_ids:
            stmt = stmt.where(SubtitleTrack.episode_id.in_(req.episode_ids))
        if not req.include_already_translated:
            stmt = stmt.where(SubtitleEntry.translated_text.is_(None))

        entries = list(self._db.scalars(stmt).all())
        char_count = sum(len(e.source_text or "") for e in entries)
        # Rough conservative estimate: ~1.5 tokens per CJK char + prompt overhead per batch
        est_in = int(char_count * 1.5) + (len(entries) // 20 + 1) * 350 if entries else 0
        est_out = int(char_count * 2.2) if entries else 0
        # Placeholder conservative blended rate ($0.15 / 1M input, $0.60 / 1M output)
        est_cost = round((est_in / 1_000_000) * 0.15 + (est_out / 1_000_000) * 0.60, 6)
        return TranslationEstimateResponse(
            provider_name=provider.provider_name,
            model_name=provider.model_name,
            is_cloud=provider.is_cloud,
            entry_count=len(entries),
            source_char_count=char_count,
            estimated_input_tokens=est_in,
            estimated_output_tokens=est_out,
            estimated_cost_usd=est_cost if provider.is_cloud else 0.0,
        )

    def _recompute_track_flags(self, track_id: uuid.UUID) -> None:
        entries = list(
            self._db.scalars(
                select(SubtitleEntry)
                .where(
                    SubtitleEntry.track_id == track_id,
                    SubtitleEntry.deleted_at.is_(None),
                )
                .order_by(SubtitleEntry.start_ms.asc(), SubtitleEntry.order_index.asc())
            ).all()
        )
        for idx, entry in enumerate(entries):
            prev_end = entries[idx - 1].end_ms if idx > 0 else None
            next_start = entries[idx + 1].start_ms if idx + 1 < len(entries) else None
            entry.flags = compute_entry_qa_flags(
                source_text=entry.source_text,
                translated_text=entry.translated_text,
                start_ms=entry.start_ms,
                end_ms=entry.end_ms,
                prev_end_ms=prev_end,
                next_start_ms=next_start,
            )

    def _save_entry_translation(
        self,
        *,
        entry: SubtitleEntry,
        translated_text: str,
        run: TranslationRun | None,
        change_source: str,
    ) -> None:
        entry.translated_text = translated_text
        if entry.status == "pending":
            entry.status = "translated"
        entry.version += 1

        max_ver = self._db.scalar(
            select(func.coalesce(func.max(SubtitleEntryVersion.version_number), 0)).where(
                SubtitleEntryVersion.subtitle_entry_id == entry.id
            )
        )
        self._db.add(
            SubtitleEntryVersion(
                subtitle_entry_id=entry.id,
                translation_run_id=run.id if run else None,
                version_number=int(max_ver or 0) + 1,
                source_text_snapshot=entry.source_text,
                translated_text_snapshot=translated_text,
                change_source=change_source,
                provider_name=run.provider_name if run else "translation_memory",
                model_name=run.model_name if run else "translation_memory",
                prompt_version=run.prompt_version if run else None,
            )
        )

    def translate_track(
        self,
        track_id: uuid.UUID,
        req: TranslateTrackRequest,
        *,
        provider_override: TranslationProvider | None = None,
    ) -> TranslationRun:
        track = self._db.get(SubtitleTrack, track_id)
        if track is None:
            raise AppError(
                "NOT_FOUND",
                "Subtitle track not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        project = self._get_project(track.project_id)
        provider = provider_override or build_translation_provider(
            self._settings, req.provider_name
        )

        if provider.is_cloud and not req.cloud_privacy_confirmed:
            raise AppError(
                "VALIDATION_ERROR",
                "Cloud translation sends subtitle text to a third party; "
                "cloud_privacy_confirmed=true is required.",
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            )

        all_entries = list(
            self._db.scalars(
                select(SubtitleEntry)
                .where(SubtitleEntry.track_id == track_id, SubtitleEntry.deleted_at.is_(None))
                .order_by(SubtitleEntry.start_ms.asc(), SubtitleEntry.order_index.asc())
            ).all()
        )
        target_ids = set(req.entry_ids) if req.entry_ids else None

        # Protect manual edits unless overwrite_manual=True
        candidates: list[tuple[int, SubtitleEntry]] = []
        for idx, entry in enumerate(all_entries):
            if target_ids is not None and entry.id not in target_ids:
                continue
            if not (entry.source_text or "").strip():
                continue
            if entry.status == "edited" and not req.overwrite_manual:
                continue
            candidates.append((idx, entry))

        style = req.style
        if track.track_type == "on_screen_text" and style == "natural":
            style = "title_card"

        run = TranslationRun(
            project_id=project.id,
            track_id=track.id,
            provider_name=provider.provider_name,
            model_name=provider.model_name,
            prompt_version=PROMPT_VERSION,
            style=style,
            status="running",
            settings=req.model_dump(mode="json"),
        )
        self._db.add(run)
        self._db.flush()

        # Consult project-level Translation Memory first for repeated lines
        tm_map: dict[str, str] = {}
        if req.use_translation_memory:
            tm_rows = self._db.scalars(
                select(TranslationMemory).where(TranslationMemory.project_id == project.id)
            ).all()
            tm_map = {row.source_text.strip(): row.approved_translation for row in tm_rows}

        to_translate: list[tuple[int, SubtitleEntry]] = []
        for idx, entry in candidates:
            src = (entry.source_text or "").strip()
            if src in tm_map:
                self._save_entry_translation(
                    entry=entry,
                    translated_text=tm_map[src],
                    run=run,
                    change_source="system",
                )
            else:
                to_translate.append((idx, entry))

        glossary = self._load_glossary(project.id, track.track_type)
        characters = self._load_characters(project.id)
        cross_ep_ctx = self._previous_episode_tail_context(track, limit=req.context_window)

        try:
            for batch_start in range(0, len(to_translate), req.batch_size):
                self._db.refresh(run)
                if run.status == "cancelling":
                    run.status = "cancelled"
                    self._db.commit()
                    return run

                batch = to_translate[batch_start : batch_start + req.batch_size]
                first_idx = batch[0][0]
                last_idx = batch[-1][0]

                ctx_before: list[TranslationContextItem] = []
                if first_idx < req.context_window and cross_ep_ctx:
                    needed = req.context_window - first_idx
                    ctx_before.extend(cross_ep_ctx[-needed:])
                start_ctx = max(0, first_idx - req.context_window)
                for ctx_entry in all_entries[start_ctx:first_idx]:
                    if ctx_entry.source_text:
                        ctx_before.append(
                            TranslationContextItem(
                                text=ctx_entry.source_text,
                                translated_text=ctx_entry.translated_text,
                            )
                        )
                ctx_after = [
                    TranslationContextItem(text=ctx_entry.source_text)
                    for ctx_entry in all_entries[last_idx + 1 : last_idx + 1 + req.context_window]
                    if ctx_entry.source_text
                ]

                t_req = TranslationRequest(
                    request_id=f"{run.id}:{batch_start}",
                    source_language=project.source_language,
                    target_language=project.target_language,
                    segments=[
                        TranslationSegmentInput(
                            segment_id=str(entry.id),
                            text=entry.source_text or "",
                            start_ms=entry.start_ms,
                            end_ms=entry.end_ms,
                            track_type=track.track_type,
                        )
                        for _idx, entry in batch
                    ],
                    context_before=ctx_before,
                    context_after=ctx_after,
                    glossary=glossary,
                    characters=characters,
                    style=style,
                )

                # Safe bounded retry (1 retry on transient schema/HTTP failure)
                last_err: Exception | None = None
                t_resp = None
                for _attempt in range(2):
                    try:
                        t_resp = provider.translate(t_req)
                        break
                    except AppError as exc:
                        last_err = exc
                        if exc.code == "PROVIDER_NOT_CONFIGURED":
                            raise
                if t_resp is None:
                    assert last_err is not None
                    raise last_err

                entry_by_id = {str(entry.id): entry for _idx, entry in batch}
                for out in t_resp.translations:
                    entry = entry_by_id[out.segment_id]
                    self._save_entry_translation(
                        entry=entry,
                        translated_text=out.translated_text,
                        run=run,
                        change_source="ai",
                    )

            self._recompute_track_flags(track.id)
            run.status = "completed"
            run.completed_at = datetime.now(UTC)
            self._db.commit()
            self._db.refresh(run)
            return run
        except Exception:
            run.status = "failed"
            self._db.commit()
            raise

    def retranslate_entry(
        self,
        entry_id: uuid.UUID,
        req: RetranslateEntryRequest,
        *,
        provider_override: TranslationProvider | None = None,
    ) -> TranslationRun:
        entry = self._db.get(SubtitleEntry, entry_id)
        if entry is None or entry.deleted_at is not None:
            raise AppError(
                "NOT_FOUND",
                "Subtitle entry not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if entry.status == "edited" and not req.overwrite_manual:
            raise AppError(
                "VERSION_CONFLICT",
                "Entry has manual edits; pass overwrite_manual=true to retranslate.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return self.translate_track(
            entry.track_id,
            TranslateTrackRequest(
                entry_ids=[entry.id],
                provider_name=req.provider_name,
                style=req.style,
                overwrite_manual=req.overwrite_manual,
                use_translation_memory=False,
                cloud_privacy_confirmed=req.cloud_privacy_confirmed,
            ),
            provider_override=provider_override,
        )

    def get_qa_flags_summary(self, project_id: uuid.UUID) -> QAFlagSummaryResponse:
        self._get_project(project_id)
        rows = self._db.scalars(
            select(SubtitleEntry)
            .join(SubtitleTrack, SubtitleEntry.track_id == SubtitleTrack.id)
            .where(SubtitleTrack.project_id == project_id, SubtitleEntry.deleted_at.is_(None))
            .order_by(SubtitleEntry.start_ms.asc())
        ).all()
        counts: dict[str, int] = {}
        flagged_ids: list[uuid.UUID] = []
        for entry in rows:
            if entry.flags:
                flagged_ids.append(entry.id)
                for flag in entry.flags:
                    counts[flag] = counts.get(flag, 0) + 1
        return QAFlagSummaryResponse(
            project_id=project_id,
            total_flagged_entries=len(flagged_ids),
            counts_by_flag=counts,
            flagged_entry_ids=flagged_ids,
        )
