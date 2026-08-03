from __future__ import annotations

import re
import unicodedata
from collections import defaultdict

from sqlalchemy import func, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import Source, SourceChunk
from app.retrieval.vector_search import RetrievedChunk

_DIACRITICS = re.compile(r"[\u064b-\u065f\u0670\u06d6-\u06ed]")
_NON_WORD = re.compile(r"[^\w\u0600-\u06ff]+", re.UNICODE)


def normalize_query(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = _DIACRITICS.sub("", text)
    text = text.translate(
        str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ی", "ي": "ی", "ك": "ک", "ة": "ه"})
    )
    return " ".join(_NON_WORD.sub(" ", text).split())


def _to_chunk(row, score: float) -> RetrievedChunk:
    return RetrievedChunk(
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
        distance=1.0 - score,
        lexical_score=max(0.0, min(score, 1.0)),
    )


def lexical_search(
    db: Session,
    question: str,
    top_k: int,
    source_ids: list[int] | None = None,
    categories: list[str] | None = None,
) -> list[RetrievedChunk]:
    normalized = normalize_query(question)
    approved_statuses = get_settings().retrieval_review_status_list
    tokens = [token for token in normalized.split() if len(token) >= 3][:12]
    if not tokens:
        return []
    text_col = func.coalesce(SourceChunk.normalized_text, SourceChunk.chunk_text)
    similarity = func.similarity(text_col, normalized).label("lexical_score")
    base = (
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
            similarity,
        )
        .join(Source, Source.id == SourceChunk.source_id)
        .where(
            Source.status == "active",
            Source.review_status.in_(approved_statuses),
            or_(*(text_col.ilike(f"%{token}%") for token in tokens)),
        )
    )
    if source_ids:
        base = base.where(Source.id.in_(source_ids))
    if categories:
        base = base.where(Source.category.in_(categories))
    try:
        with db.begin_nested():
            rows = db.execute(base.order_by(similarity.desc()).limit(top_k)).all()
        return [_to_chunk(row, float(row.lexical_score or 0.0)) for row in rows]
    except SQLAlchemyError:
        # Portable fallback for tests or PostgreSQL installations awaiting pg_trgm migration.
        db.rollback()
        fallback = base.with_only_columns(*list(base.selected_columns)[:-1]).limit(top_k)
        rows = db.execute(fallback).all()
        return [_to_chunk(row, 0.45) for row in rows]


def reciprocal_rank_fusion(
    dense: list[RetrievedChunk],
    lexical: list[RetrievedChunk],
    limit: int,
    rank_constant: int = 60,
) -> list[RetrievedChunk]:
    by_id: dict[int, RetrievedChunk] = {}
    raw_scores: defaultdict[int, float] = defaultdict(float)
    for weight, ranking in ((1.0, dense), (0.85, lexical)):
        for rank, chunk in enumerate(ranking, start=1):
            by_id.setdefault(chunk.chunk_id, chunk)
            existing = by_id[chunk.chunk_id]
            existing.dense_score = max(existing.dense_score, chunk.dense_score)
            existing.lexical_score = max(existing.lexical_score, chunk.lexical_score)
            raw_scores[chunk.chunk_id] += weight / (rank_constant + rank)
    if not raw_scores:
        return []
    max_score = max(raw_scores.values())
    for chunk_id, score in raw_scores.items():
        chunk = by_id[chunk_id]
        rank_score = score / max_score
        authority_boost = 0.9 + (chunk.authority_rank / 1000)
        chunk.fusion_score = min(rank_score * authority_boost, 1.0)
    return sorted(by_id.values(), key=lambda item: item.fusion_score, reverse=True)[:limit]


def diversify(chunks: list[RetrievedChunk], limit: int, per_source: int = 2) -> list[RetrievedChunk]:
    selected: list[RetrievedChunk] = []
    counts: defaultdict[int | None, int] = defaultdict(int)
    for chunk in chunks:
        if counts[chunk.source_id] >= per_source:
            continue
        selected.append(chunk)
        counts[chunk.source_id] += 1
        if len(selected) == limit:
            return selected
    for chunk in chunks:
        if chunk not in selected:
            selected.append(chunk)
            if len(selected) == limit:
                break
    return selected



def multi_reciprocal_rank_fusion(
    rankings: list[tuple[float, list[RetrievedChunk]]],
    limit: int,
    rank_constant: int = 60,
) -> list[RetrievedChunk]:
    """Generalized weighted RRF for multiple multilingual dense/lexical rankings."""
    by_id: dict[int, RetrievedChunk] = {}
    raw_scores: defaultdict[int, float] = defaultdict(float)
    for weight, ranking in rankings:
        for rank, chunk in enumerate(ranking, start=1):
            by_id.setdefault(chunk.chunk_id, chunk)
            existing = by_id[chunk.chunk_id]
            existing.dense_score = max(existing.dense_score, chunk.dense_score)
            existing.lexical_score = max(existing.lexical_score, chunk.lexical_score)
            raw_scores[chunk.chunk_id] += float(weight) / (rank_constant + rank)
    if not raw_scores:
        return []
    max_score = max(raw_scores.values())
    for chunk_id, score in raw_scores.items():
        chunk = by_id[chunk_id]
        normalized = score / max_score
        authority_boost = 0.9 + (chunk.authority_rank / 1000)
        chunk.fusion_score = min(normalized * authority_boost, 1.0)
    return sorted(by_id.values(), key=lambda item: item.fusion_score, reverse=True)[:limit]
