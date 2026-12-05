"""Initial schema including series, episodes, clips, and split runs (v1-v4).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-05 17:45:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PORTABLE_JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=64), nullable=False, server_default="draft"),
        sa.Column("kind", sa.String(length=32), nullable=False, server_default="single"),
        sa.Column("series_title", sa.String(length=255), nullable=True),
        sa.Column("naming_template", sa.Text(), nullable=True),
        sa.Column("part_label_template", sa.Text(), nullable=True),
        sa.Column("source_language", sa.String(length=16), nullable=False, server_default="zh"),
        sa.Column("target_language", sa.String(length=16), nullable=False, server_default="vi"),
        sa.Column(
            "rights_status",
            sa.String(length=32),
            nullable=False,
            server_default="unspecified",
        ),
        sa.Column("rights_note", sa.Text(), nullable=True),
        sa.Column("settings", PORTABLE_JSON, nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_projects_status_updated_at", "projects", ["status", "updated_at"])

    op.create_table(
        "episodes",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("episode_index", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("source_media_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("duration_ms", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(length=64), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "episode_index", name="uq_episodes_project_index"),
    )
    op.create_index("ix_episodes_project_index", "episodes", ["project_id", "episode_index"])

    op.create_table(
        "media_files",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "episode_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("episodes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("role", sa.String(length=64), nullable=False),
        sa.Column("original_name", sa.String(length=512), nullable=False),
        sa.Column("storage_key", sa.String(length=1024), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("duration_ms", sa.BigInteger(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("frame_rate", sa.String(length=64), nullable=True),
        sa.Column("video_codec", sa.String(length=64), nullable=True),
        sa.Column("audio_codec", sa.String(length=64), nullable=True),
        sa.Column("metadata", PORTABLE_JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_media_files_project_role", "media_files", ["project_id", "role"])

    with op.batch_alter_table("episodes") as batch_op:
        batch_op.create_foreign_key(
            "fk_ep_src_media",
            "media_files",
            ["source_media_id"],
            ["id"],
            ondelete="SET NULL",
        )

    op.create_table(
        "processing_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "episode_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("episodes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("job_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=64), nullable=False, server_default="queued"),
        sa.Column("progress_percent", sa.Float(), nullable=True),
        sa.Column("current_stage", sa.String(length=128), nullable=True),
        sa.Column("settings", PORTABLE_JSON, nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_processing_jobs_project_status_created",
        "processing_jobs",
        ["project_id", "status", "created_at"],
    )

    op.create_table(
        "processing_segments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "job_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("processing_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("segment_index", sa.Integer(), nullable=False),
        sa.Column("start_ms", sa.BigInteger(), nullable=False),
        sa.Column("end_ms", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=64), nullable=False, server_default="pending"),
        sa.Column("completed_stage", sa.String(length=128), nullable=True),
        sa.Column("input_hash", sa.String(length=128), nullable=True),
        sa.Column("output_metadata", PORTABLE_JSON, nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("job_id", "segment_index", name="uq_processing_segments_job_index"),
        sa.CheckConstraint("start_ms >= 0 AND end_ms > start_ms", name="valid_segment_time_range"),
    )
    op.create_index(
        "ix_processing_segments_job_index",
        "processing_segments",
        ["job_id", "segment_index"],
    )

    op.create_table(
        "subtitle_tracks",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "episode_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("episodes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("track_type", sa.String(length=64), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=False, server_default="zh"),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("is_visible_default", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("source_kind", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_subtitle_tracks_project_type",
        "subtitle_tracks",
        ["project_id", "track_type"],
    )

    op.create_table(
        "translation_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "track_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("subtitle_tracks.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("provider_name", sa.String(length=64), nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("prompt_version", sa.String(length=64), nullable=False),
        sa.Column("style", sa.String(length=64), nullable=False, server_default="natural"),
        sa.Column("status", sa.String(length=64), nullable=False, server_default="queued"),
        sa.Column("settings", PORTABLE_JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "subtitle_entries",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "track_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("subtitle_tracks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "segment_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("processing_segments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("start_ms", sa.BigInteger(), nullable=False),
        sa.Column("end_ms", sa.BigInteger(), nullable=False),
        sa.Column("source_text", sa.Text(), nullable=True),
        sa.Column("translated_text", sa.Text(), nullable=True),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("speaker_id", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("bounding_box", PORTABLE_JSON, nullable=True),
        sa.Column("flags", PORTABLE_JSON, nullable=False),
        sa.Column("metadata", PORTABLE_JSON, nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("start_ms >= 0 AND end_ms > start_ms", name="valid_entry_time_range"),
    )
    op.create_index(
        "ix_subtitle_entries_track_order",
        "subtitle_entries",
        ["track_id", "order_index"],
    )
    op.create_index(
        "ix_subtitle_entries_track_start_ms",
        "subtitle_entries",
        ["track_id", "start_ms"],
    )

    op.create_table(
        "subtitle_entry_versions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "subtitle_entry_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("subtitle_entries.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "translation_run_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("translation_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("source_text_snapshot", sa.Text(), nullable=True),
        sa.Column("translated_text_snapshot", sa.Text(), nullable=True),
        sa.Column("change_source", sa.String(length=32), nullable=False),
        sa.Column("provider_name", sa.String(length=64), nullable=True),
        sa.Column("model_name", sa.String(length=128), nullable=True),
        sa.Column("prompt_version", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("subtitle_entry_id", "version_number", name="uq_entry_version_num"),
    )

    op.create_table(
        "ocr_observations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "job_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("processing_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("frame_pts_ms", sa.BigInteger(), nullable=False),
        sa.Column(
            "frame_media_file_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("media_files.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("polygon", PORTABLE_JSON, nullable=False),
        sa.Column("bbox", PORTABLE_JSON, nullable=False),
        sa.Column("language_script", sa.String(length=32), nullable=True),
        sa.Column("group_id", sa.Uuid(as_uuid=True), nullable=True),
    )

    op.create_table(
        "characters",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name_source", sa.String(length=255), nullable=False),
        sa.Column("name_translated", sa.String(length=255), nullable=False),
        sa.Column(
            "name_convention",
            sa.String(length=32),
            nullable=False,
            server_default="han_viet",
        ),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("preferred_pronouns", sa.String(length=255), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
    )

    op.create_table(
        "glossary_terms",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("source_term", sa.String(length=255), nullable=False),
        sa.Column("target_term", sa.String(length=255), nullable=False),
        sa.Column("track_scope", sa.String(length=32), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("case_sensitive", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_glossary_terms_project_source",
        "glossary_terms",
        ["project_id", "source_term"],
    )

    op.create_table(
        "translation_memories",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.Column("approved_translation", sa.Text(), nullable=False),
        sa.Column("context", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "fusion_matches",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "audio_entry_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("subtitle_entries.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "ocr_entry_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("subtitle_entries.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("relation", sa.String(length=32), nullable=False, server_default="unreviewed"),
        sa.Column("similarity_score", sa.Float(), nullable=True),
        sa.Column("reviewed_by_user", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "export_presets",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("scope", sa.String(length=32), nullable=False, server_default="user"),
        sa.Column("settings", PORTABLE_JSON, nullable=False),
        sa.Column("source_note", sa.Text(), nullable=True),
        sa.Column("verified_on", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "style_presets",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("scope", sa.String(length=32), nullable=False, server_default="user"),
        sa.Column("orientation_hint", sa.String(length=32), nullable=True),
        sa.Column("settings", PORTABLE_JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "split_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "episode_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("episodes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("settings", PORTABLE_JSON, nullable=False),
        sa.Column("algorithm_version", sa.String(length=64), nullable=False),
        sa.Column("summary", PORTABLE_JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "clips",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "episode_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("episodes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=True),
        sa.Column("start_ms", sa.BigInteger(), nullable=False),
        sa.Column("end_ms", sa.BigInteger(), nullable=False),
        sa.Column("padding_start_ms", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("padding_end_ms", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("part_index", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("source", sa.String(length=32), nullable=False, server_default="manual"),
        sa.Column("review_status", sa.String(length=32), nullable=False, server_default="proposed"),
        sa.Column("boundary_info", PORTABLE_JSON, nullable=False),
        sa.Column("flags", PORTABLE_JSON, nullable=False),
        sa.Column("metadata", PORTABLE_JSON, nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("start_ms >= 0 AND end_ms > start_ms", name="valid_clip_time_range"),
    )
    op.create_index("ix_clips_project_order", "clips", ["project_id", "order_index"])
    op.create_index("ix_clips_episode_order", "clips", ["episode_id", "order_index"])
    op.create_index("ix_clips_project_review_status", "clips", ["project_id", "review_status"])

    op.create_table(
        "export_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "clip_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("clips.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "preset_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("export_presets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=64), nullable=False, server_default="queued"),
        sa.Column("selected_track_ids", PORTABLE_JSON, nullable=False),
        sa.Column("format", sa.String(length=16), nullable=False),
        sa.Column("container", sa.String(length=16), nullable=False, server_default="mp4"),
        sa.Column("video_encoder", sa.String(length=64), nullable=True),
        sa.Column("burn_mode", sa.String(length=32), nullable=False, server_default="hard"),
        sa.Column("is_preview", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("time_range_ms", PORTABLE_JSON, nullable=True),
        sa.Column(
            "original_subtitle_mode",
            sa.String(length=32),
            nullable=False,
            server_default="keep",
        ),
        sa.Column("region_masks", PORTABLE_JSON, nullable=False),
        sa.Column("style_settings", PORTABLE_JSON, nullable=False),
        sa.Column("validation_ack", PORTABLE_JSON, nullable=False),
        sa.Column(
            "output_media_file_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("media_files.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "post_metadata",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "clip_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("clips.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("platform_label", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("hashtags", PORTABLE_JSON, nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "job_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "job_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("processing_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("seq", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("stage", sa.String(length=128), nullable=True),
        sa.Column("progress_percent", sa.Float(), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("payload", PORTABLE_JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_job_events_job_created", "job_events", ["job_id", "created_at"])

    op.create_table(
        "app_settings",
        sa.Column("key", sa.String(length=128), primary_key=True, nullable=False),
        sa.Column("scope", sa.String(length=32), nullable=False, server_default="global"),
        sa.Column(
            "project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("value", PORTABLE_JSON, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "idempotency_keys",
        sa.Column("key", sa.String(length=255), primary_key=True, nullable=False),
        sa.Column("endpoint", sa.String(length=255), nullable=False),
        sa.Column("request_hash", sa.String(length=128), nullable=False),
        sa.Column("response_ref", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "installed_models",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("path_key", sa.String(length=512), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="installed"),
        sa.Column("checksum", sa.String(length=128), nullable=True),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("installed_models")
    op.drop_table("idempotency_keys")
    op.drop_table("app_settings")
    op.drop_index("ix_job_events_job_created", table_name="job_events")
    op.drop_table("job_events")
    op.drop_table("post_metadata")
    op.drop_table("export_jobs")
    op.drop_index("ix_clips_project_review_status", table_name="clips")
    op.drop_index("ix_clips_episode_order", table_name="clips")
    op.drop_index("ix_clips_project_order", table_name="clips")
    op.drop_table("clips")
    op.drop_table("split_runs")
    op.drop_table("style_presets")
    op.drop_table("export_presets")
    op.drop_table("fusion_matches")
    op.drop_table("translation_memories")
    op.drop_index("ix_glossary_terms_project_source", table_name="glossary_terms")
    op.drop_table("glossary_terms")
    op.drop_table("characters")
    op.drop_table("ocr_observations")
    op.drop_table("subtitle_entry_versions")
    op.drop_index("ix_subtitle_entries_track_start_ms", table_name="subtitle_entries")
    op.drop_index("ix_subtitle_entries_track_order", table_name="subtitle_entries")
    op.drop_table("subtitle_entries")
    op.drop_table("translation_runs")
    op.drop_index("ix_subtitle_tracks_project_type", table_name="subtitle_tracks")
    op.drop_table("subtitle_tracks")
    op.drop_index("ix_processing_segments_job_index", table_name="processing_segments")
    op.drop_table("processing_segments")
    op.drop_index("ix_processing_jobs_project_status_created", table_name="processing_jobs")
    op.drop_table("processing_jobs")
    with op.batch_alter_table("episodes") as batch_op:
        batch_op.drop_constraint("fk_ep_src_media", type_="foreignkey")
    op.drop_index("ix_media_files_project_role", table_name="media_files")
    op.drop_table("media_files")
    op.drop_index("ix_episodes_project_index", table_name="episodes")
    op.drop_table("episodes")
    op.drop_index("ix_projects_status_updated_at", table_name="projects")
    op.drop_table("projects")
