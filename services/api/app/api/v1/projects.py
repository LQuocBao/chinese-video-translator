from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.project import (
    ProjectCreate,
    ProjectDeleteResponse,
    ProjectListResponse,
    ProjectResponse,
    ProjectUpdate,
)
from app.services.project import ProjectService

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
) -> ProjectResponse:
    project = ProjectService(db).create_project(payload)
    return ProjectResponse.model_validate(project)


@router.get("", response_model=ProjectListResponse)
def list_projects(
    include_archived: bool = Query(default=False),
    search: str | None = Query(default=None, max_length=255),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> ProjectListResponse:
    items, total, next_cursor = ProjectService(db).list_projects(
        include_archived=include_archived,
        search=search,
        limit=limit,
        cursor=cursor,
    )
    return ProjectListResponse(
        items=[ProjectResponse.model_validate(item) for item in items],
        next_cursor=next_cursor,
        total=total,
    )


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> ProjectResponse:
    project = ProjectService(db).get_project(project_id)
    return ProjectResponse.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: uuid.UUID,
    payload: ProjectUpdate,
    db: Session = Depends(get_db),
) -> ProjectResponse:
    project = ProjectService(db).update_project(project_id, payload)
    return ProjectResponse.model_validate(project)


@router.delete("/{project_id}", response_model=ProjectDeleteResponse)
def delete_project(
    project_id: uuid.UUID,
    permanent: bool = Query(default=False),
    confirm_permanent: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> ProjectDeleteResponse:
    return ProjectService(db).delete_project(
        project_id,
        permanent=permanent,
        confirm_permanent=confirm_permanent,
    )
