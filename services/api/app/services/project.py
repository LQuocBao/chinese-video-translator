from __future__ import annotations

import uuid

from fastapi import status
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.entities import Project
from app.repositories.project import ProjectRepository
from app.schemas.project import ProjectCreate, ProjectDeleteResponse, ProjectUpdate


class ProjectService:
    def __init__(self, db: Session) -> None:
        self._repo = ProjectRepository(db)

    def create_project(self, payload: ProjectCreate) -> Project:
        return self._repo.create(payload)

    def get_project(self, project_id: uuid.UUID) -> Project:
        project = self._repo.get_by_id(project_id)
        if project is None:
            raise AppError(
                "NOT_FOUND",
                "Project not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return project

    def list_projects(
        self,
        *,
        include_archived: bool = False,
        search: str | None = None,
        limit: int = 50,
        cursor: str | None = None,
    ) -> tuple[list[Project], int, str | None]:
        offset = 0
        if cursor is not None:
            try:
                offset = int(cursor)
                if offset < 0:
                    raise ValueError
            except ValueError as exc:
                raise AppError(
                    "VALIDATION_ERROR",
                    "Invalid cursor parameter.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                ) from exc

        items, total = self._repo.list_projects(
            include_archived=include_archived,
            search=search,
            limit=limit,
            offset=offset,
        )
        next_cursor = str(offset + limit) if (offset + len(items)) < total else None
        return items, total, next_cursor

    def update_project(self, project_id: uuid.UUID, payload: ProjectUpdate) -> Project:
        project = self.get_project(project_id)
        return self._repo.update(project, payload)

    def delete_project(
        self,
        project_id: uuid.UUID,
        *,
        permanent: bool = False,
        confirm_permanent: bool = False,
    ) -> ProjectDeleteResponse:
        project = self.get_project(project_id)
        if permanent:
            if not confirm_permanent:
                raise AppError(
                    "VALIDATION_ERROR",
                    "Permanent deletion requires confirm_permanent=true.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            self._repo.delete_permanently(project)
            return ProjectDeleteResponse(id=project_id, action="deleted", archived_at=None)

        archived = self._repo.archive(project)
        return ProjectDeleteResponse(
            id=archived.id,
            action="archived",
            archived_at=archived.archived_at,
        )
