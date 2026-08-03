from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Message, Source, SourceChunk, UsageEvent, User


def record_usage(
    db: Session,
    route: str,
    user_id: int | None = None,
    language: str | None = None,
    latency_ms: int | None = None,
    cached: bool = False,
    confidence: str | None = None,
) -> None:
    db.add(
        UsageEvent(
            user_id=user_id,
            route=route,
            language=language,
            latency_ms=latency_ms,
            cached=cached,
            confidence=confidence,
        )
    )


def dashboard_metrics(db: Session) -> dict:
    total_users = db.scalar(select(func.count(User.id))) or 0
    total_sources = db.scalar(select(func.count(Source.id))) or 0
    total_chunks = db.scalar(select(func.count(SourceChunk.id))) or 0
    total_messages = db.scalar(select(func.count(Message.id))) or 0
    total_usage = db.scalar(select(func.count(UsageEvent.id))) or 0
    avg_latency = db.scalar(select(func.avg(UsageEvent.latency_ms))) or 0

    language_rows = db.execute(
        select(UsageEvent.language, func.count(UsageEvent.id))
        .group_by(UsageEvent.language)
        .order_by(func.count(UsageEvent.id).desc())
    ).all()
    confidence_rows = db.execute(
        select(UsageEvent.confidence, func.count(UsageEvent.id))
        .group_by(UsageEvent.confidence)
        .order_by(func.count(UsageEvent.id).desc())
    ).all()

    return {
        "users": total_users,
        "sources": total_sources,
        "chunks": total_chunks,
        "messages": total_messages,
        "requests": total_usage,
        "avg_latency_ms": int(avg_latency or 0),
        "languages": {str(lang or "unknown"): count for lang, count in language_rows},
        "confidence": {str(conf or "unknown"): count for conf, count in confidence_rows},
    }
