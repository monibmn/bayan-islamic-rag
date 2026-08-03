"""Dense retrieval over pgvector with explicit source metadata."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import Source, SourceChunk
from app.embeddings.embedder import embed_query


@dataclass(slots=True)
class RetrievedChunk:
    chunk_id: int
    chunk_text: str
    book_title: str
    author: str | None
    page_number: str | None
    volume: str | None
    chapter: str | None
    distance: float
    source_id: int | None = None
    category: str | None = None
    language: str | None = None
    topic: str | None = None
    verse_key: str | None = None
    hadith_number: str | None = None
    authority_rank: int = 50
    review_status: str = "pending"
    dense_score: float = 0.0
    lexical_score: float = 0.0
    fusion_score: float = 0.0
    rerank_score: float = 0.0

    @property
    def relevance_score(self) -> float:
        score = self.rerank_score or self.fusion_score or self.dense_score or self.lexical_score
        return max(0.0, min(float(score), 1.0))


def vector_search(
    db: Session,
    question: str,
    top_k: int,
    source_ids: list[int] | None = None,
    categories: list[str] | None = None,
) -> list[RetrievedChunk]:
    query_embedding = embed_query(question)
    approved_statuses = get_settings().retrieval_review_status_list
    distance_col = SourceChunk.embedding.cosine_distance(query_embedding).label("distance")
    stmt = (
        select(
            SourceChunk.id,
            SourceChunk.source_id,
            SourceChunk.chunk_text,
            SourceChunk.page_number,
            SourceChunk.volume,
            SourceChunk.chapter,
            SourceChunk.topic,
            SourceChunk.verse_key,
            SourceChunk.hadith_number,
            Source.title,
            Source.author,
            Source.category,
            Source.language,
            Source.authority_rank,
            Source.review_status,
            distance_col,
        )
        .join(Source, Source.id == SourceChunk.source_id)
        .where(
            SourceChunk.embedding.is_not(None),
            Source.status == "active",
            Source.review_status.in_(approved_statuses),
        )
    )
    if source_ids:
        stmt = stmt.where(Source.id.in_(source_ids))
    if categories:
        stmt = stmt.where(Source.category.in_(categories))
    rows = db.execute(stmt.order_by(distance_col.asc()).limit(top_k)).all()
    return [
        RetrievedChunk(
            chunk_id=row.id,
            source_id=row.source_id,
            chunk_text=row.chunk_text,
            book_title=row.title,
            author=row.author,
            page_number=row.page_number,
            volume=row.volume,
            chapter=row.chapter,
            topic=row.topic,
            verse_key=row.verse_key,
            hadith_number=row.hadith_number,
            category=row.category,
            language=row.language,
            authority_rank=row.authority_rank or 50,
            review_status=row.review_status or "pending",
            distance=float(row.distance),
            dense_score=max(0.0, min(1.0, 1.0 - float(row.distance))),
        )
        for row in rows
    ]
