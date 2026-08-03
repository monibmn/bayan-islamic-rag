from __future__ import annotations

import hashlib
import time
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_api_key_user, get_current_user, get_optional_user
from app.api.schemas import (
    ApiKeyCreate,
    ApiKeyCreated,
    ApiKeyOut,
    ChatRequest,
    ChatResponse,
    ConversationDetail,
    ConversationSummary,
    FeedbackRequest,
    MessageOut,
    RetrievalMeta,
)
from app.config import get_settings
from app.database.models import ApiKey, Conversation, Feedback, KnowledgeState, Message, User
from app.database.session import get_db
from app.services.analytics_service import record_usage
from app.services.cache import answer_cache
from app.services.chat_service import answer_question
from app.services.security import generate_api_key
from app.services.translation_service import detect_language, normalize_language

router = APIRouter(tags=["chat"])
settings = get_settings()



def _history_for_request(
    db: Session,
    user: User | None,
    payload: ChatRequest,
) -> list[dict[str, str]]:
    if user is None or payload.conversation_id is None:
        return []
    conversation = db.get(Conversation, payload.conversation_id)
    if not conversation or conversation.user_id != user.id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    limit = get_settings().conversation_history_messages
    rows = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {"role": row.sender, "content": row.content}
        for row in reversed(rows)
    ]


def _cache_key(
    payload: ChatRequest,
    language: str,
    knowledge_revision: int,
    history: list[dict[str, str]],
) -> str:
    normalized = " ".join(payload.message.casefold().split())
    filters = f"{sorted(payload.source_ids or [])}:{sorted(payload.source_categories or [])}"
    history_text = "\n".join(f"{item['role']}:{item['content']}" for item in history)
    history_hash = hashlib.sha256(history_text.encode("utf-8")).hexdigest()[:16] if history_text else "none"
    return f"knowledge:{knowledge_revision}:{language}:{payload.answer_mode}:{filters}:{history_hash}:{normalized}"


def _conversation(db: Session, user: User | None, payload: ChatRequest, language: str) -> Conversation | None:
    if user is None:
        if payload.conversation_id is not None:
            raise HTTPException(status_code=401, detail="Sign in to continue a saved conversation")
        return None
    if payload.conversation_id:
        conversation = db.get(Conversation, payload.conversation_id)
        if not conversation or conversation.user_id != user.id:
            raise HTTPException(status_code=404, detail="Conversation not found")
        return conversation
    conversation = Conversation(
        user_id=user.id,
        title=" ".join(payload.message.split())[:80],
        language=language,
    )
    db.add(conversation)
    db.flush()
    return conversation


def _run_chat(
    db: Session,
    payload: ChatRequest,
    user: User | None,
    request: Request,
    route_name: str,
) -> ChatResponse:
    started = time.perf_counter()
    language = normalize_language(
        payload.language or (user.preferred_language if user else None) or detect_language(payload.message)
    )
    history = _history_for_request(db, user, payload)
    knowledge_revision = db.scalar(select(KnowledgeState.revision).where(KnowledgeState.id == 1)) or 1
    cache_key = _cache_key(payload, language, knowledge_revision, history)
    cached_payload = answer_cache.get(cache_key) if payload.use_cache else None
    cached = cached_payload is not None
    if cached_payload:
        result_data = cached_payload
    else:
        result = answer_question(
            db,
            payload.message,
            language=language,
            answer_mode=payload.answer_mode,
            source_ids=payload.source_ids,
            source_categories=payload.source_categories,
            conversation_history=history,
        )
        result_data = {
            "answer": result.answer,
            "confidence": result.confidence,
            "confidence_score": result.confidence_score,
            "sources": result.sources,
            "limitations": result.limitations,
            "candidates": result.candidates,
            "evidence_count": result.evidence_count,
            "model": result.model,
            "latency_ms": result.latency_ms,
        }
        answer_cache.set(cache_key, result_data)

    conversation = _conversation(db, user, payload, language)
    message_id: int | None = None
    if conversation is not None:
        db.add(
            Message(
                conversation_id=conversation.id, sender="user", content=payload.message, language=language
            )
        )
        assistant = Message(
            conversation_id=conversation.id,
            sender="assistant",
            content=result_data["answer"],
            language=language,
            confidence=result_data["confidence"],
            confidence_score=result_data["confidence_score"],
            extra={
                "sources": result_data["sources"],
                "limitations": result_data["limitations"],
                "cached": cached,
            },
        )
        db.add(assistant)
        conversation.updated_at = datetime.now(UTC)
        db.flush()
        message_id = assistant.id

    total_latency = int((time.perf_counter() - started) * 1000)
    record_usage(
        db,
        route=route_name,
        user_id=user.id if user else None,
        language=language,
        latency_ms=total_latency,
        cached=cached,
        confidence=result_data["confidence"],
    )
    db.commit()
    return ChatResponse(
        answer=result_data["answer"],
        confidence=result_data["confidence"],
        confidence_score=result_data["confidence_score"],
        sources=result_data["sources"],
        limitations=result_data["limitations"],
        conversation_id=conversation.id if conversation else None,
        message_id=message_id,
        language=language,
        cached=cached,
        tts_text=result_data["answer"],
        request_id=getattr(request.state, "request_id", None),
        retrieval=RetrievalMeta(
            candidates=result_data["candidates"],
            evidence_count=result_data["evidence_count"],
            model=result_data["model"],
            latency_ms=result_data["latency_ms"],
        ),
    )


