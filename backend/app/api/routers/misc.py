from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.schemas import (
    HealthResponse,
    SummarizeRequest,
    SummarizeResponse,
    TranslateRequest,
    TranslateResponse,
    TTSRequest,
    TTSResponse,
)
from app.config import get_settings
from app.database.session import get_db
from app.services.cache import answer_cache
from app.services.ollama_translation_service import get_ollama_translation_service
from app.services.translation_service import (
    detect_language,
    normalize_language,
    summarize_online,
    translate_offline,
)

router = APIRouter(tags=["system"])


@router.get("/")
def root() -> dict:
    settings = get_settings()
    return {"name": settings.app_name, "version": settings.app_version, "docs": "/docs"}


@router.get("/health/live")
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health", response_model=HealthResponse)
def health(db: Session = Depends(get_db)) -> HealthResponse:
    settings = get_settings()
    try:
        db.execute(text("SELECT 1"))
        database = "ok"
    except Exception:
        database = "unreachable"
    cache = str(answer_cache.stats().get("backend", "memory"))
    return HealthResponse(
        status="ok" if database == "ok" else "degraded",
        database=database,
        cache=cache,
        version=settings.app_version,
        phase="phase-7.1.1-gemini-intelligence-ollama-translation",
    )


@router.get("/health/ready")
def readiness(response: Response, db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1 FROM alembic_version LIMIT 1"))
    except Exception:
        response.status_code = 503
        return {"status": "not_ready", "reason": "database_or_migration_unavailable"}

    settings = get_settings()
    if settings.offline_translation_enabled:
        try:
            get_ollama_translation_service().assert_available()
        except Exception:
            response.status_code = 503
            return {
                "status": "not_ready",
                "reason": "ollama_translation_unavailable",
                "translation_model": settings.ollama_translation_model,
            }

    return {
        "status": "ready",
        "version": settings.app_version,
        "llm": settings.gemini_model if settings.llm_enabled else "disabled",
        "translation": (
            f"offline-ollama:{settings.ollama_translation_model}"
            if settings.offline_translation_enabled
            else "disabled"
        ),
    }


@router.post("/tools/summarize", response_model=SummarizeResponse)
def summarize(payload: SummarizeRequest) -> SummarizeResponse:
    language = normalize_language(payload.language or detect_language(payload.text))
    settings = get_settings()
    if settings.llm_enabled and settings.gemini_api_key:
        try:
            summary, _model = summarize_online(payload.text, language, payload.max_sentences)
            return SummarizeResponse(summary=summary, language=language)
        except Exception:
            pass
    sentences = [part.strip() for part in re.split(r"(?<=[.!?؟])\s+|\n+", payload.text) if part.strip()]
    return SummarizeResponse(summary=" ".join(sentences[: payload.max_sentences]), language=language)


@router.post("/tools/translate", response_model=TranslateResponse)
def translate(payload: TranslateRequest) -> TranslateResponse:
    settings = get_settings()
    if not settings.offline_translation_enabled:
        raise HTTPException(status_code=503, detail="Offline Ollama translation is not configured")
    try:
        translated, model = translate_offline(
            payload.text,
            payload.target_language,
            payload.source_language,
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Offline Ollama translation failed") from exc
    return TranslateResponse(
        translated_text=translated,
        target_language=payload.target_language,
        source_language=payload.source_language,
        model=model,
    )


@router.post("/tools/tts", response_model=TTSResponse)
def tts(payload: TTSRequest) -> TTSResponse:
    language = normalize_language(payload.language or detect_language(payload.text))
    return TTSResponse(text=payload.text, language=language)
