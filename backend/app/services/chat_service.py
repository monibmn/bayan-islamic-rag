from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import SourceChunk
from app.retrieval.context_builder import build_citations, build_context
from app.retrieval.hybrid_search import (
    diversify,
    lexical_search,
    multi_reciprocal_rank_fusion,
    normalize_query,
)
from app.retrieval.reranker import rerank
from app.retrieval.vector_search import RetrievedChunk, vector_search
from app.services.exact_citation import is_exact_request, lookup_exact
from app.services.gemini_service import get_gemini_service
from app.services.grounded_answer import (
    compact_cited_evidence,
    compose_answer,
    evidence_only_answer,
)
from app.services.response_quality import normalize_persian_synthesis, validate_persian_quality
from app.services.translation_service import normalize_language, translate_evidence_offline

logger = logging.getLogger(__name__)
NO_EVIDENCE = {
    "fa": "برای پاسخ مستند، شاهد کافی در منابع فعلی پیدا نشد.",
    "ar": "لم أجد في المصادر الحالية أدلة كافية لإجابة موثقة.",
    "ku": "لە سەرچاوەکانی ئێستادا بەڵگەی بەس بۆ وەڵامێکی مستەند نەدۆزرایەوە.",
    "en": "The current sources do not contain enough evidence for a grounded answer.",
}


@dataclass(slots=True)
class ChatResult:
    answer: str
    confidence: str
    confidence_score: float
    sources: list[dict]
    limitations: list[str] = field(default_factory=list)
    candidates: int = 0
    evidence_count: int = 0
    model: str | None = None
    latency_ms: int = 0


def _history_text(history: list[dict[str, str]] | None) -> str:
    if not history:
        return ""
    rows: list[str] = []
    for item in history[-8:]:
        role = item.get("role", "user")
        content = " ".join(item.get("content", "").split())
        if content:
            rows.append(f"{role}: {content[:1000]}")
    return "\n".join(rows)


def _source_limit(question: str, answer_mode: str) -> int:
    settings = get_settings()
    normalized = normalize_query(question)
    if answer_mode == "detailed" or any(word in normalized for word in ("مفصل", "جامع", "جزئیات")):
        return settings.detailed_source_limit
    return settings.brief_source_limit


def _confidence(chunks: list[RetrievedChunk]) -> tuple[str, float]:
    if not chunks:
        return "none", 0.0
    sample = chunks[:3]
    relevance = sum(chunk.relevance_score for chunk in sample) / len(sample)
    authority = sum(chunk.authority_rank for chunk in sample) / (100 * len(sample))
    diversity = min(len({chunk.source_id for chunk in chunks}) / 3, 1.0)
    location = sum(bool(chunk.page_number or chunk.verse_key or chunk.hadith_number) for chunk in chunks) / len(chunks)
    score = max(0.0, min(1.0, 0.58 * relevance + 0.18 * authority + 0.14 * diversity + 0.10 * location))
    return ("high" if score >= 0.78 else "medium" if score >= 0.56 else "low"), round(score, 4)


def _query_variants(
    question: str,
    language: str,
    conversation_context: str,
) -> tuple[list[str], str | None, list[str]]:
    settings = get_settings()
    variants = [question]
    model: str | None = None
    categories: list[str] = []
    if settings.query_planning_enabled and settings.llm_enabled and settings.gemini_api_key:
        try:
            plan, model = get_gemini_service().plan_retrieval(
                question=question,
                language=language,
                conversation_context=conversation_context,
            )
            variants = plan.query_variants or variants
            categories = [value for value in plan.requested_categories if value in {"quran", "hadith", "tafsir", "fiqh"}]
        except Exception:
            logger.exception("Online retrieval planning failed; using the original query")
    deduped: list[str] = []
    for value in variants:
        clean = " ".join(value.split())
        if clean and clean.casefold() not in {item.casefold() for item in deduped}:
            deduped.append(clean)
    return deduped[: settings.max_query_variants], model, categories


