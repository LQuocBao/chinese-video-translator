from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.entities import Episode, Project
from app.schemas.project import ProjectCreate, ProjectUpdate


class ProjectRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def create(self, payload: ProjectCreate) -> Project:
        project = Project(
            name=payload.name.strip(),
            description=payload.description,
            kind=payload.kind,
            series_title=payload.series_title,
            naming_template=payload.naming_template,
            part_label_template=payload.part_label_template,
            source_language=payload.source_language,
            target_language=payload.target_language,
            rights_status=payload.rights_status,
            rights_note=payload.rights_note,
            settings=payload.settings,
        )
        self._db.add(project)
        self._db.flush()

        # v4 requirement: single-video projects automatically get one episode (0-based ms timeline).
        if project.kind == "single":
            episode = Episode(
                project_id=project.id,
                episode_index=1,
                label="Tập 1",
                status="draft",
            )
            self._db.add(episode)
            self._db.flush()

        self._db.commit()
        return self.get_by_id(project.id) or project

    def get_by_id(self, project_id: uuid.UUID) -> Project | None:
        stmt = (
            select(Project).options(selectinload(Project.episodes)).where(Project.id == project_id)
        )
        return self._db.scalar(stmt)

    def list_projects(
        self,
        *,
        include_archived: bool = False,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Project], int]:
        stmt = select(Project).options(selectinload(Project.episodes))
        count_stmt = select(func.count()).select_from(Project)

        if not include_archived:
            stmt = stmt.where(Project.archived_at.is_(None))
            count_stmt = count_stmt.where(Project.archived_at.is_(None))

        if search and search.strip():
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(Project.name.ilike(pattern))
            count_stmt = count_stmt.where(Project.name.ilike(pattern))

        total = int(self._db.scalar(count_stmt) or 0)
        stmt = (
            stmt.order_by(Project.updated_at.desc(), Project.id.desc()).offset(offset).limit(limit)
        )
        items = list(self._db.scalars(stmt).all())
        return items, total

    def update(self, project: Project, payload: ProjectUpdate) -> Project:
        updates = payload.model_dump(exclude_unset=True)
        for field, value in updates.items():
            if field == "name" and isinstance(value, str):
                value = value.strip()
            setattr(project, field, value)
        project.updated_at = datetime.now(UTC)
        self._db.commit()
        return self.get_by_id(project.id) or project

    def archive(self, project: Project) -> Project:
        now = datetime.now(UTC)
        project.archived_at = now
        project.updated_at = now
        self._db.commit()
        return self.get_by_id(project.id) or project

    def delete_permanently(self, project: Project) -> None:
        self._db.delete(project)
        self._db.commit()