@router.post("/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> ChatResponse:
    if user is None and not settings.anonymous_chat_enabled:
        raise HTTPException(status_code=401, detail="Authentication required")
    return _run_chat(db, payload, user, request, "/chat")


@router.post("/api/v1/chat", response_model=ChatResponse, include_in_schema=False)
@router.post("/v1/chat", response_model=ChatResponse)
def public_chat(
    payload: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_api_key_user),
) -> ChatResponse:
    return _run_chat(db, payload, user, request, "/v1/chat")


@router.get("/conversations", response_model=list[ConversationSummary])
def list_conversations(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[ConversationSummary]:
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())
        .limit(100)
    ).all()
    return [
        ConversationSummary(
            id=row.id,
            title=row.title,
            language=row.language,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
        for row in rows
    ]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationDetail:
    conversation = db.get(Conversation, conversation_id)
    if not conversation or conversation.user_id != user.id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return ConversationDetail(
        id=conversation.id,
        title=conversation.title,
        language=conversation.language,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=[
            MessageOut(
                id=message.id,
                sender=message.sender,
                content=message.content,
                language=message.language,
                confidence=message.confidence,
                confidence_score=message.confidence_score,
                metadata=message.extra,
                created_at=message.created_at,
            )
            for message in conversation.messages
        ],
    )


@router.delete("/conversations/{conversation_id}", status_code=204, response_class=Response)
def delete_conversation(
    conversation_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    conversation = db.get(Conversation, conversation_id)
    if not conversation or conversation.user_id != user.id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    db.delete(conversation)
    db.commit()
    return Response(status_code=204)


@router.post("/feedback", status_code=201)
def feedback(
    payload: FeedbackRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    if payload.message_id:
        message = db.get(Message, payload.message_id)
        if not message or not message.conversation or message.conversation.user_id != user.id:
            raise HTTPException(status_code=404, detail="Message not found")
    db.add(Feedback(message_id=payload.message_id, rating=payload.rating, note=payload.note))
    db.commit()
    return {"status": "ok"}


@router.post("/api-keys", response_model=ApiKeyCreated, status_code=201)
def create_api_key(
    payload: ApiKeyCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiKeyCreated:
    active_keys = (
        db.scalar(select(func.count(ApiKey.id)).where(ApiKey.user_id == user.id, ApiKey.is_active.is_(True)))
        or 0
    )
    if active_keys >= 20:
        raise HTTPException(status_code=409, detail="Revoke an existing API key before creating another")
    raw_key, key_hash = generate_api_key()
    row = ApiKey(user_id=user.id, name=payload.name, key_hash=key_hash, key_prefix=raw_key[:16])
    db.add(row)
    db.commit()
    db.refresh(row)
    return ApiKeyCreated(
        id=row.id,
        name=row.name,
        key_prefix=row.key_prefix,
        is_active=row.is_active,
        created_at=row.created_at,
        last_used_at=row.last_used_at,
        api_key=raw_key,
    )


@router.get("/api-keys", response_model=list[ApiKeyOut])
def list_api_keys(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[ApiKeyOut]:
    rows = db.scalars(
        select(ApiKey).where(ApiKey.user_id == user.id).order_by(ApiKey.created_at.desc())
    ).all()
    return [
        ApiKeyOut(
            id=row.id,
            name=row.name,
            key_prefix=row.key_prefix,
            is_active=row.is_active,
            created_at=row.created_at,
            last_used_at=row.last_used_at,
        )
        for row in rows
    ]


@router.delete("/api-keys/{api_key_id}", status_code=204, response_class=Response)
def revoke_api_key(
    api_key_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    row = db.get(ApiKey, api_key_id)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="API key not found")
    row.is_active = False
    db.commit()
    return Response(status_code=204)
