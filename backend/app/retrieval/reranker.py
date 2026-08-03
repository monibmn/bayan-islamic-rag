from __future__ import annotations

import logging
from functools import lru_cache

from app.config import get_settings
from app.retrieval.vector_search import RetrievedChunk

logger = logging.getLogger(__name__)


@lru_cache
def _get_reranker():
    from FlagEmbedding import FlagReranker

    settings = get_settings()
    return FlagReranker(
        settings.reranker_model,
        use_fp16=settings.reranker_device != "cpu",
        device=settings.reranker_device,
    )


def rerank(question: str, candidates: list[RetrievedChunk], top_k: int) -> list[RetrievedChunk]:
    settings = get_settings()
    if not candidates:
        return []
    if not settings.reranker_enabled:
        return sorted(candidates, key=lambda item: item.fusion_score, reverse=True)[:top_k]
    try:
        pairs = [[question, candidate.chunk_text] for candidate in candidates]
        scores = _get_reranker().compute_score(pairs, normalize=True, max_length=1024)
        if isinstance(scores, (float, int)):
            scores = [float(scores)]
        for candidate, score in zip(candidates, scores, strict=False):
            candidate.rerank_score = max(0.0, min(float(score), 1.0))
        return sorted(candidates, key=lambda item: item.rerank_score, reverse=True)[:top_k]
    except Exception:
        logger.exception("Cross-encoder reranking failed; using fused retrieval order")
        return sorted(candidates, key=lambda item: item.fusion_score, reverse=True)[:top_k]
