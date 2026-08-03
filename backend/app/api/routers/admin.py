from __future__ import annotations

import hashlib
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_admin_user
from app.api.routers.auth import user_to_out
from app.api.routers.sources import source_to_out
from app.api.schemas import MetricsResponse, SourceCreate, SourceOut, SourceUpdate, UserOut
from app.database.models import KnowledgeState, Source, SourceChunk, User
from app.database.session import get_db
from app.retrieval.hybrid_search import normalize_query
from app.services.analytics_service import dashboard_metrics
from app.services.cache import answer_cache
from app.services.translation_service import normalize_language

router = APIRouter(prefix="/admin", tags=["admin"])


def _bump_knowledge(db: Session) -> None:
    state = db.get(KnowledgeState, 1)
    if state is None:
        state = KnowledgeState(id=1, revision=1)
        db.add(state)
    else:
        state.revision += 1


@router.get("/users", response_model=list[UserOut])
def users(
    _: User = Depends(get_admin_user),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[UserOut]:
    rows = db.scalars(select(User).order_by(User.created_at.desc()).offset(offset).limit(limit)).all()
    return [user_to_out(row) for row in rows]


@router.patch("/users/{user_id}/role", response_model=UserOut)
def update_role(
    user_id: int,
    role: Literal["admin", "user"],
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> UserOut:
    row = db.get(User, user_id)
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    if row.id == admin.id and role != "admin":
        raise HTTPException(status_code=409, detail="You cannot demote your own active session")
    if row.role == "admin" and role != "admin":
        admins = (
            db.scalar(select(func.count(User.id)).where(User.role == "admin", User.is_active.is_(True))) or 0
        )
        if admins <= 1:
            raise HTTPException(status_code=409, detail="At least one active administrator is required")
    row.role = role
    db.commit()
    db.refresh(row)
    return user_to_out(row)


@router.patch("/users/{user_id}/status", response_model=UserOut)
def update_status(
    user_id: int,
    active: bool,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> UserOut:
    row = db.get(User, user_id)
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    if row.id == admin.id and not active:
        raise HTTPException(status_code=409, detail="You cannot disable your own account")
    row.is_active = active
    db.commit()
    db.refresh(row)
    return user_to_out(row)


@router.get("/metrics", response_model=MetricsResponse)
def metrics(_: User = Depends(get_admin_user), db: Session = Depends(get_db)) -> MetricsResponse:
    data = dashboard_metrics(db)
    data["cache"] = answer_cache.stats()
    return MetricsResponse(**data)


@router.get("/sources", response_model=list[SourceOut])
def sources(
    _: User = Depends(get_admin_user),
    review_status: Literal["pending", "reviewed", "verified"] | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[SourceOut]:
    stmt = select(Source).where(Source.status == "active")
    if review_status:
        stmt = stmt.where(Source.review_status == review_status)
    rows = db.scalars(
        stmt.order_by(Source.updated_at.desc(), Source.authority_rank.desc()).offset(offset).limit(limit)
    ).all()
    return [source_to_out(row) for row in rows]


@router.post("/sources", response_model=SourceOut, status_code=201)
def create_source(
    payload: SourceCreate,
    _: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> SourceOut:
    existing = db.scalar(
        select(Source.id).where(
            func.lower(Source.title) == payload.title.casefold(),
            func.coalesce(func.lower(Source.author), "") == (payload.author or "").casefold(),
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="Source with this title and author already exists")
    source = Source(
        title=payload.title,
        author=payload.author,
        school=payload.school,
        category=payload.category,
        language=normalize_language(payload.language),
        license=payload.license,
        storage_uri=payload.storage_uri,
        edition=payload.edition,
        publisher=payload.publisher,
        publication_year=payload.publication_year,
        review_status=payload.review_status,
        authority_rank=payload.authority_rank,
    )
    db.add(source)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Source could not be created") from exc
    if payload.initial_text:
        text = payload.initial_text.strip()
        db.add(
            SourceChunk(
                source_id=source.id,
                chunk_text=text,
                normalized_text=normalize_query(text),
                content_hash=hashlib.sha256(text.encode()).hexdigest(),
                token_count=len(text.split()),
                topic=payload.topic,
            )
        )
    _bump_knowledge(db)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Source conflicts with an existing record") from exc
    answer_cache.clear()
    db.refresh(source)
    return source_to_out(source)


@router.put("/sources/{source_id}", response_model=SourceOut)
def update_source(
    source_id: int,
    payload: SourceUpdate,
    _: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> SourceOut:
    source = db.get(Source, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "language" and value:
            value = normalize_language(value)
        setattr(source, field, value)
    _bump_knowledge(db)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Source conflicts with an existing record") from exc
    answer_cache.clear()
    db.refresh(source)
    return source_to_out(source)


@router.delete("/sources/{source_id}", status_code=204, response_class=Response)
def archive_source(
    source_id: int,
    _: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> Response:
    source = db.get(Source, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    source.status = "inactive"
    _bump_knowledge(db)
    db.commit()
    answer_cache.clear()
    return Response(status_code=204)