def _retrieve(
    db: Session,
    variants: list[str],
    question: str,
    source_ids: list[int] | None,
    categories: list[str] | None,
) -> tuple[list[RetrievedChunk], int]:
    settings = get_settings()
    rankings: list[tuple[float, list[RetrievedChunk]]] = []
    dense_queries = variants[: min(2, len(variants))]
    dense_k = max(10, settings.top_k_vector // max(1, len(dense_queries)))
    lexical_k = max(10, settings.top_k_lexical // max(1, len(variants)))

    indexed = db.scalar(select(func.count(SourceChunk.id)).where(SourceChunk.embedding.is_not(None))) or 0
    if indexed:
        for index, variant in enumerate(dense_queries):
            try:
                rankings.append(
                    (
                        1.0 if index == 0 else 0.82,
                        vector_search(
                            db,
                            normalize_query(variant),
                            dense_k,
                            source_ids=source_ids,
                            categories=categories,
                        ),
                    )
                )
            except Exception:
                logger.exception("Dense retrieval failed for query variant")

    for index, variant in enumerate(variants):
        try:
            rankings.append(
                (
                    0.88 if index == 0 else 0.70,
                    lexical_search(
                        db,
                        variant,
                        lexical_k,
                        source_ids=source_ids,
                        categories=categories,
                    ),
                )
            )
        except Exception:
            logger.exception("Lexical retrieval failed for query variant")

    fused = multi_reciprocal_rank_fusion(rankings, settings.top_k_rerank)
    if settings.reranker_enabled:
        ranked = rerank(question, fused, settings.top_k_rerank)
    elif (
        settings.online_reranking_enabled
        and settings.llm_enabled
        and settings.gemini_api_key
        and fused
    ):
        try:
            candidates = [
                (index, chunk.book_title, " ".join(chunk.chunk_text.split())[:1400])
                for index, chunk in enumerate(fused, start=1)
            ]
            order, _model = get_gemini_service().rerank_evidence(
                question,
                candidates,
                settings.top_k_rerank,
            )
            by_index = {index: chunk for index, chunk in enumerate(fused, start=1)}
            ranked = []
            for index, score in order:
                chunk = by_index[index]
                chunk.rerank_score = score
                ranked.append(chunk)
        except Exception:
            logger.exception("Online reranking failed; using fused order")
            ranked = fused
    else:
        ranked = fused
    ranked = [chunk for chunk in ranked if chunk.relevance_score >= settings.min_relevance_score]
    return ranked, len(fused)


def _translate_evidence(
    evidence: list[RetrievedChunk],
    language: str,
) -> tuple[dict[int, str], str | None, str | None]:
    settings = get_settings()
    if not (
        settings.translate_source_excerpts
        and settings.offline_translation_enabled
        and settings.translation_provider.casefold() == "ollama"
    ):
        return {}, None, None
    items = [
        (index, " ".join(chunk.chunk_text.split())[: settings.source_excerpt_chars])
        for index, chunk in enumerate(evidence, start=1)
        if chunk.language != language
    ]
    if not items:
        return {}, None, None
    try:
        translations, model = translate_evidence_offline(items, language)
        return translations, model, None
    except Exception:
        logger.exception("Offline Ollama evidence translation failed")
        return {}, None, "source_translation_unavailable"


def answer_question(
    db: Session,
    question: str,
    language: str = "fa",
    answer_mode: str = "balanced",
    source_ids: list[int] | None = None,
    source_categories: list[str] | None = None,
    conversation_history: list[dict[str, str]] | None = None,
) -> ChatResult:
    started = time.perf_counter()
    settings = get_settings()
    language = normalize_language(language)
    history = _history_text(conversation_history)

    exact = lookup_exact(db, question, language)
    if exact:
        evidence = [exact.chunk]
        return ChatResult(
            answer=exact.answer,
            confidence="high",
            confidence_score=1.0,
            sources=build_citations(evidence),
            limitations=["exact_citation"],
            candidates=1,
            evidence_count=1,
            model=None,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    if is_exact_request(question):
        return ChatResult(
            answer=NO_EVIDENCE[language],
            confidence="none",
            confidence_score=0.0,
            sources=[],
            limitations=["exact_reference_not_found"],
            candidates=0,
            evidence_count=0,
            model=None,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    variants, planner_model, planned_categories = _query_variants(question, language, history)
    categories = source_categories or planned_categories or None
    ranked, candidate_count = _retrieve(db, variants, question, source_ids, categories)
    limit = _source_limit(question, answer_mode)
    evidence = diversify(ranked, limit)
    if not evidence:
        return ChatResult(
            answer=NO_EVIDENCE[language],
            confidence="none",
            confidence_score=0.0,
            sources=[],
            limitations=["insufficient_evidence"],
            candidates=candidate_count,
            latency_ms=int((time.perf_counter() - started) * 1000),
            model=planner_model,
        )

    confidence, confidence_score = _confidence(evidence)
    context = build_context(evidence)
    analysis: str | None = None
    limitations: list[str] = []
    model = planner_model

    if settings.llm_enabled and settings.gemini_api_key:
        try:
            generated, model = get_gemini_service().generate_grounded(
                question=question,
                context=context,
                language=language,
                answer_mode=answer_mode,
                source_count=len(evidence),
                conversation_context=history,
            )
            if generated.answerable:
                analysis = generated.answer
                limitations.extend(generated.limitations)
            else:
                limitations.extend(generated.limitations or ["model_marked_evidence_insufficient"])
        except Exception:
            logger.exception("Grounded generation failed")
            limitations.append("grounded_generation_unavailable")
    else:
        limitations.append("online_model_disabled")

    if analysis and language == "fa":
        analysis = normalize_persian_synthesis(analysis)
        quality = validate_persian_quality(
            analysis,
            evidence,
            max_sentences=3 if answer_mode == "concise" else 8 if answer_mode == "detailed" else 6,
        )
        if not quality.valid:
            limitations.append(f"local_quality_rejected:{quality.reason}")
            analysis = None

    if analysis and settings.llm_verification_enabled and settings.gemini_api_key:
        try:
            verification, model = get_gemini_service().verify_grounded(
                question=question,
                context=context,
                candidate_answer=analysis,
                language=language,
                source_count=len(evidence),
            )
            if not verification.valid:
                limitations.extend(f"unsupported:{claim}" for claim in verification.unsupported_claims[:5])
                analysis = verification.corrected_answer or None
        except Exception:
            logger.exception("Grounded verification failed")
            limitations.append("verification_unavailable")

    if analysis:
        analysis, evidence = compact_cited_evidence(analysis, evidence)
    else:
        # Keep only the strongest few sources in the deterministic fallback.
        evidence = evidence[:limit]

    translations, translation_model, translation_error = _translate_evidence(evidence, language)
    if translation_model:
        limitations.append(f"translation_model:{translation_model}")
    if translation_error:
        limitations.append(translation_error)

    if analysis:
        answer = compose_answer(
            analysis,
            evidence,
            language,
            translations,
            settings.source_excerpt_chars,
        )
    else:
        answer = evidence_only_answer(
            evidence,
            language,
            translations,
            settings.source_excerpt_chars,
        )

    return ChatResult(
        answer=answer,
        confidence=confidence,
        confidence_score=confidence_score,
        sources=build_citations(evidence),
        limitations=list(dict.fromkeys(limitations)),
        candidates=candidate_count,
        evidence_count=len(evidence),
        model=model,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
