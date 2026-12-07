from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.translation import (
    CharacterCreate,
    CharacterListResponse,
    CharacterResponse,
    CharacterUpdate,
    GlossaryTermCreate,
    GlossaryTermListResponse,
    GlossaryTermResponse,
    GlossaryTermUpdate,
    TermAffectedEntriesResponse,
)
from app.services.glossary import GlossaryService

router = APIRouter(tags=["glossary"])


@router.get("/projects/{project_id}/glossary", response_model=GlossaryTermListResponse)
def list_glossary_terms(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> GlossaryTermListResponse:
    terms = GlossaryService(db).list_terms(project_id)
    return GlossaryTermListResponse(
        items=[GlossaryTermResponse.model_validate(t) for t in terms],
        total=len(terms),
    )


@router.post(
    "/projects/{project_id}/glossary",
    response_model=GlossaryTermResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_glossary_term(
    project_id: uuid.UUID,
    payload: GlossaryTermCreate,
    db: Session = Depends(get_db),
) -> GlossaryTermResponse:
    term = GlossaryService(db).create_term(project_id, payload)
    return GlossaryTermResponse.model_validate(term)


@router.patch("/projects/{project_id}/glossary/{term_id}", response_model=GlossaryTermResponse)
def update_glossary_term(
    project_id: uuid.UUID,
    term_id: uuid.UUID,
    payload: GlossaryTermUpdate,
    db: Session = Depends(get_db),
) -> GlossaryTermResponse:
    term = GlossaryService(db).update_term(project_id, term_id, payload)
    return GlossaryTermResponse.model_validate(term)


@router.delete(
    "/projects/{project_id}/glossary/{term_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_glossary_term(
    project_id: uuid.UUID,
    term_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> None:
    GlossaryService(db).delete_term(project_id, term_id)


@router.get(
    "/projects/{project_id}/glossary/{term_id}/affected-entries",
    response_model=TermAffectedEntriesResponse,
)
def get_term_affected_entries(
    project_id: uuid.UUID,
    term_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> TermAffectedEntriesResponse:
    term, items = GlossaryService(db).list_term_affected_entries(project_id, term_id)
    return TermAffectedEntriesResponse(
        term_id=term.id,
        source_term=term.source_term,
        target_term=term.target_term,
        items=items,
        total=len(items),
    )


@router.get("/projects/{project_id}/characters", response_model=CharacterListResponse)
def list_characters(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> CharacterListResponse:
    chars = GlossaryService(db).list_characters(project_id)
    return CharacterListResponse(
        items=[CharacterResponse.model_validate(c) for c in chars],
        total=len(chars),
    )


@router.post(
    "/projects/{project_id}/characters",
    response_model=CharacterResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_character(
    project_id: uuid.UUID,
    payload: CharacterCreate,
    db: Session = Depends(get_db),
) -> CharacterResponse:
    char = GlossaryService(db).create_character(project_id, payload)
    return CharacterResponse.model_validate(char)


@router.patch(
    "/projects/{project_id}/characters/{character_id}",
    response_model=CharacterResponse,
)
def update_character(
    project_id: uuid.UUID,
    character_id: uuid.UUID,
    payload: CharacterUpdate,
    db: Session = Depends(get_db),
) -> CharacterResponse:
    char = GlossaryService(db).update_character(project_id, character_id, payload)
    return CharacterResponse.model_validate(char)


@router.delete(
    "/projects/{project_id}/characters/{character_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_character(
    project_id: uuid.UUID,
    character_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> None:
    GlossaryService(db).delete_character(project_id, character_id)
