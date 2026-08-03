from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas import SearchResult, SourceOut
from app.config import get_settings
from app.database.models import Source, SourceChunk
from app.database.session import get_db
from app.retrieval.hybrid_search import normalize_query
from app.services.translation_service import normalize_language

router = APIRouter(tags=["sources"])


def source_to_out(source: Source) -> SourceOut:
    return SourceOut(
        id=source.id,
        title=source.title,
        author=source.author,
        school=source.school,
        category=source.category,
        language=source.language,
        license=source.license,
        status=source.status,
        edition=source.edition,
        publisher=source.publisher,
        publication_year=source.publication_year,
        review_status=source.review_status,
        authority_rank=source.authority_rank,
        created_at=source.created_at,
    )


@router.get("/sources", response_model=list[SourceOut])
def list_sources(
    category: str | None = Query(default=None, max_length=80),
    language: str | None = Query(default=None, max_length=10),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[SourceOut]:
    stmt = select(Source).where(
        Source.status == "active",
        Source.review_status.in_(get_settings().retrieval_review_status_list),
    )
    if category:
        stmt = stmt.where(Source.category == category)
    if language:
        stmt = stmt.where(Source.language == normalize_language(language))
    rows = db.scalars(
        stmt.order_by(Source.authority_rank.desc(), Source.title).offset(offset).limit(limit)
    ).all()
    return [source_to_out(row) for row in rows]


@router.get("/sources/{source_id}", response_model=SourceOut)
def get_source(source_id: int, db: Session = Depends(get_db)) -> SourceOut:
    row = db.get(Source, source_id)
    if (
        not row
        or row.status != "active"
        or row.review_status not in get_settings().retrieval_review_status_list
    ):
        raise HTTPException(status_code=404, detail="Source not found")
    return source_to_out(row)


@router.get("/search", response_model=list[SearchResult])
def search_sources(
    q: str = Query(min_length=2, max_length=500),
    category: str | None = Query(default=None, max_length=80),
    language: str | None = Query(default=None, max_length=10),
    source_id: int | None = None,
    author: str | None = Query(default=None, max_length=200),
    topic: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
) -> list[SearchResult]:
    pattern = f"%{normalize_query(q)}%"
    searchable_text = func.coalesce(SourceChunk.normalized_text, SourceChunk.chunk_text)
    stmt = (
        select(SourceChunk, Source)
        .join(Source, Source.id == SourceChunk.source_id)
        .where(
            Source.status == "active",
            Source.review_status.in_(get_settings().retrieval_review_status_list),
            searchable_text.ilike(pattern),
        )
    )
    if category:
        stmt = stmt.where(Source.category == category)
    if language:
        stmt = stmt.where(Source.language == normalize_language(language))
    if source_id:
        stmt = stmt.where(Source.id == source_id)
    if author:
        stmt = stmt.where(Source.author.ilike(f"%{author}%"))
    if topic:
        stmt = stmt.where(SourceChunk.topic.ilike(f"%{topic}%"))
    rows = db.execute(stmt.order_by(Source.authority_rank.desc(), SourceChunk.id).limit(limit)).all()
    return [
        SearchResult(
            chunk_id=chunk.id,
            source_id=source.id,
            title=source.title,
            author=source.author,
            category=source.category,
            language=source.language,
            page_number=chunk.page_number,
            volume=chunk.volume,
            chapter=chunk.chapter,
            topic=chunk.topic,
            snippet=" ".join(chunk.chunk_text.split())[:700],
        )
        for chunk, source in rows
    ]


@router.get("/recommendations", response_model=list[SearchResult])
def recommendations(
    q: str = Query(min_length=2, max_length=500),
    limit: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
) -> list[SearchResult]:
    return search_sources(
        q=q,
        category=None,
        language=None,
        source_id=None,
        author=None,
        topic=None,
        limit=limit,
        db=db,
    )
